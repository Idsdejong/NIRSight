"""Turbo-Satori's methods: stages that compute what Turbo-Satori 2.2.2 (TS) computes.

One module per stage kind, each with its params dataclass (mirroring TS's settings) and its
``Method``; ``registry.py`` lists them under the method name ``ts``. Every rule comes from spec
"TS facts"; a rule TS doesn't show is a published default, listed in the method's ``assumed``.

The rules that hold for every ``ts`` method:

- Samples are numbered from 0 as they are pushed, as TS numbers them after a run reset.
- TS works with its own sample rate (``common.ts_rate``), not the source's.
- Nothing is computed before TS's baseline ends (``common.first_ready_index``): the output there
  is 0, as in TS, not NaN. This is the one exception to the NaN rule.
- TS's deliberate behaviour is reproduced, float32 settings and odd constants included; a TS bug
  is not, unless the user asks for it as a separate method.

May import: core, processing.base, processing.params (a test checks it), so a TS method never
depends on a standard one.
"""
