"""Part A: synthetic tracking (shift-and-stack) of same-night DECam sequences.

For one object-night: every frame is resampled onto a grid that moves with the Horizons
prediction (tangent plane centred on the predicted position at that frame's epoch, 0.263"
pixels, xi east / eta north). A rate offset dv (arcsec/h) shifts frame i by dv*(t_i-t_ref).
For each dv on a small grid covering the rate uncertainty the frames are combined into a
normalised, inverse-variance weighted, outlier-clipped mean (flux units: V = 30-2.5log10 F
assuming NEA colours), filtered with the (trailed) PSF and turned into an SNR map whose
scale is renormalised empirically (robust std = 1), so resampling-correlated noise does not
inflate significance. Peaks inside the search radius are measured in the stack (position at
t_ref, magnitude, best rate) and in every frame (forced centroid / photometry on the
original pixels), then vetted against Legacy Survey DR10 static sources, the static
(unshifted) stack and frame-to-frame consistency.

The same code with a single frame is the single-frame reference used for depth-gain tests.
"""
import sys
from pathlib import Path

import numpy as np
import sep
from scipy.ndimage import map_coordinates, maximum_filter
from scipy.signal import fftconvolve

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deep_io as D  # noqa: E402

PIX = D.PIX
T_LIST = 4.0            # list peaks above this (matched-filter SNR, empirically normalised)
CLIP_K = 4.0


class Frame:
    """One exposure: predicted position at its mid-time and the CCD(s) that cover it."""

    def __init__(self, md5, mjd, band, exposure, pred, ccds):
        self.md5, self.mjd, self.band, self.exposure = md5, mjd, band, exposure
        self.pred = pred                    # dict ra dec dra_cosd ddec vmag ...
        self.ccds = ccds                    # list of D.CCD
        self.fwhm = float(np.median([c.fwhm for c in ccds])) if ccds else np.nan
        self.sig_norm = float(np.median([np.median(c.rms[~c.bad]) * c.scale for c in ccds])) \
            if ccds else np.nan

    def m5(self):
        return float(np.median([c.m5() for c in self.ccds]))

    def coords(self, XI, ETA, ra0, dec0):
        """Pixel coords on every CCD of sky points (XI, ETA) around (ra0, dec0) + Jacobian."""
        ra, dec = D.deproject(XI, ETA, ra0, dec0)
        out = []
        for c in self.ccds:
            x, y = c.w2p(ra.ravel(), dec.ravel())
            x, y = x.reshape(XI.shape), y.reshape(XI.shape)
            h, w = XI.shape[0] // 2, XI.shape[1] // 2
            # d(pixel)/d(arcsec) at grid centre (grid step is PIX arcsec)
            J = np.array([[x[h, w + 1] - x[h, w - 1], x[h + 1, w] - x[h - 1, w]],
                          [y[h, w + 1] - y[h, w - 1], y[h + 1, w] - y[h - 1, w]]]) / (2 * PIX)
            out.append((x, y, J))
        return out

    def sample(self, crd, shift=(0.0, 0.0)):
        """Normalised flux and sigma on the grid, sky shifted by `shift` arcsec (xi, eta)."""
        shape = crd[0][0].shape if crd else (1, 1)
        val = np.full(shape, np.nan, np.float32)
        sig = np.full(shape, np.nan, np.float32)
        for c, (x, y, J) in zip(self.ccds, crd):
            xx = x + J[0, 0] * shift[0] + J[0, 1] * shift[1]
            yy = y + J[1, 0] * shift[0] + J[1, 1] * shift[1]
            ok = (xx >= 1) & (xx <= c.nx - 2) & (yy >= 1) & (yy <= c.ny - 2) & np.isnan(val)
            if not ok.any():
                continue
            pts = [yy[ok], xx[ok]]
            v = map_coordinates(c.data, pts, order=1)
            r = map_coordinates(c.rms, pts, order=1)
            b = map_coordinates(c.bad.astype(np.float32), pts, order=1) > 0.01
            v[b], r[b] = np.nan, np.nan
            val[ok], sig[ok] = v * c.scale, r * c.scale
        return val, sig


