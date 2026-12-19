"""Calibrated image cut-outs for pipeline v2.

A Frame is a cut-out around the target of one CCD (DECam InstCal) or one archive cut-out (ZTF),
with everything the measurement needs and nothing else:
  * background-subtracted pixels, per-pixel background noise, bad-pixel mask (incl. the CP data
    quality mask for DECam when it is in the archive),
  * the archive WCS plus a LOCAL correction fitted to Gaia DR3 stars (proper motions applied to
    the exposure epoch). The correction is fitted in pixel space, measured star centre minus
    WCS-predicted Gaia position, as an offset or an affine term (chosen by the residuals). Star
    centres come from the same PSF fit that measures the target, so astCat = Gaia3 holds by
    construction,
  * an empirical PSF (elliptical Moffat, median of free fits to bright unsaturated Gaia stars),
  * photometric zero points: the archive one (MAGZERO / MAGZP, applied to PSF-fit fluxes) and a
    Gaia-based V zero point from the same stars (Riello et al. 2021).
The downloaded file is deleted right after it is read (try/finally); the Frame itself is cached
as a small .npz in data/v2/frames/ so that re-measurement needs no network.
"""
import io
import os
import json
import threading
import time
import warnings

import numpy as np
import requests
import sep
from astropy.io import fits
from astropy.wcs import WCS, FITSFixedWarning

import common as C
from psf import PSF, fit_free_moffat, fit_star

warnings.simplefilter("ignore", FITSFixedWarning)
FRAMES = C.DATA / "frames"
RETRIEVE = "https://astroarchive.noirlab.edu/api/retrieve/{}/?hdus=0,{}"
_dq_lock = threading.Lock()


class Frame:
    FIELDS = ["key", "station", "band", "mjd_mid", "exptime", "xa", "ya", "nx_full", "ny_full",
              "hdr", "aff", "psf_par", "pixscale", "gain", "saturate", "zp_arch", "zp_v", "zp_v_rms",
              "n_ast", "ast_rms", "ast_model", "ast_err", "n_psf", "fwhm_hdr", "info"]

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._wcs = None

    # -- persistence
    def save(self):
        meta = {k: getattr(self, k) for k in self.FIELDS}
        extra = {"dq": self.dq} if getattr(self, "dq", None) is not None else {}
        # written under a private name and renamed: two processes may load the same frame
        tmp = FRAMES / f"{self.key}.{os.getpid()}.tmp.npz"
        np.savez_compressed(tmp, data=self.data.astype(np.float32),
                            rms=self.rms.astype(np.float32), bad=self.bad, **extra,
                            meta=np.frombuffer(json.dumps(meta, default=C._js).encode(), dtype=np.uint8))
        os.replace(tmp, FRAMES / f"{self.key}.npz")

    @classmethod
    def load(cls, key):
        f = FRAMES / f"{key}.npz"
        if not f.exists():
            return None
        try:
            z = np.load(f)
            meta = json.loads(bytes(z["meta"]).decode())
            return cls(data=z["data"].astype(float), rms=z["rms"].astype(float), bad=z["bad"],
                       dq=z["dq"] if "dq" in z.files else None, **meta)
        except Exception:
            return None

    # -- geometry
    @property
    def wcs(self):
        if self._wcs is None:
            self._wcs = WCS(fits.Header.fromstring(self.hdr))
        return self._wcs

    @property
    def psf(self):
        if getattr(self, "_psf", None) is None:
            self._psf = PSF(**self.psf_par)          # keeps its trail templates between fits
        return self._psf

    def _corr(self, xw, yw):
        a = self.aff
        u, v = (np.asarray(xw) - a["x0"]) / 1000.0, (np.asarray(yw) - a["y0"]) / 1000.0
        return (a["cx"][0] + a["cx"][1] * u + a["cx"][2] * v,
                a["cy"][0] + a["cy"][1] * u + a["cy"][2] * v)

    def sky2pix(self, ra, dec):
        """Gaia-DR3-referenced sky position -> pixel in the cut-out (0-based)."""
        xw, yw = self.wcs.all_world2pix(np.atleast_1d(ra), np.atleast_1d(dec), 0)
        dx, dy = self._corr(xw, yw)
        return xw + dx - self.xa, yw + dy - self.ya

    def pix2sky(self, x, y):
        xf, yf = np.atleast_1d(x) + self.xa, np.atleast_1d(y) + self.ya
        xw, yw = xf.copy(), yf.copy()
        for _ in range(3):
            dx, dy = self._corr(xw, yw)
            xw, yw = xf - dx, yf - dy
        return self.wcs.all_pix2world(xw, yw, 0)

    def edge_distance(self, x, y):
        """Distance (px) of a cut-out pixel position from the nearest CCD / image edge."""
        xf, yf = x + self.xa, y + self.ya
        return float(min(xf, yf, self.nx_full - 1 - xf, self.ny_full - 1 - yf))


