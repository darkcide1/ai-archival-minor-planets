> **Historical snapshot.** Written 1–2 December 2026; numbers and statuses are as of that date and some are superseded. Current state: [`../../STATUS.md`](../../STATUS.md).

# The rule log: fixing thresholds before counting

## The idea

Every AI session in the project must write a rule or threshold into one shared, dated log **before** it counts the data the rule applies to. Each entry records:

- date and time, and which session wrote it;
- the rule (old → new) and the reason;
- whether the author **had seen the data** before writing it;
- the direction of the change (stricter or looser);
- which objects or fields are affected.

A change made after seeing data may only make a rule **stricter**, and it is marked as such. A failure is written as an explicit status, never as a negative result. Since 24 November, rule files used by the newer engine must have their sha256 in the log, or the run refuses to start (`code/engine/rules.py`).

By 2 December 2026 the log held about 1 340 entries, mostly in Russian. Below are 15 representative entries, translated and shortened. Candidate identifiers, positions, epochs and file paths are removed, and designated objects are named only where the entry concerns them. Session names are role names (for example *architect*, *verify*, *scout*) or model names.

---

### 1. 23 Nov, verification session: a stricter rule after seeing data (marked)
**Rule:** a position whose trail carries the archive pipeline's cosmic-ray flag is excluded.
**Reason:** about 60 % flux loss on such trails (defect 12). **Data seen:** yes. **Direction:** stricter. **Affected:** 2023 JA4, one frame of 2021 LL15.

### 2. 23 Nov, verification session: a gate before any package is marked "ready"
**Rule:** a package gate. (G2) The reported position equals the source position on the frame to 0.02″. (G3a) The observation time is the mid-exposure from the raw header, to 0.1 s. (G3b) Along-track offsets from JPL agree to 0.3″ across exposures of different length in a night. (G4) An independent Find_Orb fit with all major perturbers, no rejected points, WRMS growth ≤ 10 %, residuals ≤ 3σ. (G8) No two observations of one object with identical time and filter.
**Reason:** to catch the defect classes found that week before anything is sent.

### 3. 23 Nov, verification session: a defect found while writing the gate
**Rule:** the orbit fitter had been run with automatic perturber selection (defect 3), so the gate now sets the full perturber list explicitly.
**Data seen:** yes. **Direction:** stricter; **all** packages with a fitter verdict are re-checked.

### 4. 23 Nov, TNO session: fixing a contaminated test
**Rule:** random control circles for the chance-probability test must not be placed near injected sources or predicted positions.
**Reason:** defect 13. The overlap had inflated the thresholds. **Direction:** a test correction that lowers the thresholds. This is the rare case of a change in the looser direction, and it is logged openly with its reason.

### 5. 25 Nov, scout session: a feasibility test, written before counting
**Rule:** the test "link ITF tracklets between nights" uses a random selection of 6 lunations with a fixed seed. A link needs ≥ 3 nights and ≥ 6 points, and a heliocentric two-body fit with rms ≤ 0.5″, every point ≤ 1.5″, a = 0.8–60 au and e < 0.95.
**Later acceptance (architect):** 57 real links, 5 null links in 18 runs (2.9 %), and 63 of 70 injected recovered. However, *all* 57 links had a = 1.7–7.9 au: the test finds main-belt asteroids, not TNOs. Decision: the method works but does not serve the goal, so it was shelved.

### 6. 25 Nov, scout session: tightening after the first look (marked)
**Rule:** the original criterion failed on the null runs (hundreds of chains of ≥ 3 detections in nulls, not 10 %). Under the stricter version only chains of ≥ 5 detections on ≥ 3 nights count, and targets with > 5000 detections per frame are dropped.
**Note:** the original criterion is recorded as **NOT passed**. The stricter variant is labelled "stricter, chosen after looking" and needs confirmation on new targets (a separate test, written before downloads).

### 7. 25 Nov, scout session: a test that said "no"
**Rule (written before counting):** CFHT is useful for short-arc distant objects if ≥ 60 targets outside the DECam list have ≥ 3 CFHT nights.
**Result:** 35 < 60, so **NOT USEFUL**. Nothing was downloaded.