def kernel(fwhm_pix, trail_xy_pix):
    """Unit-sum Gaussian PSF convolved with a trail (dx, dy) in grid pixels."""
    s = fwhm_pix / 2.355
    L = float(np.hypot(*trail_xy_pix))
    half = int(np.ceil(3 * s + L / 2)) + 1
    yy, xx = np.mgrid[-half:half + 1, -half:half + 1].astype(float)
    k = np.zeros_like(xx)
    nsub = max(1, int(np.ceil(L / (0.5 * s))) + 1)
    for f in np.linspace(-0.5, 0.5, nsub) if nsub > 1 else [0.0]:
        k += np.exp(-((xx - f * trail_xy_pix[0]) ** 2 + (yy - f * trail_xy_pix[1]) ** 2) / (2 * s * s))
    return k / k.sum()


def combine(vals, sigs, fwhms, clip=True):
    """Clipped inverse-variance (point-source optimal) mean. vals/sigs: (n, H, W)."""
    n = vals.shape[0]
    w = 1.0 / (sigs ** 2 * (np.asarray(fwhms)[:, None, None] ** 2))
    good = np.isfinite(vals) & np.isfinite(w)
    if clip and n >= 3:
        med = np.nanmedian(np.where(good, vals, np.nan), axis=0)
        dev = vals - med[None]
        good &= ~((dev > CLIP_K * sigs + 0.3 * np.abs(med)[None]) | (dev < -6 * sigs))
    w = np.where(good, w, 0.0)
    v = np.where(good, vals, 0.0)
    sw = w.sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        S = (w * v).sum(0) / sw
        var = (w ** 2 * np.where(good, sigs, 0) ** 2).sum(0) / sw ** 2
    cov = good.sum(0)
    S[sw == 0] = 0.0
    var[sw == 0] = 0.0
    return S.astype(np.float32), var.astype(np.float32), cov


def snr_map(S, var, cov, K, min_cov):
    valid = (cov >= min_cov).astype(np.float32)
    num = fftconvolve(S * valid, K, mode="same")
    den = np.sqrt(np.clip(fftconvolve(var * valid, K ** 2, mode="same"), 1e-30, None))
    frac = fftconvolve(valid, K, mode="same")
    snr = np.where(frac > 0.8, num / den / np.clip(frac, 1e-3, None), np.nan)
    return snr


def robust_scale(x):
    x = x[np.isfinite(x)]
    if x.size < 100:
        return 1.0
    return 1.4826 * np.median(np.abs(x - np.median(x)))


