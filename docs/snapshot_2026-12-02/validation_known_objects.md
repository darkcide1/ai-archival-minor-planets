> **Historical snapshot.** Written 1–2 December 2026; numbers and statuses are as of that date and some are superseded. Current state: [`../../STATUS.md`](../../STATUS.md).

# Validation on known objects

Only numbered or designated objects appear here. O−C means measured minus JPL-predicted position, in arcseconds. "Scatter" is 1.4826 × the median absolute deviation (MAD).

## 1. Single-frame and trailed astrometry, NEO pipeline v2 (measured 22 Nov 2026)

| Sample | N positions (objects) | median O−C RA / Dec | scatter RA / Dec |
|---|---|---|---|
| DECam, slow numbered asteroids, SNR ≥ 30 | 147 (63) | −0.005 / −0.007 | **0.025 / 0.021** |
| DECam, numbered NEA (337866) at 419″/h, 5–9″ trails | 2 (1) | +0.053 / −0.012 | – |
| ZTF, slow numbered asteroids, SNR ≥ 10 | 15 (10) | +0.010 / −0.010 | 0.050 / 0.049 |
| ZTF, numbered NEAs at 300–1800″/h, 2–15″ trails, SNR ≥ 10 | 178 (43) | −0.037 / −0.041 | **0.112 / 0.157** |

- Pre-registered gate G2 (trailed-NEO astrometry, pass if scatter ≤ 0.2″): **passed on ZTF**. On DECam it **cannot be measured**: numbered NEAs at 5–30″/min almost never fall on a DECam exposure (1 object in 697 close approaches).
- Not everything was explained. One object's trailed DECam positions lie 0.5–2″ ahead of JPL, cause unknown, and it is reported separately rather than dropped silently. Trailed injected sources have heavier tails than their formal errors in 9–50 % of nights. The working assumption is blends with static sources, which is not proven, so trailed positions with SNR < 10 are treated as provisional.

## 2. Stacked astrometry of faint numbered asteroids (shift-and-stack, 21 Nov 2026)

There were 140 numbered asteroids with V 21.9–24.5 in 4 DECam fields.

- Detection fraction relative to the median single-frame depth m5: the stack finds 100 % down to m5, against 42 % for single frames in the last 0.5 mag. At m5+0.5…+1.0 the stack finds 53 %, against 6 % for single frames.
- Median SNR gain on the same objects: +0.69 mag (ideal +0.78).
- Stacked positions against Horizons, SNR ≥ 8 (N = 69): robust σ **0.137″ (RA) / 0.078″ (Dec)**. This is worse than single frames because of resampling, so per-frame positions are preferred where a frame has SNR ≥ 5.

## 3. Astrometry of slow distant movers against JPL (2 Dec 2026)

Before any re-measurement of linked short-arc distant candidates, the measurement code was validated on **numbered bodies with a ≥ 5.5 au** (slow movers like TNOs), selected with a fixed random seed and without looking at O−C:

| | Value |
|---|---|
| Positions / bodies / nights | 99 / 31 / 39 |
| Median O−C RA / Dec | −0.001″ / −0.003″ |
| Robust σ RA / Dec | **0.048″ / 0.066″** |
| Largest absolute O−C | 0.30″ |
| Median SNR | 14.8 |
| Fraction with \|z\| > 3 in RA | 5.1 %, above the pre-set 3 % limit, so the test **did not pass as written** |

With an error floor of 0.04″ the |z| > 3 fraction drops to 0 % (χ²/n = 0.85). The floor was chosen after the test, so the conditional result is reported separately and the decision is left to the human. 28 frames gave no measurement, 15 of them because the archive pipeline had flagged the moving object itself as a transient. This is a known class of problem (see defect 12 in `failure_catalogue.md`).

## 4. Known TNOs as positive controls in the TNO search

| Field | Known object | Result |
|---|---|---|
| DECam M83, 2021 (real search: 0 candidates) | **2026 HM17** (V 22.5, 35 au) | Detected and linked over 3 nights, with an rms of 0.08″ for the best 5 points. It does not pass the survey rule *by construction*: its arc on the CCDs is 18.15 days (< 19), and only one night has two independent windows (< 2). This was reported as a known limitation, not hidden. |
| DECam M83, 2021 | 2026 GA21 (V 22.7) | On the CCDs for 2 nights only, which the rule does not allow |
| First DECam pilot field (2014) | 2019 GJ23, 2014 FZ61, 2020 DH6, 2014 FM62 | recovered |
| First DECam pilot field (2014) | 2014 FB62, 2014 FC62, 2014 FN62 | missed: chip edges or masks on early tiles (one on a CCD edge with 15 % coverage) |

Lesson from the known-object checks: SkyBoT turned out to be **incomplete** for recently designated TNOs. Every candidate is therefore also propagated against all TNOs and Centaurs in the JPL small-body database, locally, before anything is called unidentified.

## 5. Re-identification of "new" objects as known ones

Independent re-checks repeatedly turned "new" objects into known ones. One of two multi-night candidates from the first wave proved to be an object of Cerati et al. (a, e, i and H all agree). Two of the 49 short-arc candidates match Cerati objects. Each case was traced to its cause, and the checking rules were tightened before further counting (status brief of that time, superseded by `../../STATUS.md`).
