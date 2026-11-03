"""Audit the supplied TS exports without changing any inputs or application code."""

from __future__ import annotations

import hashlib
import json
import math
import re
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy.io import loadmat
from scipy.signal import lfilter

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.formats import read_recording
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import TS_INSPIRED, Preset
from tools.turbosatori.ntc import read_ntc

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/turbosatori/export-audit"
DATA = ROOT / "data/raw/NIRS-FingerTappingDataset_Published2025"
EXPORTS = ROOT / "data/raw/ts-exports"
AGES = (0, 30, 32, 34, 50)
SPECIES = ("hbo", "hbr", "hbt")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    ntc = read_ntc(path)
    return ntc, np.hstack([getattr(ntc, name) for name in SPECIES])


def metrics(actual, expected, start):
    a, e = actual[start:].reshape(-1, 3, 48), expected[start:].reshape(-1, 3, 48)
    errors = np.max(np.abs(a - e), axis=(0, 2))
    limits = 1e-8 + 1e-5 * np.max(np.abs(e), axis=(0, 2))
    return {
        "max_abs_error": float(errors.max()),
        "per_species": dict(zip(SPECIES, errors.tolist(), strict=True)),
        "limits": dict(zip(SPECIES, limits.tolist(), strict=True)),
        "pass": bool(np.all(errors <= limits)),
    }


def independent_mbll(mat, age, start):
    """Direct two-wavelength solve, independent of the application's processing stages."""
    sd, raw = mat["SD"], np.asarray(mat["d"], dtype=float)
    clamped = np.maximum(raw + np.finfo(float).eps, 1e-6)
    od = -np.log10(clamped[start:] / clamped[:start].mean(axis=0))
    table = {}
    for line in (ROOT / "src/fnirs_analyses/processing/gratzer.tsv").read_text().splitlines():
        cells = line.split("\t")
        if cells[0].isdigit():
            table[int(cells[0])] = [float(cells[1]), float(cells[2])]
    wl = sd.Lambda.astype(float)
    dpf = ((age**0.8493 * 0.05624 + 223.3) - wl**3 * 5.723e-7) + wl**2 * 0.001245 - wl * 0.9025
    extinction = np.array([table[int(w)] for w in wl]) * 2.303 / 1000 / 10
    ml = sd.MeasList.astype(int)
    first, second = np.flatnonzero(ml[:, 3] == 1), np.flatnonzero(ml[:, 3] == 2)
    assert np.array_equal(ml[first, :2], ml[second, :2])
    pairs = ml[first, :2] - 1
    assert sd.SpatialUnit == "mm"
    distances = (
        np.linalg.norm(sd.SrcPos[pairs[:, 0]] - sd.DetPos[pairs[:, 1]], axis=1)
        .astype(np.float32)
        .astype(float)
        / 10
    )
    hb = np.zeros((len(raw), 3, len(first)))
    for i, (a, b, distance) in enumerate(zip(first, second, distances, strict=True)):
        converted = np.linalg.solve(extinction * dpf[:, None] * distance, od[:, [a, b]].T).T * 200
        hb[start:, :2, i] = converted
        hb[start:, 2, i] = converted.sum(axis=1)
    return hb.reshape(len(raw), -1)


def independent_filter(hb, rate, start):
    """Use direct FIR filtering instead of the application's moving-average stage."""

    def part(cutoff):
        x = np.float32(cutoff) / np.float32(rate)
        n = 1 if x > 0.49 else int(math.sqrt(float(np.float32(x * x)) + 0.196196) / float(x) + 0.5)
        kernel = np.ones(n) / n
        return lfilter(kernel, [1], lfilter(kernel, [1], hb[start:], axis=0), axis=0)

    result = np.zeros_like(hb)
    result[start:] = (part(0.4) + 10) - (part(0.03) + 10)
    return result