class ObjectNight:
    """All frames of one object on one night with the Horizons predictions per frame."""

    def __init__(self, des, frames, search_rad, rate_halfwidth=0.0, grid_margin=8.0):
        self.des = des
        self.frames = [f for f in frames if f.ccds]
        n = len(self.frames)
        t = np.array([f.mjd for f in self.frames])
        w = np.array([1 / (f.sig_norm * f.fwhm) ** 2 for f in self.frames])
        tm = (w * t).sum() / w.sum()
        self.iref = int(np.argmin(np.abs(t - tm)))
        self.t_ref = t[self.iref]
        self.dt_h = (t - self.t_ref) * 24.0
        p = self.frames[self.iref].pred
        self.ra_ref, self.dec_ref = p["ra"], p["dec"]
        self.rate = (p["dra_cosd"], p["ddec"])
        self.search_rad = search_rad
        R = max(search_rad + grid_margin, 30.0)     # >= 30" so the noise scale is well measured
        m = int(np.ceil(R / PIX))
        ax = np.arange(-m, m + 1) * PIX
        self.XI, self.ETA = np.meshgrid(ax, ax)
        self.m = m
        span = self.dt_h.max() - self.dt_h.min() if n > 1 else 0.0
        fw = np.median([f.fwhm for f in self.frames]) * PIX
        step = 0.5 * fw / span if span > 0 else np.inf
        k = 0 if not np.isfinite(step) or rate_halfwidth < step / 2 else \
            min(int(np.ceil(rate_halfwidth / step)), 5)
        offs = np.arange(-k, k + 1) * (step if k else 0.0)
        self.dv = [(a, b) for a in offs for b in offs]
        self.crd = [f.coords(self.XI, self.ETA, f.pred["ra"], f.pred["dec"]) for f in self.frames]

    # ------------------------------------------------------------------ core search
    def cube(self, dv, idx=None):
        idx = range(len(self.frames)) if idx is None else idx
        vals, sigs = [], []
        for i in idx:
            s = (dv[0] * self.dt_h[i], dv[1] * self.dt_h[i])
            v, g = self.frames[i].sample(self.crd[i], s)
            vals.append(v)
            sigs.append(g)
        return np.array(vals), np.array(sigs)

    def kern(self, idx):
        fw = np.median([self.frames[i].fwhm for i in idx])
        exp = np.median([self.frames[i].exposure for i in idx])
        trail = np.array(self.rate) * exp / 3600.0 / PIX        # grid pixels (xi, eta)
        return kernel(fw, trail), fw

    def frame_kernels(self, idx):
        ks = []
        for i in idx:
            f = self.frames[i]
            trail = np.array(self.rate) * f.exposure / 3600.0 / PIX
            ks.append(kernel(f.fwhm, trail))
        return ks

    def mf_maps(self, dv, idx, ks):
        """Per-frame matched-filter flux estimates and variances (n, H, W)."""
        vals, sigs = self.cube(dv, idx)
        F, V = [], []
        for v, g, K in zip(vals, sigs, ks):
            valid = np.isfinite(v) & np.isfinite(g)
            v0 = np.where(valid, v, 0.0)
            var0 = np.where(valid, g * g, 0.0)
            K2 = K * K
            s2 = fftconvolve(valid.astype(np.float32), K2, mode="same")
            num = fftconvolve(v0, K, mode="same")
            den = fftconvolve(var0, K2, mode="same")
            frac = fftconvolve(valid.astype(np.float32), K, mode="same")
            ok = (frac > 0.8) & (s2 > 0)
            with np.errstate(invalid="ignore", divide="ignore"):
                F.append(np.where(ok, num / s2, np.nan))
                V.append(np.where(ok, den / s2 ** 2, np.nan))
        return np.array(F), np.array(V)

    def combine_mf(self, F, V, clip=True):
        """Optimal combination of per-frame matched-filter estimates (outlier-clipped)."""
        n = F.shape[0]
        good = np.isfinite(F) & np.isfinite(V) & (V > 0)
        if clip and n >= 3:
            med = np.nanmedian(np.where(good, F, np.nan), axis=0)
            sd = np.sqrt(np.where(good, V, np.nan))
            dev = F - med[None]
            with np.errstate(invalid="ignore"):
                good &= ~((dev > CLIP_K * sd + 0.3 * np.abs(med)[None]) | (dev < -5 * sd))
        with np.errstate(invalid="ignore", divide="ignore"):
            w = np.where(good, 1.0 / V, 0.0)
            sw = w.sum(0)
            flux = np.where(sw > 0, (w * np.where(good, F, 0)).sum(0) / sw, np.nan)
            snr = flux * np.sqrt(sw)
        return snr, flux, good.sum(0)

    def search(self, idx=None, t_list=T_LIST, center=(0.0, 0.0), radius=None, keep=False):
        """Search frames `idx` (default all). Returns (peaks, info)."""
        idx = list(range(len(self.frames))) if idx is None else list(idx)
        ks = self.frame_kernels(idx)
        fw = float(np.median([self.frames[i].fwhm for i in idx]))
        min_cov = max(1, int(np.ceil(0.6 * len(idx))))
        best = None
        scale = None
        for j, dv in enumerate(self.dv):
            F, V = self.mf_maps(dv, idx, ks)
            snr, flux, cov = self.combine_mf(F, V)
            snr = np.where(cov >= min_cov, snr, np.nan)
            if scale is None:
                scale = robust_scale(snr)
            snr = snr / scale
            if best is None:
                best = snr.copy()
                arg = np.zeros(snr.shape, np.int16)
            else:
                upd = np.nan_to_num(snr, nan=-99) > np.nan_to_num(best, nan=-99)
                best[upd] = snr[upd]
                arg[upd] = j
        radius = self.search_rad if radius is None else radius
        rr = np.hypot(self.XI - center[0], self.ETA - center[1])
        b = np.nan_to_num(best, nan=-99)
        pk = (maximum_filter(b, size=7) == b) & (b >= t_list) & (rr <= radius)
        peaks = []
        for r, c in zip(*np.nonzero(pk)):
            peaks.append(dict(row=int(r), col=int(c), xi=float(self.XI[r, c]),
                              eta=float(self.ETA[r, c]), snr=float(b[r, c]),
                              dv=self.dv[int(arg[r, c])], j=int(arg[r, c])))
        peaks.sort(key=lambda p: -p["snr"])
        trail_px = max(float(np.hypot(*self.rate)) * self.frames[i].exposure / 3600.0 / PIX
                       for i in idx)
        d_sup = max(3.0 * fw, trail_px + 2.0 * fw)
        kept = []
        for p in peaks:                       # one peak per source (trailed sources split)
            if all(np.hypot(p["row"] - q["row"], p["col"] - q["col"]) > d_sup for q in kept):
                kept.append(p)
        peaks = kept
        info = dict(scale=scale, n=len(idx), fwhm_pix=fw, maxsnr=float(np.nanmax(
            np.where(rr <= radius, best, np.nan))) if np.isfinite(best).any() else np.nan)
        if keep:
            info["best"] = best
        return peaks, info

    # ------------------------------------------------------------------ measurement
    def measure(self, peak, idx=None):
        """Refine a stack peak: position at t_ref, magnitude, per-frame forced measurements."""
        idx = list(range(len(self.frames))) if idx is None else list(idx)
        dv = peak["dv"]
        vals, sigs = self.cube(dv, idx)
        S, var, cov = combine(vals, sigs, [self.frames[i].fwhm for i in idx])
        K, fw = self.kern(idx)
        Sf = np.ascontiguousarray(np.nan_to_num(S).astype(np.float64))
        x0, y0 = float(peak["col"]), float(peak["row"])
        xw, yw, flag = sep.winpos(Sf, np.array([x0]), np.array([y0]), np.array([fw / 2.355]))
        xw, yw = (float(xw[0]), float(yw[0])) if (flag[0] == 0 and
                                                  np.hypot(xw[0] - x0, yw[0] - y0) < 3) else (x0, y0)
        exp = float(np.median([self.frames[i].exposure for i in idx]))
        tvec = np.array(self.rate) * exp / 3600.0 / PIX            # trail in grid pixels
        L = float(np.hypot(*tvec))
        if L > 2 * fw:      # trailed: flux-weighted moments in a box along the trail
            u = tvec / L
            yy, xx = np.mgrid[0:Sf.shape[0], 0:Sf.shape[1]].astype(float)
            for _ in range(3):
                dx, dy = xx - xw, yy - yw
                al, ac = dx * u[0] + dy * u[1], -dx * u[1] + dy * u[0]
                box = (np.abs(al) <= L / 2 + fw) & (np.abs(ac) <= fw)
                wgt = np.clip(Sf, 0, None) * box
                if wgt.sum() <= 0:
                    break
                xw, yw = float((wgt * xx).sum() / wgt.sum()), float((wgt * yy).sum() / wgt.sum())
        xi = (xw - self.m) * PIX
        eta = (yw - self.m) * PIX
        ra, dec = D.deproject(xi, eta, self.ra_ref, self.dec_ref)
        rap = max(1.5 * fw, 3.0) / 1.0
        fl, fe, _ = sep.sum_circle(Sf, np.array([xw]), np.array([yw]), rap,
                                   err=np.sqrt(np.clip(np.nan_to_num(var), 0, None)).astype(np.float64))
        if L > 2 * fw:      # trailed: flux in a box along the trail
            dx, dy = xx - xw, yy - yw
            al, ac = dx * u[0] + dy * u[1], -dx * u[1] + dy * u[0]
            box = (np.abs(al) <= L / 2 + 1.5 * fw) & (np.abs(ac) <= 1.5 * fw)
            fl = np.array([float((Sf * box).sum())])
            fe = np.array([float(np.sqrt(np.clip(np.nan_to_num(var), 0, None)[box].sum()))])
        mag = D.ZP_NORM - 2.5 * np.log10(fl[0]) if fl[0] > 0 else np.nan
        out = dict(xi=xi, eta=eta, ra=float(ra), dec=float(dec), mjd_ref=self.t_ref,
                   dv_ra=dv[0], dv_dec=dv[1], rate_ra=self.rate[0] + dv[0],
                   rate_dec=self.rate[1] + dv[1], mag_stack=mag,
                   ap_snr_stack=float(fl[0] / max(fe[0], 1e-30)))
        # per-frame forced measurement on the original pixels
        per = []
        for i in idx:
            f = self.frames[i]
            s = (xi + dv[0] * self.dt_h[i], eta + dv[1] * self.dt_h[i])
            rai, deci = D.deproject(s[0], s[1], f.pred["ra"], f.pred["dec"])
            rec = dict(md5=f.md5, mjd=f.mjd, band=f.band, ra_pred_track=float(rai),
                       dec_pred_track=float(deci), snr=np.nan, mag=np.nan, flux=np.nan,
                       ferr=np.nan, ra=np.nan, dec=np.nan, hdu=None)
            for c in f.ccds:
                x, y = [float(a[0]) for a in c.w2p(rai, deci)]
                if not (5 <= x < c.nx - 5 and 5 <= y < c.ny - 5):
                    continue
                d = c.data.astype(np.float64)
                xs, ys, fl_ = sep.winpos(d, np.array([x]), np.array([y]), np.array([c.fwhm / 2.355]))
                if fl_[0] != 0 or np.hypot(xs[0] - x, ys[0] - y) > 2.0:
                    xs, ys = np.array([x]), np.array([y])
                r_ap = max(1.5 * c.fwhm, 3.0)
                flx, fer, _ = sep.sum_circle(d, np.array([x]), np.array([y]), r_ap,
                                             err=c.rms.astype(np.float64))
                rr, dd = [float(a[0]) for a in c.p2w(xs[0], ys[0])]
                rec.update(hdu=c.hdu, x=float(xs[0]), y=float(ys[0]), ra=float(rr),
                           dec=float(dd), flux=float(flx[0] * c.scale),
                           ferr=float(fer[0] * c.scale), snr=float(flx[0] / max(fer[0], 1e-9)),
                           mag=(c.magzero + c.vcol - 2.5 * np.log10(flx[0])) if flx[0] > 0 else np.nan)
                break
            per.append(rec)
        fl_ = np.array([p["flux"] for p in per])
        fe_ = np.array([p["ferr"] for p in per])
        ok = np.isfinite(fl_) & np.isfinite(fe_) & (fe_ > 0)
        if ok.sum() >= 2:
            w = 1 / fe_[ok] ** 2
            mean = (w * fl_[ok]).sum() / w.sum()
            contrib = w * fl_[ok]
            out.update(n_frames=int(ok.sum()), n_pos=int((fl_[ok] / fe_[ok] > 1).sum()),
                       max_frac=float(contrib.max() / max(contrib.sum(), 1e-30)),
                       chi2r=float(((fl_[ok] - mean) ** 2 * w).sum() / (ok.sum() - 1)))
        else:
            out.update(n_frames=int(ok.sum()), n_pos=0, max_frac=1.0, chi2r=np.nan)
        out["per_frame"] = per
        return out

    def static_snr(self, xi, eta, idx=None):
        """Matched-filter SNR at (xi, eta) in the unshifted (sky-fixed) stack."""
        idx = list(range(len(self.frames))) if idx is None else list(idx)
        h = int(np.ceil(10 / PIX))
        ax = np.arange(-h, h + 1) * PIX
        XI, ETA = np.meshgrid(ax + xi, ax + eta)
        vals, sigs = [], []
        for i in idx:
            f = self.frames[i]
            crd = f.coords(XI, ETA, self.ra_ref, self.dec_ref)
            v, s = f.sample(crd)
            vals.append(v)
            sigs.append(s)
        vals, sigs = np.array(vals), np.array(sigs)
        S, var, cov = combine(vals, sigs, [self.frames[i].fwhm for i in idx], clip=False)
        K, _ = self.kern(idx)
        K0 = kernel(np.median([self.frames[i].fwhm for i in idx]), (0, 0))
        snr = snr_map(S, var, cov, K0, 1)
        v = snr[h - 1:h + 2, h - 1:h + 2]
        return float(np.nanmax(v)) if np.isfinite(v).any() else np.nan, int(cov[h, h])

    def cutouts(self, peak, half_arcsec=12.0, idx=None):
        """Stamps (best-rate stack, static stack, comoving single frames) around a peak."""
        idx = list(range(len(self.frames))) if idx is None else list(idx)
        r, c = peak["row"], peak["col"]
        h = int(half_arcsec / PIX)
        sl = (slice(max(r - h, 0), r + h + 1), slice(max(c - h, 0), c + h + 1))
        vals, sigs = self.cube(peak["dv"], idx)
        S, var, cov = combine(vals, sigs, [self.frames[i].fwhm for i in idx])
        singles = [vals[k][sl] for k in range(len(idx))]
        XI, ETA = self.XI[sl] + 0, self.ETA[sl] + 0
        stat = []
        for i in idx:
            f = self.frames[i]
            v, s = f.sample(f.coords(XI, ETA, self.ra_ref, self.dec_ref))
            stat.append((v, s))
        Sst, _, _ = combine(np.array([a for a, b in stat]), np.array([b for a, b in stat]),
                            [self.frames[i].fwhm for i in idx], clip=False)
        return dict(stack=S[sl], static=Sst, singles=singles,
                    sig_stack=float(np.sqrt(np.nanmedian(var[sl]))),
                    sig_single=[float(np.nanmedian(sigs[k][sl])) for k in range(len(idx))])


