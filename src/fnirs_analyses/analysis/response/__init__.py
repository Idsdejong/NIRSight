"""The Response GLM, modelled on Turbo-Satori's (docs/program/methods.md "Response GLM").

- ``hrf.py``: the two-gamma haemodynamic response.
- ``design.py``: one predictor per condition (its blocks convolved with the HRF) and the
  confounds (constant, linear trend, high-pass sines and cosines).
- ``ar.py``: AR models fitted by Burg's method, the order chosen by BIC, and prewhitening.
- ``glm.py``: the fit per channel (OLS, then refitted on prewhitened data) and contrasts.
- ``settings.py``: ``ResponseSettings``, the session settings for the GLM and its contrast pages.
- ``tracker.py``: ``ResponseTracker``, which refits on a worker thread as data arrive and
  publishes ``ResponseStatus``.

Status: unverified. Against TS's Sport2 exports (M12.4) every AR order equals TS's; the betas
correlate but differ in scale, and TS reports HbR with the opposite sign. Both are open questions
in docs/development/turbosatori/replication.md "Response".
"""