# ----------------------------------------------------------------------------- calibration
def _calibrate(img, hdr_str, wcs, bad, mjd_mid, x_t, y_t, fwhm0, gain, saturate, gaia_tag,
               r_local, zp_arch, min_stars=8):
    """Background, stars, PSF, local Gaia DR3 solution, zero points on a full image."""
    img = np.ascontiguousarray(img, dtype=np.float32)
    bkg = sep.Background(img, mask=bad, bw=64, bh=64)
    data = (img - bkg.back()).astype(np.float32)
    rms = bkg.rms().astype(np.float32)
    data[bad] = 0.0
    ny, nx = data.shape
    cra, cdec = wcs.all_pix2world([[nx / 2, ny / 2]], 0)[0]
    pix = float(np.sqrt(abs(np.linalg.det(wcs.pixel_scale_matrix)))) * 3600
    rad = np.hypot(nx, ny) / 2 * pix / 3600 * 1.03
    g = C.gaia(float(cra), float(cdec), float(rad), mjd_mid, gaia_tag)
    g = g[np.isfinite(g.g)]
    gx, gy = wcs.all_world2pix(g.ra.values, g.dec.values, 0)
    ins = (gx > 15) & (gx < nx - 15) & (gy > 15) & (gy < ny - 15)
    g, gx, gy = g[ins].reset_index(drop=True), gx[ins], gy[ins]
    sep.set_extract_pixstack(2000000)
    src = sep.extract(data, 5.0, err=rms, mask=bad, minarea=6, deblend_cont=0.005)
    if len(src) < min_stars or len(g) < min_stars:
        raise RuntimeError(f"too few stars (extracted {len(src)}, Gaia {len(g)})")
    # coarse common shift (archive WCS can be off by a few arcsec): histogram of pair offsets
    bright = np.argsort(-src["flux"])[:300]
    dxp = (src["x"][bright][:, None] - gx[None, :]).ravel()
    dyp = (src["y"][bright][:, None] - gy[None, :]).ravel()
    lim = 12.0 / pix
    w = (np.abs(dxp) < lim) & (np.abs(dyp) < lim)
    H, ex, ey = np.histogram2d(dxp[w], dyp[w], bins=48, range=[[-lim, lim], [-lim, lim]])
    ix, iy = np.unravel_index(H.argmax(), H.shape)
    sx, sy = (ex[ix] + ex[ix + 1]) / 2, (ey[iy] + ey[iy + 1]) / 2
    from scipy.spatial import cKDTree
    for tol in (1.5 / pix, 0.8 / pix):
        dd, j = cKDTree(np.column_stack([gx + sx, gy + sy])).query(np.column_stack([src["x"], src["y"]]))
        ok = dd < tol
        if ok.sum() < min_stars:
            raise RuntimeError(f"too few Gaia matches ({int(ok.sum())})")
        sx = float(np.median(src["x"][ok] - gx[j[ok]]))
        sy = float(np.median(src["y"][ok] - gy[j[ok]]))
    # isolated, unsaturated, unflagged matched stars
    dn, _ = cKDTree(np.column_stack([src["x"], src["y"]])).query(np.column_stack([src["x"], src["y"]]), k=2)
    iso = dn[:, 1] > 3.0 * fwhm0
    good = ok & iso & (src["peak"] < 0.6 * saturate) & (src["flag"] == 0)
    idx = np.where(good)[0]
    if len(idx) < min_stars:
        raise RuntimeError(f"too few clean stars ({len(idx)})")
    # PSF: free Moffat on the brightest clean stars near the target
    dist = np.hypot(src["x"][idx] - x_t, src["y"][idx] - y_t)
    near = idx[dist < r_local] if (dist < r_local).sum() >= 15 else idx
    order = near[np.argsort(-src["flux"][near])]
    fits_ = []
    for k in order[:40]:
        f = fit_free_moffat(data, rms, bad, src["x"][k], src["y"][k], fwhm0, gain)
        if f and f["chi2r"] < 20 and 0.4 < f["ay"] / f["ax"] <= 1.0:
            fits_.append(f)
        if len(fits_) >= 25:
            break
    if len(fits_) < 4:
        raise RuntimeError(f"PSF: only {len(fits_)} usable stars")
    # median shape through the second moments (handles the angle wrap of round PSFs)
    q = np.array([[f["ax"] ** 2 * np.cos(f["th"]) ** 2 + f["ay"] ** 2 * np.sin(f["th"]) ** 2,
                   f["ax"] ** 2 * np.sin(f["th"]) ** 2 + f["ay"] ** 2 * np.cos(f["th"]) ** 2,
                   (f["ax"] ** 2 - f["ay"] ** 2) * np.sin(f["th"]) * np.cos(f["th"])] for f in fits_])
    qxx, qyy, qxy = np.median(q, axis=0)
    tr, det = qxx + qyy, qxx * qyy - qxy ** 2
    l1 = tr / 2 + np.sqrt(max(tr ** 2 / 4 - det, 0))
    l2 = tr / 2 - np.sqrt(max(tr ** 2 / 4 - det, 0))
    th = 0.5 * np.arctan2(2 * qxy, qxx - qyy)
    psf = PSF(np.sqrt(l1), np.sqrt(max(l2, 1e-6)), th, float(np.median([f["beta"] for f in fits_])))
    # PSF-fit centres of the matched stars (up to 250, nearest first)
    order = idx[np.argsort(np.hypot(src["x"][idx] - x_t, src["y"][idx] - y_t))][:250]
    rows = []
    for k in order:
        f = fit_star(data, rms, bad, src["x"][k], src["y"][k], psf, gain)
        if f is None or f["flux"] <= 0 or f["flux"] / f["eflux"] < 15:
            continue
        rows.append((f["x"], f["y"], gx[j[k]], gy[j[k]], f["flux"], f["flux"] / f["eflux"],
                     g.g.values[j[k]], g.bp_rp.values[j[k]], g.e_pos.values[j[k]], f["chi2r"],
                     np.hypot(f["ex"], f["ey"])))
    s = np.array(rows)
    if len(s) < min_stars:
        raise RuntimeError(f"too few fitted stars ({len(s)})")
    xm, ym, xg, yg = s[:, 0], s[:, 1], s[:, 2], s[:, 3]
    use0 = (s[:, 8] < 5.0)                    # Gaia position error at epoch < 5 mas
    if use0.sum() < min_stars:
        use0 = np.ones(len(s), bool)
    rr = np.hypot(xm - x_t, ym - y_t)
    local = use0 & (rr < r_local)
    if local.sum() < 15:
        local = use0
    dx, dy = xm - xg, ym - yg
    A = np.column_stack([np.ones(len(s)), (xg - x_t) / 1000.0, (yg - y_t) / 1000.0])
    sol = {}
    for name, ncol in (("offset", 1), ("affine", 3)):
        use = local.copy()
        if ncol == 3 and use.sum() < 12:
            continue
        for _ in range(4):
            cx = np.linalg.lstsq(A[use, :ncol], dx[use], rcond=None)[0]
            cy = np.linalg.lstsq(A[use, :ncol], dy[use], rcond=None)[0]
            res = np.hypot(dx - A[:, :ncol] @ cx, dy - A[:, :ncol] @ cy)
            sg = np.median(res[use]) / 1.1774          # 1-d sigma from the radial median
            new = local & (res < max(3.44 * sg, 0.03 / pix))
            if new.sum() < max(min_stars, ncol * 3) or (new == use).all():
                use = new if new.sum() >= max(min_stars, ncol * 3) else use
                break
            use = new
        cx = np.linalg.lstsq(A[use, :ncol], dx[use], rcond=None)[0]
        cy = np.linalg.lstsq(A[use, :ncol], dy[use], rcond=None)[0]
        rx, ry = dx[use] - A[use, :ncol] @ cx, dy[use] - A[use, :ncol] @ cy
        n = int(use.sum())
        rms1 = float(np.sqrt((np.sum(rx ** 2) + np.sum(ry ** 2)) / (2 * max(n - ncol, 1))))
        # 1-sigma error of the solution at the target (per axis): B (A^T A)^-1 B^T with B = [1,0,0]
        cov00 = float(np.linalg.inv(A[use, :ncol].T @ A[use, :ncol])[0, 0])
        sol[name] = dict(cx=list(cx) + [0.0] * (3 - ncol), cy=list(cy) + [0.0] * (3 - ncol), n=n,
                         rms=rms1 * pix, err=rms1 * np.sqrt(cov00) * pix, use=use)
    pick = "offset"
    if "affine" in sol and sol["affine"]["rms"] < 0.85 * sol["offset"]["rms"]:
        pick = "affine"
    S = sol[pick]
    aff = dict(x0=float(x_t), y0=float(y_t), cx=[float(v) for v in S["cx"]], cy=[float(v) for v in S["cy"]])
    # Gaia-based V zero point of PSF-fit fluxes
    col = s[:, 7]
    okp = S["use"] & np.isfinite(col) & (col > 0.3) & (col < 1.8) & (s[:, 6] < 20.0)
    zp_v, zp_rms = np.nan, np.nan
    if okp.sum() >= 5:
        z = C.gaia_v(s[okp, 6], col[okp]) + 2.5 * np.log10(s[okp, 4])
        zp_v, zp_rms = float(np.median(z)), C.mad(z)
    info = dict(n_extracted=int(len(src)), n_gaia=int(len(g)), shift_pix=[sx, sy],
                sol={k: {kk: vv for kk, vv in v.items() if kk != "use"} for k, v in sol.items()},
                psf_fwhm_pix=psf.fwhm, psf_ell=1 - psf.fwhm_minor / psf.fwhm_major, psf_beta=psf.beta,
                star_cent_err_med_pix=float(np.median(s[S["use"], 10])),
                zp_arch_minus_gaia=None, pix=pix)
    return dict(data=data, rms=rms, aff=aff, psf_par=psf.params(), zp_v=zp_v, zp_v_rms=zp_rms,
                n_ast=S["n"], ast_rms=S["rms"], ast_model=pick, ast_err=S["err"], n_psf=len(fits_),
                pixscale=pix, info=info)