# ---------------------------------------------------------------------- injection
def inject(frames, xi0, eta0, vmag, ref, dv_true=(0.0, 0.0), rng=None):
    """Add a trailed Gaussian source moving with the prediction (+dv_true arcsec/h),
    located at comoving offset (xi0, eta0) arcsec, to the CCD data of every frame."""
    for i, f in enumerate(frames):
        dt = (f.mjd - ref.t_ref) * 24.0
        for c in f.ccds:
            cts = 10 ** (0.4 * (c.magzero + c.vcol - vmag))
            nsub = 9
            xs, ys = [], []
            for fr in np.linspace(-0.5, 0.5, nsub):
                tt = fr * f.exposure / 3600.0                     # hours from mid-exposure
                s = (xi0 + dv_true[0] * dt + (f.pred["dra_cosd"]) * tt,
                     eta0 + dv_true[1] * dt + (f.pred["ddec"]) * tt)
                ra, dec = D.deproject(s[0], s[1], f.pred["ra"], f.pred["dec"])
                x, y = [float(a[0]) for a in c.w2p(ra, dec)]
                xs.append(x)
                ys.append(y)
            xs, ys = np.array(xs), np.array(ys)
            if not (10 <= xs.mean() < c.nx - 10 and 10 <= ys.mean() < c.ny - 10):
                continue
            s = c.fwhm / 2.355
            h = int(np.ceil(4 * s + np.ptp(xs) + np.ptp(ys))) + 2
            cx, cy = int(round(xs.mean())), int(round(ys.mean()))
            ya, yb, xa, xb = max(cy - h, 0), min(cy + h + 1, c.ny), max(cx - h, 0), min(cx + h + 1, c.nx)
            yy, xx = np.mgrid[ya:yb, xa:xb].astype(float)
            img = np.zeros_like(xx)
            for x, y in zip(xs, ys):
                img += np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s))
            img *= cts / (2 * np.pi * s * s * nsub)
            if rng is not None:                       # source photon noise (gain ~4 e-/ADU)
                img = img + rng.normal(0, 1, img.shape) * np.sqrt(np.clip(img, 0, None) / 4.0)
            c.data[ya:yb, xa:xb] += img.astype(np.float32)


