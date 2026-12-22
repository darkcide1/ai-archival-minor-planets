# Code: a curated selection

**This code was written by Claude (Anthropic's AI model, running in Claude Code sessions) under the direction of the researcher.** The researcher set the goals, rules and acceptance criteria; he did not write the code.

It is **research-grade and not packaged**. The files are copied from a larger working tree; the only edits are listed under "Changes in this copy" below. They import sibling modules that are not included (download helpers, configuration, catalogue access), so they will not run as they are. They are here to show the method, not to be installed. There are no data files, and no unpublished candidate data.

| Path | What it shows |
|---|---|
| `stacking/stack.py` | Shift-and-stack (synthetic tracking) of same-night DECam sequences around a predicted position: resampling onto a moving grid, a rate-offset grid, per-frame matched filtering with each frame's own (trailed) PSF, inverse-variance combination with outlier clipping, empirical SNR renormalisation, forced per-frame measurement, and injection of synthetic moving trailed sources. |
| `astrometry/psf.py` | Elliptical Moffat PSF with pixel integration, a trailed-source model (the PSF convolved with a line segment whose midpoint is the mid-exposure position), and weighted least-squares fits with linear flux and background solved exactly (variable projection). |
| `astrometry/frame.py` | Calibrated cut-outs: background and noise, data-quality masks interpreted by pipeline version, a local Gaia DR3 astrometric correction in pixel space (offset or affine, proper motions applied), an empirical PSF from Gaia stars, and zero points. Mid-exposure time from shutter headers. |
| `linking/orbit.py` | Observer position without network access, two-body propagation (with a fixed Kepler solver: convergence check, bisection fallback, explicit error), and sky positions of synthetic bodies. Includes a self-test against numerical integration. |
| `linking/fakes.py` | Synthetic-body generator for injection–recovery: true bound Kepler orbits across distance classes from 30 to 1500 au, mixed "regular" and "wild" kinematics, and solar or red colours. |
| `linking/common.py` | Shared helpers used by `fakes.py` and `controls/cv_dshuf.py` (paths relative to the tree, a TAP query wrapper for the public NOIRLab Data Lab service). |
| `controls/cv_dshuf.py` | The time-shuffled control used in field acceptance. Each night takes another nearby night's epoch (a derangement), which destroys real motion and keeps everything else. Ten distinct derangements per field, chosen deterministically. |
| `engine/status.py` | Closed list of row statuses. A row without a status cannot be written, and a network failure is its own status, never a negative result. |
| `engine/rules.py` | Rule files whose sha256 must already be in the dated rule log, otherwise a run refuses to start. There is no flag that skips this. |
| `engine/net.py` | The single network layer: a host allow-list, explicit `NET` status after retries with no substitution, and **a guard that refuses any request carrying a registered unpublished-candidate position**. |
| `engine/prov.py` | Provenance written with every result: hashes of code, rule and environment, device and versions. |
| `engine/__init__.py` | Package root. |
| `dashboard/dash.py` | Command-line tool through which AI sessions register tasks (with "why", "what it may give" and a progress sensor), goals and decisions waiting for the human. A local page reads these files. Its user-facing strings are in Russian. |

Requirements, as used in the project: Python 3.9–3.13, numpy, scipy, pandas, astropy, sep, requests, and PyTorch (MPS or CUDA) for the GPU stacking code that is not included here.

## Changes in this copy (18 December 2026)

- `dashboard/dash.py`: current version (8 December 2026). The GPU machine's nickname is replaced by `gpu` in comments and CLI choices, so this copy's options differ from the working one.
- `engine/__init__.py`, `rules.py`, `prov.py`: the GPU machine's nickname in comments is replaced by "the GPU machine". `rules.py` also falls back to the `tomli` package on Python < 3.11 (same API).
- `linking/orbit.py`: self-test inputs replaced by arbitrary epochs and a generic sky position; the optional cross-check against a module that is not included is now skipped with a message instead of failing.
- `astrometry/frame.py`: two unused local variables removed (reported by pyflakes); no change in behaviour.

Checks run on this copy: every file compiles; `pyflakes` reports no problems except star imports in `linking/fakes.py`; `python linking/orbit.py` prints `SELFTEST OK` (Kepler propagation agrees with RK4 integration to better than 1e-9 arcsec for orbits at 30-1500 au).

## Not included yet, and why

- **The main-belt search and linking code** that produced the current candidates and the 635-object accuracy test. It will be published after the MPC has processed our first batch of observations of new objects, so that the candidates it found are on record first.
- **The multi-night linker for distant objects** (`linking/link.py` in the working tree) and the deep stacked search that feeds it. On 18 December 2026 the deep search failed its own known-object control. The cause: it masked every pixel the archive's data-quality mask flags, including the "transient" flag that the processing pipeline puts on moving objects themselves. After a fix the search passed its control on 20 December 2026; the code will be published after the MPC has processed the first submissions. The astrometry code in this repository (`astrometry/frame.py`, `dq_bad`) deliberately does not mask transient, cosmic-ray or streak flags and is not affected.
- Download helpers, configuration and catalogue access, which hold machine-specific paths and settings.

