> **Historical snapshot.** Written 1–2 December 2026; numbers and statuses are as of that date and some are superseded. Current state: [`../../STATUS.md`](../../STATUS.md).

# Methodology and acceptance tests

This document summarises the project's internal method notes, which are in English and Russian. Numbers are measurements unless they are marked *(estimate)*. No positions, epochs or orbits of unpublished candidates are given.

## 1. Data

| Archive | Instrument | Use |
|---|---|---|
| NOIRLab Astro Data Archive | DECam (CTIO 4 m), InstCal frames | main source: TNO shift-and-stack, NEO precovery, Planet Nine catalogue search (NSC DR2) |
| CADC | CFHT MegaCam (Elixir frames) | TNO discovery data in deep fields |
| ESO archive | VST/OmegaCAM | TNO discovery data |
| IRSA | ZTF | NEO precovery of fast movers |
| Data Lab / ESA | Gaia DR3, Legacy Survey DR10, NSC DR2 | astrometric and photometric reference, static-source veto |

Field-night selection, for the first DECam pilot: 1.16 million archive products were reduced to 640 000 unique exposures, because the archive lists several processing versions of one exposure. These were grouped per night by friends-of-friends on the pointing centres, giving 4 375 field-nights with at least 6 frames over at least 1.5 hours. Field-nights were ranked by stack depth, ecliptic latitude, distance from opposition and revisits, with a penalty for programmes already searched for TNOs.

## 2. TNO search by shift-and-stack (per CCD tile, per night)

1. Each exposure: background subtraction, per-pixel noise, saturation and bad-pixel masks, scaling to a common zero point.
2. Resampling onto a reference pixel grid. The WCS is evaluated every 32 pixels, with bilinear interpolation, on the GPU.
3. Static sky: a per-pixel median template, with bright template pixels masked.
4. A matched filter for each frame, using that frame's own PSF. Per-frame SNR is clipped (cosmic rays, main-belt asteroids, glints) and summed in time groups of at most 10 minutes.
5. **Synthetic tracking.** The SNR is summed along tracks for every velocity of a grid that covers all bound heliocentric orbits at 25–2000 au seen from Earth on that date (300 000 Monte-Carlo orbits; 2 762 velocities for the first field). Each velocity's SNR map is renormalised by its own robust standard deviation.
6. **Null search.** The same grid is rotated by 180°, to prograde rates that no bound TNO can have near opposition. This gives an empirical false-positive density per CCD.
7. Peak cuts, identical for the real search, the null search and injected objects: half-night consistency, quarter-night coverage, at most 30 % of the signal in one time group, a χ² of group fluxes, and a static-flux veto.
8. **Injected objects.** 40 synthetic moving sources per tile are injected into the *native* frames before resampling, so their recovery includes resampling, template self-subtraction, masking and clipping.
9. **Final threshold.** The lowest SNR at which the null search gives ≤ 0.05 false candidates per CCD.

Measured on the first field-night (25 CCDs): 50 % completeness at r = 25.21 ± 0.02 (Legacy Survey DR10 scale), and a final threshold of SNR ≥ 8.75. Calibration finding: the archive zero points of that season's VR frames were about 1.2 mag off compared with Legacy Survey stars (266 stars, robust σ 0.09 mag). Every tile is therefore calibrated against the reference catalogue itself.

### Multi-night linking (survey pipeline)

Detections from stacked time windows are linked across nights with a 5-parameter model: constant barycentric distance (1/γ), uniform tangential motion, and light time included (`linking/link.py` in the working tree; not yet published). Seeds are detection pairs on different nights that admit a bound orbit for some γ in [1/1600, 1/28] au⁻¹. Further nights are searched at the predicted place, and the track is then fitted exactly. Survey track rule (pre-registered and tightened over time): ≥ 3 nights, arc ≥ 19 days, a rate check in every window, and the object found in ≥ 2 independent windows of the same night on at least two nights. The last condition was added after one field gave 110 false links in 10 controls: one point per night on three nights gives 6 measurements for 6 orbit parameters, so almost any triple "fits".

### Field acceptance (fixed before counting)

A field is used for a real search only if, on that field:

- **≥ 70 %** of the available injected objects (r 23.5–24.5, on usable pixels, in windows on ≥ 3 nights with an arc ≥ 19 days) are recovered as rule-passing tracks, with at least 30 available, **and**
- **≤ 1 false multi-night link in 10 time-shuffled control runs.** The night epochs are deranged, so real motion is destroyed and noise, artefacts and static sources are kept (`code/controls/cv_dshuf.py`).

Per-field results of that time were in a status brief that is superseded by `../../STATUS.md`.

### Crowded fields (Galactic bulge)

