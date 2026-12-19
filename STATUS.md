# Status on 18 December 2026

Only measured numbers. Terms: **candidate** = linked detections on our frames with no match in the MPC catalogue; **independently checked** = re-measured from the raw frames by a separate AI session and compared with the full MPC orbit catalogue by N-body propagation; **assembled** = files in the MPC's ADES format that passed all our pre-set checks.

## Outside record (Minor Planet Center)

| item | state |
|---|---|
| Identification of a known object (2026 EZ132): two of our archival positions linked to its 48 published ones | submitted 2 December 2026 (UTC), receipt acknowledged, under manual review; not yet reflected in the MPC orbit catalogue |
| Request to be verified as a submitter of archival astrometry (MPC Helpdesk) | filed 16 December 2026; no answer yet |
| Observations of new objects | none submitted; waiting for the verification above |
| Accepted observations, designations, papers | none |

## Accuracy on known objects (blind recovery)

DECam frames from 2021, one sky area. Every link found by the blind search was compared afterwards with MPC orbits.

| set | objects | positions | median RMS offset from MPC orbits | share of objects with RMS ≤ 0.25″ |
|---|---|---|---|---|
| all identified known objects | 635 | 25,578 | 0.097″ | 95.3 % |
| reference objects (numbered, orbit uncertainty U ≤ 1, ≥ 3 nights × ≥ 2 positions; rule fixed before counting) | 392 | 16,045 | 0.075″ | 98.2 % |

Direct comparison with the observatory pipeline's own MPC-reported positions for the same exposures: 184 positions of 22 numbered objects, median difference 0.096″, largest 0.19″. Details: [`docs/validation_known_objects_2026-12-18.md`](docs/validation_known_objects_2026-12-18.md).

## Candidates

| group | count | state |
|---|---|---|
| candidate new bodies | 36 bodies, 304 positions | all 36 independently checked: no catalogue match within 10″ |
| of these, assembled for the first submission | 12 bodies, 79 positions | waiting for the MPC verification |
| further linked detections in two other areas | under independent re-measurement | no numbers until finished |

Positions, epochs, fields and internal labels of candidates are not published before submission.

## Failures and open problems

- **Deep stacked search for distant objects (TNOs): failed its control on 18 December 2026.** The only known distant object bright enough in the test field was not recovered. Probable cause: the search masked every pixel flagged in the archive's data-quality mask, including the "transient" flag that the processing pipeline also puts on moving objects. A fix is in progress; that search reports no results until it passes. The main-belt search uses a different code path and is not affected.
- Many earlier "new" leads turned out to be known objects or other observers' unlinked tracklets; each is kept in the record with its cause (see `docs/snapshot_2026-12-02/failure_catalogue.md` for the early cases).

## Next

1. MPC verification of the submitter; then the first batch, with the acceptance rate reported whatever it is.
2. Final status (submitted / known / rejected, with reason) for every remaining candidate.
3. The distant-object search re-tested against its control, reported as pass or fail.
4. Publication of the search and linking code after the first batch has been processed.
