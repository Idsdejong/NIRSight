"""Command-line entry point for offline finger-tapping experiments."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import DATA_ROOT
from .runner import MODEL_NAMES, run_eda, run_full, run_s25_evaluation, run_training


def _add_common_paths(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--data-root", type=Path, default=DATA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))


def _add_model_options(parser: argparse.ArgumentParser, *, include_training: bool) -> None:
    parser.add_argument(
        "--models",
        nargs="+",
        choices=MODEL_NAMES,
        default=list(MODEL_NAMES),
        help="Models to run (default: all).",
    )
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--device", help="PyTorch device such as cpu or cuda (default: auto).")
    if include_training:
        parser.add_argument("--folds", type=int, default=5)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--epochs", type=int, default=100, help="Maximum GRU-D epochs.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fnirs-offline",
        description="Offline five-class fNIRS finger-tapping classification.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    eda = subparsers.add_parser("eda", help="Generate exploratory plots and quality checks.")
    _add_common_paths(eda)
    eda.add_argument("--subject", default="S02")

    train = subparsers.add_parser("train", help="Run subject-level CV and fit full S01-S24 models.")
    _add_common_paths(train)
    _add_model_options(train, include_training=True)

    s25 = subparsers.add_parser("eval-s25", help="Evaluate saved models on S25 only.")
    _add_common_paths(s25)
    _add_model_options(s25, include_training=False)

    full = subparsers.add_parser("full", help="Run EDA, training, S25, and comparison.")
    _add_common_paths(full)
    _add_model_options(full, include_training=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "eda":
        run_eda(args.data_root, args.output_dir, subject_id=args.subject)
    elif args.command == "train":
        run_training(
            args.data_root,
            args.output_dir,
            models=tuple(args.models),
            n_splits=args.folds,
            seed=args.seed,
            max_epochs=args.epochs,
            batch_size=args.batch_size,
            device=args.device,
        )
    elif args.command == "eval-s25":
        run_s25_evaluation(
            args.data_root,
            args.output_dir,
            models=tuple(args.models),
            batch_size=args.batch_size,
            device=args.device,
        )
    else:
        run_full(
            args.data_root,
            args.output_dir,
            models=tuple(args.models),
            n_splits=args.folds,
            seed=args.seed,
            max_epochs=args.epochs,
            batch_size=args.batch_size,
            device=args.device,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
