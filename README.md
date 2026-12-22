# Searching public telescope archives for unlinked Solar System bodies with AI agents

An independent project by **Yevhenii Tarnopolskyi** (United States; no degree, no institutional affiliation), started in late November 2026. A team of AI agents — Claude Code sessions (Anthropic) that plan, write code, run the pipelines and measure, and OpenAI Codex sessions that act as a second, independent checker — searches public archival images from DECam and CFHT for asteroids and more distant bodies that were imaged but never linked into orbits, and measures them to the standard of the Minor Planet Center (MPC).

Nearly all code and analysis was written by the agents. I set the goals, fix rules and thresholds before results are seen, and approve every outside submission.

## Where it stands (21 December 2026)

- **Accuracy on known objects:** 635 known objects recovered blind on 2021 DECam frames; for 392 reference objects the median offset from MPC orbits is **0.075″**, 98 % within 0.25″. Our positions agree with the observatory pipeline's own MPC-reported positions for the same exposures to a median of 0.096″, including a small constant offset between the two reductions (see the status).
- **Candidates:** 36 bodies (304 positions) with no catalogue match after independent re-measurement; 12 assembled, not yet submitted (18 December).
- **Outside record:** from 19 to 21 December 2026 observations of seven distant objects (159 positions; the 11 of one of them were marked by the MPC as near-duplicates, so another observer probably reported it earlier) and of five known objects (53 positions) were reported to the MPC, after one identification of a known object on 2 December. Receipt was acknowledged; **there are no MPC decisions or designations yet**, and my verification as an archival submitter (requested 16 December) is pending.
- **Failure on record:** the deep stacked search for distant objects failed its own control on 18 December 2026 and passed it on 20 December after a masking error was fixed (details in the status).

Full status: [`STATUS.md`](STATUS.md).

## How the work is kept honest

- **Rules before results.** Every threshold goes into a dated log before the data it applies to are examined; later changes are logged with their dates too. The pipeline refuses to run with a rule file whose hash is not in the log ([`code/engine/rules.py`](code/engine/rules.py)).
- **Controls on every field.** Injected synthetic objects (recovery must be ≥ 70 %) and time-shuffled control runs (at most one false multi-night link in ten) — [`code/linking/fakes.py`](code/linking/fakes.py), [`code/controls/cv_dshuf.py`](code/controls/cv_dshuf.py). A field that fails is reported as failed.
- **Independent re-measurement.** A separate session with no stake in the result re-measures every candidate from raw frames and re-checks it against the full MPC catalogue and against unlinked tracklets in the MPC Isolated Tracklet File.
- **Nothing leaks before submission.** One network layer with a host allow-list that refuses any request carrying the position of an unpublished candidate ([`code/engine/net.py`](code/engine/net.py)); all checks against known objects run locally.
- **Every result carries provenance** — hashes of code, rules and environment ([`code/engine/prov.py`](code/engine/prov.py)) — and an explicit status; a network failure is never counted as a negative result ([`code/engine/status.py`](code/engine/status.py)).
- **Errors are logged with how they were caught** ([`docs/snapshot_2026-12-02/failure_catalogue.md`](docs/snapshot_2026-12-02/failure_catalogue.md)).

## What is in this repository

| path | content |
|---|---|
| [`STATUS.md`](STATUS.md) | current state, measured numbers only |
| [`docs/validation_known_objects_2026-12-18.md`](docs/validation_known_objects_2026-12-18.md) | the 635-object accuracy test |
| [`code/`](code/) | a curated part of the working code: astrometry (PSF and trailed-source fitting, Gaia DR3 calibration), same-night shift-and-stack measurement, orbit propagation and synthetic objects, controls, the rules/network/provenance engine, and the task dashboard the agents report to. See [`code/README.md`](code/README.md) for each file, the checks run and the changes made for this copy |
| [`docs/snapshot_2026-12-02/`](docs/snapshot_2026-12-02/) | method, rule log excerpt, failure catalogue, agent organisation and an earlier validation, as written on 1–2 December 2026 (numbers as of then) |

**Not yet published:** the main-belt search and linking code that found the current candidates (after the MPC processes the first batch, so the candidates are on record first), and the distant-object linker and deep search (its control now passes; also after the MPC processes the first submissions). Candidate positions, epochs, fields and internal labels are published only after submission. The code here imports modules that are not included, so it shows the method rather than running end to end.

## Licence

MIT — see [`LICENSE`](LICENSE).

Questions and corrections are welcome as GitHub issues.