Star masks covered 84–99 % of the area in a one-night test, so masking was abandoned. **Difference imaging** was used instead: a delta-function-basis kernel (Bramich 2008), 17×17 pixels plus background, fitted on 256×256-pixel blocks. In one night on 19 CCDs it recovered 56.9 % of injected objects, with 74 % of the area usable. The multi-night stage then **failed** its pre-set false-link bar. A stricter rule was frozen with checksums before any new data were looked at, and it is being tested only on nine nights it has never seen.

## 3. NEO precovery pipeline (v2)

These are designed for known objects with an uncertain predicted position.

- **Measurement:** a PSF fit, with trailed sources modelled as the PSF convolved with the predicted motion. The position is the trail midpoint, which is the position at mid-exposure (`code/astrometry/psf.py`).
- **Astrometric calibration:** a local Gaia DR3 solution for each CCD in pixel space, as an offset or an affine term chosen by the residuals. Proper motions are applied, and star centres come from the same PSF fit as the target (`code/astrometry/frame.py`). Median solution rms: 0.016″ (DECam), 0.037″ (ZTF).
- **Timing:** ZTF mid-exposure is taken from the shutter open/close header times, not the commanded start. Using the commanded start caused a +0.92 s lead, which was found by validation.
- **Static-source veto:** a same-night static mask, plus another-night or difference-image check.
- **Orbit check:** Find_Orb with all planets as perturbers. Fits containing new positions are run without automatic 3σ rejection, because that rejection removed correct positions on short arcs before they could pull the orbit.
- **Gates G1–G6**, pre-registered, including a null test with 300–2000 wrong-position trials per night, and a human look before anything is sent.

Shift-and-stack for faint NEOs (`code/stacking/stack.py`): frames are resampled onto a grid that moves with the prediction, a small grid of rate offsets covers the rate uncertainty, and each frame is matched-filtered with its own PSF. Measured depth gain for 4–6 frames: **+0.6 to +0.9 mag**, which is 85–95 % of the ideal √N gain.

## 4. Planet Nine coverage

- Reference population: Brown & Batygin (2021), 100 000 objects. Using the model's survey flags and an emulation of Holman et al. (2025), published surveys exclude 82.15 %.
- Our search: NSC DR2 DECam single-frame catalogues up to 2019, |b| > 15°, V < 22.5, 910 tiles. Injected planets: 10 987 of 12 258 recovered (90 %) on 86 tiles. Candidate linkages: 0, and false linkages in controls: 0.
- The design note written before any code estimated the false-pair rate from the volume of possible second-night positions. At 30–300 au it is about 200 false pairs over 1 532 deg² with a 3-day gap, and about 75 000 without removing asteroids *(estimate)*. The conclusion was that two exposures per night with a ≥ 20-minute gap reduce false pairs by a factor of hundreds. Only areas with such pairs were treated as primary.

## 5. Risks registered before coding (excerpt from the design note)

| Risk | Countermeasure decided in advance |
|---|---|
| Self-subtraction of slow objects by a same-night median | compare nights with each other; rate floor documented |
| Streaks and artefacts that a velocity-flip null cannot catch | a second null: shuffled night epochs; peak-density maps per CCD |
| A static-source check limited by catalogue depth | use DECam's own second epoch; with no second epoch the status is "not checked", never "clean" |
| An empty or truncated catalogue response taken as "no stars" | error, retry, explicit `NET` status |
| Different library versions, Kepler-solver non-convergence at e → 1, RA averaging across 0h | one environment, tests on known cases before running |
| Header clock offsets (seen up to 22 s) | time audit against known asteroids |
| Network loss, OS reboots, full disks | unit of work = one exposure × CCD; status in a database; safe to repeat |
| Thresholds tuned after looking at data | rules logged before counting; afterwards only stricter |
| Coordinate leaks | local checks only: MPC files, MPCORB, local ephemerides |
| The "discovery" is already known (Cerati, DES, OSSOS, Rubin) | checked against MPC files and published lists before the word "new" is used |

## 6. Identifications of ITF tracklets (other observers' data)

An ITF tracklet is paired with a designated object, the published observations plus the tracklet are fitted with an N-body model, and the following must hold together: the added tracklet is consistent (p ≥ 0.0027), the same fit with the tracklet shifted by 1″ in four directions is rejected, and rate and position-angle differences stay within fixed limits on each night pair. Controls: 0 of 188 shifted pairs pass, and 0 of 593 in an extended control. Before the single submission, the re-check repeated all of this on freshly downloaded MPC data and measured the object on public DECam frames. Our own positions had to fall within max(3σ, 0.3″) of the orbit, and the same measurement at 8 positions shifted by 5″ had to find nothing.