# ---------------------------------------------------------------------- loading
def _safe_headers(md5):
    try:
        D.headers(md5)
    except Exception:
        pass

def load_frames(frame_rows, preds, radius_arcsec, pool=None, max_ccds=3):
    """frame_rows: DataFrame (md5sum, mjd_mid, band, exposure); preds: same order, dicts.
    Returns list of Frame (frames whose CCDs could not be found are dropped)."""
    if pool is not None:                      # prefetch WCS headers in parallel
        list(pool.map(lambda m: _safe_headers(m), frame_rows.md5sum.unique()))
    jobs = []
    for (_, r), p in zip(frame_rows.iterrows(), preds):
        try:
            hits = D.ccds_for(r.md5sum, p["ra"], p["dec"], radius_arcsec)
        except Exception as e:  # header failure
            print(f"  header fail {r.md5sum}: {str(e)[:80]}", flush=True)
            hits = []
        jobs.append((r, p, [h[0] for h in hits][:max_ccds]))

    def load(args):
        r, p, hdus = args
        ccds = []
        for h in hdus:
            try:
                c = D.CCD(r.md5sum, h, r.band)
                if c.magzero and c.crop(p["ra"], p["dec"], radius_arcsec + 40):
                    ccds.append(c)
            except Exception as e:
                print(f"  ccd fail {r.md5sum}/{h}: {str(e)[:80]}", flush=True)
        return Frame(r.md5sum, r.mjd_mid, r.band, r.exposure, p, ccds)

    frames = list(pool.map(load, jobs)) if pool else [load(j) for j in jobs]
    return [f for f in frames if f.ccds]