def _crop(cal, bad, x_t, y_t, half):
    ny, nx = cal["data"].shape
    xi, yi = int(round(x_t)), int(round(y_t))
    xa, xb, ya, yb = max(xi - half, 0), min(xi + half + 1, nx), max(yi - half, 0), min(yi + half + 1, ny)
    return (np.ascontiguousarray(cal["data"][ya:yb, xa:xb]), np.ascontiguousarray(cal["rms"][ya:yb, xa:xb]),
            np.ascontiguousarray(bad[ya:yb, xa:xb]), xa, ya, nx, ny)


# ----------------------------------------------------------------------------- DECam
def _get(url, sem, timeout=300, tries=4):
    last = None
    for k in range(tries):
        try:
            with C.SEM[sem]:
                r = requests.get(url, timeout=timeout)
            r.raise_for_status()
            return r.content
        except requests.RequestException as e:
            last = e
            time.sleep(5 * (k + 1))
    raise RuntimeError(f"download failed: {last}")


def _plain(content):
    """Undo transport compression (IRSA returns gzip, some services bzip2)."""
    import bz2
    import gzip
    if content[:2] == b"\x1f\x8b":
        return gzip.decompress(content)
    if content[:3] == b"BZh":
        return bz2.decompress(content)
    return content


def _plver(v):
    """'V3.1.1' -> (3, 1, 1); unknown -> (99,)."""
    import re
    m = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in m[:3]) if m else (99,)


