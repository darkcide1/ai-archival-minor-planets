"""The one network layer of new engine code. (The byte-copied core keeps its own, already compared, download code;
the store fills the cache before the core runs, so the core only reads files.)

  request(url, ...)  -> (bytes | None, status)   status: "OK" or eng.status.NET
  tap_rows_status(n_rows, maxrec) -> "OK" | GAIATRUNC

Guarantees:
  * nothing is ever substituted: after the retries the caller gets (None, NET) and must write that status;
  * only hosts of ALLOW are contacted (anything else raises NetPolicyError: a programming error, not a status);
  * positions of unpublished candidates cannot leave the machine: every candidate position is registered with
    protect(ra, dec); a request whose URL, parameters or body contain a pair of numbers within GUARD_DEG of a
    protected position raises NetPolicyError before anything is sent. Catalogue cones are built with cone_params()
    from a CcdCentre (frame header), never from a candidate. The only way around is published=True, which requires
    the name of the published object (Neptune satellites, known TNOs) and is written to the request log.
"""
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from . import status as S

OK = "OK"
ALLOW = {
    "astroarchive.noirlab.edu": "DECam frames and headers",
    "datalab.noirlab.edu": "Legacy Survey DR10, Gaia DR3 (TAP), cut-outs",
    "gea.esac.esa.int": "Gaia DR3 (ESA TAP), fallback",
    "ssd.jpl.nasa.gov": "Horizons / SBDB: published objects only",
}
PUBLISHED_ONLY = {"ssd.jpl.nasa.gov"}
GUARD_DEG = 0.01            # 36": a request carrying a protected position this closely is refused
TRIES = 3
PAUSE = (5.0, 15.0)         # seconds before the 2nd and 3rd try
_NUM = re.compile(r"[-+]?\d+\.\d+(?:[eE][-+]?\d+)?")
_protected = []             # [(ra, dec)] of unpublished candidates, degrees
LOG = []                    # [(time, host, purpose, status, published_name)]; no URLs with parameters are kept


class NetPolicyError(RuntimeError):
    pass


@dataclass(frozen=True)
class CcdCentre:
    """Centre of a CCD taken from a frame header (CRVAL / archive metadata). The only accepted origin of a cone."""
    ra: float
    dec: float
    origin: str             # e.g. "header:<md5>_<hdu>"

    def __post_init__(self):
        if not str(self.origin).startswith(("header:", "meta:")):
            raise NetPolicyError(f"cone origin {self.origin!r}: must come from a frame header or the archive metadata")


def protect(ra, dec):
    """Register the position of an unpublished candidate (degrees)."""
    _protected.append((float(ra) % 360.0, float(dec)))


def clear_protected():
    _protected.clear()


def _near(a, b, tol):
    return abs((a - b + 180.0) % 360.0 - 180.0) <= tol


def leaks(text):
    """True if text contains a pair of decimal numbers within GUARD_DEG of a protected (ra, dec)."""
    if not _protected:
        return False
    nums = []
    for m in _NUM.finditer(text):
        try:
            nums.append(float(m.group()))
        except ValueError:
            pass
    if len(nums) < 2:
        return False
    import math
    for ra, dec in _protected:
        tol_ra = GUARD_DEG / max(math.cos(math.radians(dec)), 0.05)
        if any(abs(v - dec) <= GUARD_DEG for v in nums) and any(_near(v, ra, tol_ra) for v in nums):
            return True
    return False


def cone_params(centre, radius_deg):
    """Parameters of a catalogue cone: centre must be a CcdCentre, radius must cover a CCD-sized area."""
    if not isinstance(centre, CcdCentre):
        raise NetPolicyError("catalogue cones are built from a CcdCentre (frame header), not from bare coordinates")
    if not 0.05 <= radius_deg <= 1.5:
        raise NetPolicyError(f"cone radius {radius_deg} deg: a frame-sized area (0.05-1.5 deg) is required")
    return {"ra": round(centre.ra, 4), "dec": round(centre.dec, 4), "radius": round(radius_deg, 4)}


