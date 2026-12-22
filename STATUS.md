# Status on 21 December 2026

The MPC record and the open problems are as of 21 December 2026; the accuracy test and the candidate counts are as of 18 December 2026.

Only measured numbers. Terms: **candidate** = linked detections on our frames with no match in the MPC catalogue; **independently checked** = re-measured from the raw frames by a separate AI session and compared with the full MPC orbit catalogue by N-body propagation; **assembled** = files in the MPC's ADES format that passed all our pre-set checks.

## Outside record (Minor Planet Center)

| item | state |
|---|---|
| Identification of a known object (2026 EZ132): two archival positions reported earlier by other observers and left unidentified, linked by us to its 48 published ones | submitted 2 December 2026 (UTC), receipt acknowledged, under manual review; not yet reflected in the MPC orbit catalogue |
| Request to be verified as a submitter of archival astrometry (MPC Helpdesk) | filed 16 December 2026; no decision yet |
| Observations of one distant object, 11 positions | submitted 19 December 2026, receipt acknowledged; the MPC marked all 11 as near-duplicates, so another observer probably reported it earlier |
| Observations of one distant object, 8 positions | submitted 20 December 2026, receipt acknowledged; an automated MPC notice on 21 December said that archival observations from this station need validation and approval before they can be processed |
| Observations of five further distant objects, 140 positions | submitted 21 December 2026 (22 December UTC), receipt acknowledged; no decision |
| Additional archival observations of five known objects — 2025 NJ192, 2026 EB179, 2026 DA92, 2026 DE69, 2026 DM91 — 53 positions | submitted 21 December 2026 (22 December UTC), receipt acknowledged; no decision |
| Decisions, designations, papers | none |

"Receipt acknowledged" means only that the files arrived in a valid format. These are reported observations, not discoveries: whether an object is new, and who reported it first, is for the MPC to decide.

## Accuracy on known objects (blind recovery)

DECam frames from 2021, one sky area. Every link found by the blind search was compared afterwards with MPC orbits.

| set | objects | positions | median RMS offset from MPC orbits | share of objects with RMS ≤ 0.25″ |
|---|---|---|---|---|
| all identified known objects | 635 | 25,578 | 0.097″ | 95.3 % |
| reference objects (numbered, orbit uncertainty U ≤ 1, ≥ 3 nights × ≥ 2 positions; rule fixed before counting) | 392 | 16,045 | 0.075″ | 98.2 % |

Direct comparison with the observatory pipeline's own MPC-reported positions for the same exposures: 184 positions of 22 numbered objects, median difference 0.096″, largest 0.19″. This includes a constant offset between the two reductions (theirs minus ours: about −0.05″ in RA, +0.07″ in Dec); with it removed the median is 0.056″. Details: [`docs/validation_known_objects_2026-12-18.md`](docs/validation_known_objects_2026-12-18.md).

## Candidates

| group | count | state |
|---|---|---|
| candidate new bodies | 36 bodies, 304 positions | all 36 independently checked: no catalogue match within 10″ |
| of these, assembled for submission | 12 bodies, 79 positions | not submitted; the distant objects in the table above are separate from this group |
| further linked detections in two other areas | under independent re-measurement | no numbers until finished |

Positions, epochs, fields and internal labels of candidates are not published before submission.

## Failures and open problems

- **Deep stacked search for distant objects (TNOs): failed its control on 18 December 2026, passed after a fix on 20 December.** The one known distant object eligible for the test was not recovered at first, because the search masked every pixel flagged in the archive's data-quality mask, including the "transient" flag that the processing pipeline also puts on moving objects. With that flag no longer masked, the object was recovered and 20 shuffled-night runs gave no false links. The control rests on a single known object. The main-belt search uses a different code path and was not affected.
- Many earlier "new" leads turned out to be known objects or other observers' unlinked tracklets; each is kept in the record with its cause (see `docs/snapshot_2026-12-02/failure_catalogue.md` for the early cases).

## Next

1. MPC verification of the submitter and decisions on the submitted observations, with the acceptance rate reported whatever it is.
2. Final status (submitted / known / rejected, with reason) for every remaining candidate.
3. Publication of the search and linking code after the MPC has processed the first submissions.