def dq_bad(dq, plver):
    """Bad-pixel mask from a CP data-quality image. Two conventions exist (audit 2026-11-22):
    integer codes (PLVER >= V3.5: 1 bad, 2 no value, 3 saturated, 4 bleed, 5 cosmic ray, 6 low
    weight, 7 transient, 8 streak) and bit flags (older: 1 bad, 2 saturated, 4 interpolated,
    16 cosmic ray, 64 bleed, 128 transient, 256/512 edge). Cosmic-ray / transient / streak
    flags are NOT masked in either: the CP assigns them to moving objects themselves."""
    d = np.asarray(dq).astype(np.int64)
    bits = bool(d.max() > 8) or _plver(plver) < (3, 5)
    if bits:
        return (d & (1 | 2 | 4 | 64 | 256 | 512)) > 0, "bits"
    return np.isin(d, (1, 2, 3, 4, 6)), "codes"


def dq_cr(dq, plver, convention=None):
    """Pixels the CP flagged as cosmic ray: code 5 (integer codes) or bit 16 (bit flags).
    `convention` ("bits" / "codes", stored with the frame) wins over the guess from the values."""
    d = np.asarray(dq).astype(np.int64)
    if convention not in ("bits", "codes"):
        convention = "bits" if (d.size and d.max() > 8) or _plver(plver) < (3, 5) else "codes"
    return (d & 16) > 0 if convention == "bits" else d == 5