def main() -> int:
    """Validate the supplied exports and write fresh evidence under outputs/."""
    OUT.mkdir(parents=True, exist_ok=True)
    records, cached = [], {}
    for source_copy in sorted(EXPORTS.rglob("*.nirs")):
        folder, stem = source_copy.parent, source_copy.stem
        source = DATA / stem[:3] / source_copy.name
        recording = read_recording(source)
        mat = loadmat(source, squeeze_me=True, struct_as_record=False)
        text = (folder / f"{stem}_filtered_TSI.txt").read_text()
        settings = [
            (key.strip(), val.strip())
            for key, val in re.findall(r"^([^:\r\n]+):[ \t]*(.*)$", text, re.M)
        ]
        values = dict(settings)
        begin = float(values["Hb/HbO baseline calc begin"].rstrip("s"))
        end = float(values["Hb/HbO baseline calc end"].rstrip("s"))
        start = int(end * float(np.float32(recording.sfreq)) + 0.5)
        assert begin == 0 and start == 78 and len(recording.times) == 1367
        assert all(
            values[k] == "off"
            for k in (
                "Linear detrend",
                "GLM Filter",
                "Motion correction",
                "SSR correction",
                "Subtract channels",
            )
        )
        assert values["Scale factor"] == "200"
        filters = [v for k, v in settings if k == "Filter"]
        moving = bool(filters)
        if moving:
            assert filters == ["Moving Average", "Moving Average"]
            assert [v for k, v in settings if k == "Filter type"] == ["Low Pass", "High Pass"]
            assert [v for k, v in settings if k == "Order"] == ["2", "2"]
            assert (
                float(values["LP filter cutoff"]) == 0.4
                and float(values["HP filter cutoff"]) == 0.03
            )
        preset = TS_INSPIRED if moving else Preset("TS unfiltered", TS_INSPIRED.stages[:2])
        hb_path, filtered_path = folder / f"{stem}_TSI.ntc", folder / f"{stem}_filtered_TSI.ntc"
        header, hb = rows(hb_path)
        other, filtered = rows(filtered_path)
        assert (header.n_sources, header.n_detectors, other.n_sources, other.n_detectors) == (
            16,
            16,
            16,
            16,
        )
        assert hb.shape == filtered.shape == (1367, 144)
        assert np.isfinite(hb).all() and np.isfinite(filtered).all()
        assert not hb[:start].any() and np.any(hb[start] != 0)
        assert sha(source) == sha(source_copy)
        assert int(values["Data package"]) == 1367
        sri = (folder / f"{stem}.sri").read_text()
        assert int(re.search(r"NrOfFullTimePoints:\s*(\d+)", sri)[1]) == 1367
        sidecar = folder / f"{stem}_description.json"
        stated_age = json.loads(sidecar.read_text())["age"] if sidecar.exists() else None
        comparisons = {}
        for age in AGES:
            context = PipelineContext(
                recording.channels,
                recording.sfreq,
                recording.montage,
                BaselineWindow(begin, end),
                participant_age_years=age,
            )
            predicted = Pipeline.build(preset, context).push(recording.times, recording.intensities)
            comparisons[age] = {
                "hb": metrics(predicted["hb"], hb, start),
                "filtered": metrics(predicted["filtered"], filtered, start),
            }
        matches = [
            age for age, checks in comparisons.items() if all(c["pass"] for c in checks.values())
        ]
        assert len(matches) == 1, (folder, matches)
        age = matches[0]
        independent = independent_mbll(mat, age, start)
        independent_post = (
            independent_filter(independent, recording.sfreq, start) if moving else independent
        )
        independent_checks = {
            "hb": metrics(independent, hb, start),
            "filtered": metrics(independent_post, filtered, start),
        }
        assert all(c["pass"] for c in independent_checks.values())
        # Confirm the serialized channel labels agree with the input's wavelength-1 pair order.
        expected_pairs = [
            f"S{s}-D{d}" for s, d in mat["SD"].MeasList[mat["SD"].MeasList[:, 3] == 1, :2]
        ]
        for suffix in ("AROrders_TSI.txt", "GLMResults_TSI.txt"):
            labels = re.findall(r"^(S\d+-D\d+):", (folder / f"{stem}_{suffix}").read_text(), re.M)
            assert labels and len(labels) % 48 == 0
            assert all(labels[i : i + 48] == expected_pairs for i in range(0, len(labels), 48))
        item = {
            "folder": str(folder.relative_to(ROOT)),
            "matching_age": age,
            "sidecar_age_now": stated_age,
            "sidecar_consistent": stated_age is None or str(age) == stated_age,
            "filters": "moving-average LP+HP" if moving else "none",
            "first_processed_index": start,
            "samples": len(hb),
            "pairs": 48,
            "checks": comparisons[age],
            "independent_checks": independent_checks,
            "all_candidate_age_checks": comparisons,
            "source_sha256": sha(source),
            "hb_sha256": sha(hb_path),
            "filtered_sha256": sha(filtered_path),
            "filtered_equals_hb_after_baseline": bool(np.array_equal(filtered[start:], hb[start:])),
            "hb_sum_max_error": float(np.max(np.abs(hb[:, :48] + hb[:, 48:96] - hb[:, 96:]))),
            "filtered_baseline_nonzero": bool(np.any(filtered[:start])),
            "filtered_sum_max_error_after_baseline": float(
                np.max(
                    np.abs(filtered[start:, :48] + filtered[start:, 48:96] - filtered[start:, 96:])
                )
            ),
        }
        records.append(item)
        cached[(stem, age, moving)] = (hb, independent)

    contrasts = []
    for a, b in combinations((30, 34, 50), 2):
        first, expected_first = cached[("S03R1_TRIM", a, False)]
        second, expected_second = cached[("S03R1_TRIM", b, False)]
        observed_delta, expected_delta = second - first, expected_second - expected_first
        checks = metrics(expected_delta, observed_delta, 78)
        assert checks["pass"]
        contrasts.append(
            {
                "ages": [a, b],
                "max_abs_signal_difference": float(np.max(np.abs(observed_delta[78:]))),
                "independent_delta_check": checks,
            }
        )

    result = {
        "scope": (
            "All Hb NTC exports currently under data/raw/ts-exports; settings, input identity and "
            "channel-label structure. GLM statistics, AR model orders and protocol interval "
            "semantics are not numerically validated."
        ),
        "tolerance": (
            "Per species, max absolute error <= 1e-8 + 1e-5 * max(abs(TS output)); "
            "rows 78 through 1366, all channels; no gain fitting or time shifts."
        ),
        "records": records,
        "age_contrasts": contrasts,
    }
    (OUT / "audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Turbo-Satori export audit",
        "",
        result["scope"],
        "",
        result["tolerance"],
        "",
        "| Folder | Matching age | Sidecar age now | Filters | Hb maximum error | "
        "Filtered maximum error |",
        "| --- | ---: | ---: | --- | ---: | ---: |",
    ]
    for item in records:
        lines.append(
            f"| {item['folder']} | {item['matching_age']} | {item['sidecar_age_now'] or 'absent'} "
            f"| {item['filters']} | {item['checks']['hb']['max_abs_error']:.3g} "
            f"| {item['checks']['filtered']['max_abs_error']:.3g} |"
        )
    lines += [
        "",
        "Every input matches its canonical published-dataset file by SHA-256. All ten NTC files "
        "have 1,367 samples, 48 pairs and finite values. All unfiltered files have 78 zero "
        "baseline rows. Values after the baseline agree with both the application pipeline "
        "and an independent direct Beer-Lambert solve plus FIR reconstruction where enabled.",
        "",
        "Important distinctions:",
        "",
        "- S01R1/default still contains age-30 output, despite the age-32 sidecar added after "
        "export. That sidecar is not evidence of the settings used for the existing output.",
        "- All three new S03R1 age folders have no Hb filters enabled. Their filtered and "
        "unfiltered outputs agree after the baseline. These validate the age-dependent "
        "conversion; they are not moving-average TS_INSPIRED exports.",
        "- The filtered export's pre-baseline display rows are excluded from Hb comparison. "
        "They are not valid converted Hb samples.",
        "- AR/GLM channel-label order was checked, but their statistical algorithms and "
        "protocol interval semantics were not validated.",
        "- Results establish the effective numerical age of these exports. They do not "
        "independently establish general missing-sidecar defaults, sidecar parsing rules "
        "or reset/reload behavior.",
        "",
        "## Controlled S03R1 age differences",
        "",
        "| Ages | Maximum signal difference | Error in independently predicted difference |",
        "| --- | ---: | ---: |",
    ]
    for contrast in contrasts:
        lines.append(
            f"| {contrast['ages'][0]} to {contrast['ages'][1]} "
            f"| {contrast['max_abs_signal_difference']:.6g} "
            f"| {contrast['independent_delta_check']['max_abs_error']:.3g} |"
        )
    (OUT / "audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "records": [
                    {
                        k: v
                        for k, v in item.items()
                        if k
                        not in (
                            "all_candidate_age_checks",
                            "source_sha256",
                            "hb_sha256",
                            "filtered_sha256",
                        )
                    }
                    for item in records
                ],
                "age_contrasts": contrasts,
            },
            indent=2,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