def _default_transport(method, url, params, data, timeout):
    import requests
    r = requests.request(method, url, params=params, data=data, timeout=timeout, headers={"User-Agent": "engine/0.1"})
    return r.status_code, r.content


def request(url, *, purpose, params=None, data=None, method="GET", published=None, timeout=180, tries=TRIES,
            pause=PAUSE, transport=None, sleep=time.sleep):
    """One HTTP request with retries. Returns (content, "OK") or (None, NET). Never raises on network trouble.
    published: name of a published object when the request is about that object (required for PUBLISHED_ONLY hosts)."""
    host = urlparse(url).hostname or ""
    if host not in ALLOW:
        raise NetPolicyError(f"host {host!r} is not in the allowed list")
    if host in PUBLISHED_ONLY and not published:
        raise NetPolicyError(f"{host}: only requests about a named published object are allowed (published=<name>)")
    if not published:
        text = " ".join([url, repr(sorted((params or {}).items())), data if isinstance(data, str) else repr(data)])
        if leaks(text):
            raise NetPolicyError(f"request to {host} ({purpose}) carries the position of an unpublished candidate")
    tr = transport or _default_transport
    for k in range(tries):
        try:
            code, content = tr(method, url, params, data, timeout)
            if code == 200 and content is not None:
                LOG.append((time.time(), host, purpose, OK, published))
                return content, OK
        except Exception:
            pass
        if k + 1 < tries:
            sleep(pause[min(k, len(pause) - 1)])
    LOG.append((time.time(), host, purpose, S.NET, published))
    return None, S.NET


def tap_rows_status(n_rows, maxrec):
    """A TAP answer with the number of rows at the limit is truncated: its content must not be used."""
    return S.GAIATRUNC if n_rows >= maxrec else OK


def _default_opener(url, timeout):
    import requests
    r = requests.get(url, stream=True, timeout=timeout, headers={"User-Agent": "engine/0.1"})
    return r.status_code, r.headers.get("Retry-After"), r.iter_content(1 << 20)


def download(url, path, *, purpose, expect_md5=None, tries=4, pause=(10.0, 20.0, 30.0), timeout=120, opener=None, sleep=time.sleep, on_bytes=None):
    """Stream a large file to path (written as <path>.part, renamed only when complete and, if given, when its md5
    matches). Returns (n_bytes, status): "OK", NET (no complete answer after the retries) or MD5BAD (bytes arrived
    but differ from expect_md5 on every try). The URL may carry no coordinates (same guard as request())."""
    import hashlib
    from pathlib import Path
    host = urlparse(url).hostname or ""
    if host not in ALLOW:
        raise NetPolicyError(f"host {host!r} is not in the allowed list")
    if host in PUBLISHED_ONLY or leaks(url):
        raise NetPolicyError(f"download from {host} ({purpose}) is not allowed here")
    op = opener or _default_opener
    path = Path(path)
    part = path.with_name(path.name + ".part")
    last = S.NET
    for k in range(tries):
        try:
            code, retry_after, chunks = op(url, timeout)
            if code == 200:
                h, n = hashlib.md5(), 0
                with open(part, "wb") as f:
                    for c in chunks:
                        f.write(c)
                        h.update(c)
                        n += len(c)
                        if on_bytes:
                            on_bytes(len(c))
                if expect_md5 is None or h.hexdigest() == expect_md5:
                    part.replace(path)
                    LOG.append((time.time(), host, purpose, OK, None))
                    return n, OK
                last = S.MD5BAD
            elif code in (429, 503) and retry_after and str(retry_after).isdigit():
                sleep(float(retry_after))
        except Exception:
            last = S.NET
        part.unlink(missing_ok=True)
        if k + 1 < tries:
            sleep(pause[min(k, len(pause) - 1)])
    LOG.append((time.time(), host, purpose, last, None))
    return 0, last