def dq_md5(archive_filename, mjd_mid=None):
    """md5 of the CP data-quality mask (ood) that belongs to an InstCal image (ooi), or None.
    First by file name (_ooi_ -> _ood_); if that finds nothing and the exposure time is given,
    by the mask of the same exposure mid-time (old file names, masks filed elsewhere).
    A lookup that failed on the network is not cached."""
    cache_f = C.DATA / "dq_md5.json"
    with _dq_lock:
        cache = C.jload(cache_f)
    if cache.get(archive_filename):
        return cache[archive_filename]
    if archive_filename in cache and (mjd_mid is None or cache.get(archive_filename + "|bytime") is False):
        return None
    body = {"outfields": ["md5sum", "archive_filename"],
            "search": [["instrument", "decam"], ["proc_type", "instcal"], ["prod_type", "dqmask"],
                       ["archive_filename", archive_filename.replace("_ooi_", "_ood_"), "exact"]]}
    md5, answered, bytime = None, False, None
    for k in range(3):
        try:
            with C.SEM["noirlab"]:
                r = requests.post(C.NOIRLAB_FIND.format(5), json=body, timeout=120)
            r.raise_for_status()
            rows = r.json()[1:]
            md5 = rows[0]["md5sum"] if rows else None
            answered = True
            break
        except (requests.RequestException, ValueError, KeyError):
            time.sleep(5 * (k + 1))
    if answered and md5 is None and mjd_mid is not None:
        from astropy.time import Time
        d0 = Time(mjd_mid - 1.0, format="mjd").isot[:10]
        d1 = Time(mjd_mid + 0.5, format="mjd").isot[:10]
        body2 = {"outfields": ["md5sum", "archive_filename", "dateobs_center"],
                 "search": [["instrument", "decam"], ["proc_type", "instcal"], ["prod_type", "dqmask"],
                            ["caldat", d0, d1]]}
        try:
            with C.SEM["noirlab"]:
                r = requests.post(C.NOIRLAB_FIND.format(50000), json=body2, timeout=300)
            r.raise_for_status()
            best = None
            for row in r.json()[1:]:
                try:
                    dt = abs(Time(row["dateobs_center"].replace("Z", "").replace("+00:00", ""), scale="utc").mjd - mjd_mid) * 86400
                except Exception:
                    continue
                if dt < 1.0 and (best is None or dt < best[0]):
                    best = (dt, row["md5sum"])
            md5, bytime = (best[1], True) if best else (None, False)
        except (requests.RequestException, ValueError, KeyError):
            bytime = None                                # network failure: ask again next time
    if answered:
        with _dq_lock:
            cache = C.jload(cache_f)
            cache[archive_filename] = md5
            if bytime is not None:
                cache[archive_filename + "|bytime"] = bytime
            C.jdump(cache, cache_f)
    return md5