### 8. 25 Nov, architect: what counts as a result when the null cannot be estimated
**Rule:** after 70 targets, more than 20 % had "null not estimated", because orbit clouds grew and shifted control positions fell off the downloaded CCDs. Decision, recorded before continuing: the **main result counts only objects with an estimated null** (≥ 4 usable shifts). Links without one are listed on a separate line and are not counted as findings.

### 9. 26 Nov, architect: other-year searches for the strictest candidates
**Rule (written before any plan or pixel):** a frozen pipeline, with an expected-SNR threshold of m5 − 0.96.
**Result:** no usable frames from other years for any of the four, so status NO_DATA. **The threshold is not changed after the look.** An executor's remark that one frame would qualify at a looser threshold is recorded as "reference, not result".

### 10. 27 Nov, Planet Nine pilot: stopping early when the verdict cannot change
**Rule:** two of the pre-set pass conditions had already failed. Our catalogues had 3.30× more detections than NSC (limit 3×), and CPU time was more than 3× the estimate. The remaining runs could not change the verdict, so they were marked NOT_RUN, and the machine went to the higher-priority task. **Direction:** stricter (less computation, same verdict).

### 11. 29 Nov, survey pipeline: the field acceptance bar
**Rule (one rule for the whole pipeline; after counting, only stricter):** ≥ 70 % of injected bodies recovered. Synthetic bodies are drawn from a bound-orbit model at 30–80 au, 1 500 per field, uniform in r from 22.5 to 25.5. Only bodies with r 23.5–24.5 that lie on usable pixels, in windows on ≥ 3 nights with an arc ≥ 19 days, count towards the fraction. "Found" means a rule-passing track assembled from that body's own points.

### 12. 29 Nov, architect: tightening the track rule after a control failure
**Measured:** in one field, 7 of 10 injected objects were found, but there were 110 false links in 10 shuffled controls. Real tracks were neither released nor viewed.
**Reason:** one point per night × 3 nights gives 6 measurements for 6 orbit parameters, so almost any triple fits.
**Rule (for ALL fields, stricter):** in addition to ≥ 3 nights and an arc ≥ 19 days, the body must be found in ≥ 2 independent windows of the same night on at least two nights.

### 13. 30 Nov, architect: a staged check before a full download (a user request)
**Rule:** for a crowded bulge field, stage 1 uses one night and 20 CCDs that are already downloaded, and has a fixed bar of ≥ 30 % injected recovered. Only if it passes are further nights downloaded.
**Result:** stage 1 **did not pass** (not measurable with the star mask; 23.7 % with a variant, for reference only). The download of stage-2 nights was stopped and the downloaded data were kept. This led to the difference-imaging approach (entry 14).

### 14. 30 Nov – 1 Dec, crowded-field session: freezing a method before the test
**Rule:** the difference-imaging method and its thresholds are frozen with md5 checksums of all code before the 19-CCD count. After the multi-night stage failed (5 false links in the first control run, limit ≤ 1 per 10, "rule and thresholds unchanged"), a stricter variant was frozen again **before** any of the nine unseen nights were processed. Only those nine nights count towards its acceptance.

### 15. 1 Dec, architect: re-checking an identification before sending it
**Rule (all points must hold, otherwise NOT sent):**
(1) freshly downloaded MPC observations and ITF: the tracklet is still unlinked, and nobody else has linked it;
(2) the fit is re-run with the earlier thresholds (added tracklet p ≥ 0.0027; a 1″ shift rejected; rate and position-angle limits);
(3) an image check on public DECam frames: our own positions within max(3σ, 0.3″) of the tracklet and of the orbit, on ≥ 2 frames per night where such frames exist; brightness consistent with the object's H within 1 mag; nothing similar found at 8 positions shifted by 5″;
(4) the format checked against the current MPC documentation.
Sending only on the user's word. **Outcome:** all four points held: our own positions were 0.07″ and 0.05″ from the orbit. One caveat was recorded: each night had only one deep frame in the archive, so the "≥ 2 frames per night" part could not be exercised. The identification of **2026 EZ132** was submitted on 1 Dec 2026.

---

### A later entry worth noting (2 Dec): a noisy night is cut from every field

Written before any result of the affected field: in a field, a time window whose detection count exceeds 5 × the median over that field's windows is excluded from linking for **all** passes (injected, controls, real). The acceptance bars are unchanged. Reason: one night held 71 198 of about 168 000 detections, about 30 × the median. Fields that were already accepted are not re-run.
