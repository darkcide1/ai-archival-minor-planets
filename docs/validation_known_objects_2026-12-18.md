# Accuracy on known objects (18–19 December 2026)

The MPC asks new submitters to show "good astrometry of known objects before you begin to discover new objects". This is that test on our own data.

**What was measured.** DECam frames from 2021 (one sky area, two observing runs), linked over 3–4 nights. The search was blind: it was not told where known objects are. Afterwards every link was compared with the MPC orbit of the matching object (N-body propagation). "Offset" is the distance between our position and the position predicted from the MPC orbit. The rule defining "reference objects" was written down before counting; the first row includes every identified object without selection.

| | objects | positions | median RMS | 68 % of objects ≤ | 90 % of objects ≤ | share ≤ 0.25″ |
|---|---|---|---|---|---|---|
| all identified known objects | 635 | 25,578 | 0.097″ | 0.121″ | 0.188″ | 95.3 % |
| reference objects | 392 | 16,045 | 0.075″ | 0.097″ | 0.144″ | 98.2 % |

**By brightness (reference objects).**

| magnitude | objects | median RMS | 68 % ≤ | 90 % ≤ |
|---|---|---|---|---|
| < 21 | 126 | 0.066″ | 0.095″ | 0.153″ |
| 21–22 | 143 | 0.065″ | 0.084″ | 0.131″ |
| 22–22.5 | 73 | 0.083″ | 0.108″ | 0.145″ |
| 22.5–23 | 35 | 0.092″ | 0.105″ | 0.133″ |
| 23–23.5 | 13 | 0.114″ | 0.115″ | 0.120″ |
| > 23.5 | 2 | 0.157″ | 0.159″ | 0.161″ |

Accuracy holds to magnitude 23.5, the brightness of our candidates; fainter than that there are too few reference objects to say.

**Internal scatter** (around each object's own orbit fitted to 3–4 nights, i.e. without catalogue-orbit errors): median 0.053″ for all 635 objects, 0.040″ for the 392 reference objects. A short-arc fit can absorb a common offset, so this is a lower bound on our error; the 0.075″ figure is the one anyone can check against MPC orbits.

**Comparison with the observatory's own measurements of the same exposures.** The NOIRLab pipeline reports DECam positions to the MPC. For 22 of a random sample of 30 reference objects such positions exist for our exposures: 184 positions, median difference 0.096″, 90 % within 0.152″, largest 0.193″. Against NOIRLab tracklets in the MPC Isolated Tracklet File: 237 positions, median 0.10″. Times agree within 0.4 s. The two reductions differ by a constant offset (theirs minus ours: about −0.05″ in RA, +0.07″ in Dec, the same across the field and in both months); with it removed the median difference is 0.056″.

**Caveats.**
- 15 of the 635 objects have RMS above 0.5″. In 14 the offset is the same on every night with scatter of 0.01–0.10″, which is what an imprecise catalogue orbit looks like; in the 15th, our positions agree with the observatory's own positions within 0.2″ on all nights and the catalogue orbit has uncertainty U = 6.
- These are positions from the search catalogues. Positions prepared for submission are re-measured; their accuracy on known objects is not counted separately here.
- Only found objects are counted; completeness (the share of all known objects on the frames that were found) is a separate measure, not given here.
- One sky area and two observing runs.