def dq_candidates(mjd_mid):
    """Every CP data-quality mask of the exposure with this mid-time: [(md5, PLVER)].
    One exposure can have masks of several processing versions (2013 data: three), with
    different image sizes; only the mask of the image's own version fits (audit 2026-11-23)."""
    from astropy.time import Time
    d0 = Time(mjd_mid - 1.0, format="mjd").isot[:10]
    d1 = Time(mjd_mid + 0.5, format="mjd").isot[:10]
    body = {"outfields": ["md5sum", "archive_filename", "dateobs_center", "PLVER"],
            "search": [["instrument", "decam"], ["proc_type", "instcal"], ["prod_type", "dqmask"],
                       ["caldat", d0, d1]]}
    with C.SEM["noirlab"]:
        r = requests.post(C.NOIRLAB_FIND.format(50000), json=body, timeout=300)
    r.raise_for_status()
    out = []
    for row in r.json()[1:]:
        try:
            dt = abs(Time(row["dateobs_center"].replace("Z", "").replace("+00:00", ""), scale="utc").mjd - mjd_mid) * 86400
        except Exception:
            continue
        if dt < 1.0:
            out.append((row["md5sum"], row.get("PLVER")))
    return out


def decam(md5, hdu, band, mjd_mid, ra, dec, archive_filename=None, half=200, r_local=1500, refresh=False):
    """Frame around (ra, dec) on CCD `hdu` of DECam InstCal image `md5`."""
    key = f"decam_{md5}_{int(hdu)}_{ra:.4f}_{dec:+.4f}" + (f"_h{int(half)}" if int(half) != 200 else "")
    if not refresh:
        fr = Frame.load(key)
        if fr is not None:
            return fr
    from concurrent.futures import ThreadPoolExecutor

    def _dq():
        if not archive_filename:
            return None
        try:
            m = dq_md5(archive_filename, mjd_mid)
            if not m:
                return None
            with fits.open(io.BytesIO(_get(RETRIEVE.format(m, int(hdu)), "noirlab")), memmap=False) as hl:
                return np.array(hl[1].data)
        except Exception:
            return None

    with ThreadPoolExecutor(2) as ex:          # image and data-quality mask in parallel
        fdq = ex.submit(_dq)
        content = _get(RETRIEVE.format(md5, int(hdu)), "noirlab")
        with fits.open(io.BytesIO(content), memmap=False) as hl:
            h0, h1 = hl[0].header, hl[1].header
            img = np.array(hl[1].data, dtype=np.float32)
        del content
        dq = fdq.result()
    if archive_filename and (dq is None or dq.shape != img.shape):
        # no mask by name, or the mask found by time belongs to another processing version:
        # try the other masks of the same exposure, the image's own version first
        try:
            cands = sorted(dq_candidates(mjd_mid), key=lambda c: c[1] != h0.get("PLVER"))
            for m, _pl in cands:
                with fits.open(io.BytesIO(_get(RETRIEVE.format(m, int(hdu)), "noirlab")), memmap=False) as hl:
                    d_ = np.array(hl[1].data)
                if d_.shape == img.shape:
                    dq = d_
                    with _dq_lock:
                        cache = C.jload(C.DATA / "dq_md5.json")
                        cache[archive_filename] = m
                        cache[archive_filename + "|bytime"] = True
                        C.jdump(cache, C.DATA / "dq_md5.json")
                    break
        except Exception:
            pass
    saturate = float(h1.get("SATURATE", 40000) or 40000)
    bad = ~np.isfinite(img) | (img >= 0.9 * saturate)
    if dq is not None and dq.shape == img.shape:
        # CP data-quality codes: 1 bad pixel, 2 no value, 3 saturated, 4 bleed trail, 6 low weight
        # are masked. 5 (cosmic ray), 7 (transient / difference detection) and 8 (streak) are NOT:
        # the CP assigns them to moving objects themselves (seen on 2016 GF1: 94% of the trail).
        dqb, dq_conv = dq_bad(dq, h0.get("PLVER"))
        bad |= dqb
    img[~np.isfinite(img)] = 0.0
    wcs = WCS(h1)
    x_t, y_t = wcs.all_world2pix([[ra, dec]], 0)[0]
    gain = float(np.mean([h1.get("GAINA", 4.0) or 4.0, h1.get("GAINB", 4.0) or 4.0]))
    fwhm0 = float(h1.get("FWHM", 4.5) or 4.5)
    zp = h0.get("MAGZERO", h1.get("MAGZERO"))
    cal = _calibrate(img, None, wcs, bad, mjd_mid, x_t, y_t, fwhm0, gain, saturate,
                     f"decam_{md5}_{int(hdu)}", r_local, zp)
    d, r, b, xa, ya, nx, ny = _crop(cal, bad, x_t, y_t, half)
    dqc = (np.ascontiguousarray(dq[ya:ya + d.shape[0], xa:xa + d.shape[1]]).astype(np.uint16)
           if dq is not None and dq.shape == img.shape else None)
    cal["info"].update(plver=h0.get("PLVER"), astrmref=h0.get("ASTRMREF"), photref=h0.get("PHOTREF"),
                       expnum=h0.get("EXPNUM"), dq_mask=dq is not None and dq.shape == img.shape,
                       dq_convention=(dq_conv if dq is not None and dq.shape == img.shape else None),
                       date_obs=h0.get("DATE-OBS"),
                       exptime_hdr=h0.get("EXPTIME"), ccd=h1.get("EXTNAME"),
                       photdpth=h0.get("PHOTDPTH", h1.get("PHOTDPTH")))
    fr = Frame(key=key, station="W84", band=band, mjd_mid=float(mjd_mid),
               exptime=float(h0.get("EXPTIME", 0) or 0), data=d, rms=r, bad=b, xa=xa, ya=ya,
               nx_full=nx, ny_full=ny, hdr=h1.tostring(), aff=cal["aff"], psf_par=cal["psf_par"],
               pixscale=cal["pixscale"], gain=gain, saturate=saturate,
               zp_arch=float(zp) if zp else np.nan, zp_v=cal["zp_v"], zp_v_rms=cal["zp_v_rms"],
               n_ast=cal["n_ast"], ast_rms=cal["ast_rms"], ast_model=cal["ast_model"],
               ast_err=cal["ast_err"], n_psf=cal["n_psf"], fwhm_hdr=fwhm0, info=cal["info"], dq=dqc)
    fr.save()
    return fr


