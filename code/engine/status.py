"""Closed list of row statuses (DESIGN.md, section 4). A result row without a status from this list is never written.

Three kinds:
  decision   - the rule was evaluated on complete inputs,
  not checked- the rule could not be evaluated for a reason that is NOT evidence against the object,
  failure    - something broke (network, catalogue, file); never to be read as "object absent".
"""

CONFIRMED = "CONFIRMED"
NOT_CONFIRMED = "NOT_CONFIRMED"
FLAG_MAG = "FLAG_MAG"                    # all conditions but the brightness one; not a confirmation
REVIEW_CUT = "REVIEW_CUT"                # (1), (3), (5) hold, the consistency cuts do not; the user decides
PENDING_FIT = "PENDING_FIT"              # every measured condition holds; the orbit fit through three nights is not done yet (not a confirmation)

NOT_CHECKED_COVERAGE = "NOT_CHECKED_COVERAGE"   # prediction at coverage below the limit / no usable pixel in the window
NOT_CHECKED_MASK = "NOT_CHECKED_MASK"           # prediction on the star mask
NOT_CHECKED_NO_CCD = "NOT_CHECKED_NO_CCD"       # prediction on no CCD of the night
NOT_CHECKED_NO_ORBIT = "NOT_CHECKED_NO_ORBIT"   # fewer bound orbits than the rule asks for
NOT_CHECKED_WINDOW = "NOT_CHECKED_WINDOW"       # search window wider than the rule allows
NOT_CHECKED_HALVES = "NOT_CHECKED_HALVES"       # a half of the night cannot be evaluated (too few usable bands / groups)
NOT_CHECKED_TRIALS = "NOT_CHECKED_TRIALS"       # fewer null trials than the rule needs for its chance probability
NOT_CHECKED_CONTROL = "NOT_CHECKED_CONTROL"     # the known-object control of the night is not satisfied or not defined: the night gives no decisions

NET = "NET"                # a service did not answer after the retries
NOZP = "NOZP"              # zero point missing or substituted: brightness condition cannot be evaluated
NOGAIA = "NOGAIA"          # astrometric catalogue missing
GAIATRUNC = "GAIATRUNC"    # catalogue answer at the row limit (truncated)
NODIFF = "NODIFF"          # difference image missing
SHORT = "SHORT"            # frames lost: fewer than the rule needs
MD5BAD = "MD5BAD"          # file bytes differ from the index
FAILED = "FAILED"          # exception; the message is kept in the row
UNSTABLE = "UNSTABLE"      # repeated runs / two builds disagree
NULLALARM = "NULLALARM"    # the reversed-velocity (null) search of the tile gives too many peaks: no confirmation on this tile

DECISION = (CONFIRMED, NOT_CONFIRMED, FLAG_MAG, REVIEW_CUT, PENDING_FIT)
NOT_CHECKED = (NOT_CHECKED_COVERAGE, NOT_CHECKED_MASK, NOT_CHECKED_NO_CCD, NOT_CHECKED_NO_ORBIT, NOT_CHECKED_WINDOW, NOT_CHECKED_HALVES, NOT_CHECKED_TRIALS, NOT_CHECKED_CONTROL)
FAILURE = (NET, NOZP, NOGAIA, GAIATRUNC, NODIFF, SHORT, MD5BAD, FAILED, UNSTABLE, NULLALARM)
ALL = DECISION + NOT_CHECKED + FAILURE

# old vocabulary of precovery/out/tno/pandey_follow_<night>.parquet, used only to compare with those files
_LEGACY = {CONFIRMED: "CONFIRMED", FLAG_MAG: "FLAG_MAG", REVIEW_CUT: "not confirmed", NOT_CONFIRMED: "not confirmed", PENDING_FIT: "not confirmed"}


class StatusError(ValueError):
    pass


def check(status):
    """Return status if it is in the closed list, raise otherwise."""
    if status not in ALL:
        raise StatusError(f"status {status!r} is not in the closed list")
    return status


def kind(status):
    check(status)
    return "decision" if status in DECISION else "not_checked" if status in NOT_CHECKED else "failure"


def legacy(status):
    """Map to the old words: CONFIRMED / FLAG_MAG / 'not confirmed' / 'not checked'. Failures have no old word."""
    check(status)
    if status in NOT_CHECKED:
        return "not checked"
    return _LEGACY.get(status)


def legacy_class(old):
    """Class of an old status string ('not checked: coverage/mask (relabelled)' -> 'not checked')."""
    s = str(old)
    if s.startswith("not checked"):
        return "not checked"
    if s in ("CONFIRMED", "FLAG_MAG", "not confirmed"):
        return s
    raise StatusError(f"unknown old status {old!r}")