# ----------------------------------------------------------------------------- ZTF
def ztf_mid(h):
    """Mid-exposure UTC MJD of a ZTF image and how it was obtained.

    OBSMJD is the commanded start; the shutter really opens 0.6-1.5 s later (header SHUTOPEN /
    SHUTCLSD). Validation on 147 frames of 34 numbered NEAs at 300-1800 "/h (validate_ztf.py):
    with OBSMJD + EXPTIME/2 the trail midpoints lead the ephemeris by +0.92 s (median); with the
    shutter midpoint the residual is -0.2 s (scatter of per-object medians 0.4 s)."""
    from astropy.time import Time
    exptime = float(h.get("EXPTIME", 30))
    try:
        to, tc = Time(h["SHUTOPEN"], scale="utc").mjd, Time(h["SHUTCLSD"], scale="utc").mjd
        if 0.5 * exptime < (tc - to) * 86400 < 1.5 * exptime and abs((to - float(h["OBSMJD"])) * 86400) < 10:
            return float((to + tc) / 2), "shutter"
    except Exception:
        pass
    return float(h["OBSMJD"]) + exptime / 2 / 86400.0, "obsmjd"


def ztf(image, ra, dec, size_arcsec=1000, refresh=False):
    """Frame from a ZTF science-image cut-out (IRSA IBE). Time = shutter midpoint (ztf_mid)."""
    import re
    key = f"ztf_{image}_{ra:.4f}_{dec:+.4f}"
    if not refresh:
        fr = Frame.load(key)
        if fr is not None:
            fr.mjd_mid, fr.info["time_src"] = ztf_mid(fits.Header.fromstring(fr.hdr))
            return fr
    m = re.match(r"ztf_(\d{4})(\d{4})(\d{6})_", image)
    url = (f"https://irsa.ipac.caltech.edu/ibe/data/ztf/products/sci/{m.group(1)}/{m.group(2)}/"
           f"{m.group(3)}/{image}.fits?center={ra:.6f},{dec:.6f}&size={int(size_arcsec)}arcsec")
    content = _plain(_get(url, "irsa"))
    with fits.open(io.BytesIO(content), memmap=False) as hl:
        h = hl[0].header
        img = np.array(hl[0].data, dtype=np.float32)
    del content
    # mask image (bit mask) for the same cut-out
    bad = ~np.isfinite(img)
    try:
        c2 = _plain(_get(url.replace("_sciimg.fits", "_mskimg.fits"), "irsa", tries=2))
        with fits.open(io.BytesIO(c2), memmap=False) as hl:
            msk = np.array(hl[0].data)
        if msk.shape == img.shape:
            # ZTF recommended bad-pixel bits (6141) without bit 0 (aircraft/satellite track): a
            # trailed NEO can be flagged as a track and must not be masked
            bad |= (msk.astype(np.int64) & 6140) > 0
            have_mask = True
        else:
            have_mask = False
    except Exception:
        have_mask = False
    img[~np.isfinite(img)] = 0.0
    saturate = float(h.get("SATURATE", 50000) or 50000)
    bad |= img >= 0.9 * saturate
    wcs = WCS(h)
    exptime = float(h.get("EXPTIME", 30))
    mjd_mid, time_src = ztf_mid(h)
    x_t, y_t = wcs.all_world2pix([[ra, dec]], 0)[0]
    gain = float(h.get("GAIN", 6.2) or 6.2)
    fwhm0 = float(h.get("SEEING", 2.0) or 2.0)          # SEEING is in pixels in ZTF headers
    if not (1.0 < fwhm0 < 6.0):
        fwhm0 = 2.0
    zp = h.get("MAGZP")
    cal = _calibrate(img, None, wcs, bad, mjd_mid, x_t, y_t, fwhm0, gain, saturate, f"{image}",
                     r_local=1e9, zp_arch=zp)
    cal["info"].update(image=image, cut=[float(ra), float(dec), int(size_arcsec)], have_mask=have_mask,
                       time_src=time_src, obsmjd=float(h["OBSMJD"]), filter=h.get("FILTER"),
                       magzp=zp, magzp_rms=h.get("MAGZPRMS"), clrcoeff=h.get("CLRCOEFF"),
                       maglim=h.get("MAGLIM"), seeing_hdr=h.get("SEEING"))
    ny, nx = img.shape
    band = {"ZTF_g": "g", "ZTF_r": "r", "ZTF_i": "i"}.get(str(h.get("FILTER", "")).strip(), image.split("_")[3][-1])
    fr = Frame(key=key, station="I41", band=band, mjd_mid=mjd_mid, exptime=exptime, data=cal["data"],
               rms=cal["rms"], bad=bad, xa=0, ya=0, nx_full=nx, ny_full=ny, hdr=h.tostring(),
               aff=cal["aff"], psf_par=cal["psf_par"], pixscale=cal["pixscale"], gain=gain,
               saturate=saturate, zp_arch=float(zp) if zp else np.nan, zp_v=cal["zp_v"],
               zp_v_rms=cal["zp_v_rms"], n_ast=cal["n_ast"], ast_rms=cal["ast_rms"],
               ast_model=cal["ast_model"], ast_err=cal["ast_err"], n_psf=cal["n_psf"], fwhm_hdr=fwhm0,
               info=cal["info"])
    fr.save()
    return fr
