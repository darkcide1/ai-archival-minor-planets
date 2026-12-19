"""PSF model and fits for pipeline v2.

PSF: elliptical Moffat (alpha_x, alpha_y, theta, beta), unit integral, integrated over pixels by
sub-sampling when the PSF is narrow (FWHM < 3.5 px). A trailed source is the PSF convolved with
a line segment (midpoint rule, step <= 0.25 FWHM), i.e. the image of a uniformly moving point
source; its reference point is the segment midpoint = position at mid-exposure.

All fits are weighted least squares on pixels with sigma^2 = rms^2 + max(model, 0) / gain.
Flux and local background are linear and solved exactly for every trial position (variable
projection); only the position is non-linear.
"""
import numpy as np
from scipy.optimize import least_squares


class PSF:
    def __init__(self, ax, ay, th, beta):
        self.ax, self.ay, self.th, self.beta = float(ax), float(ay), float(th), float(beta)
        k = 2 * np.sqrt(2 ** (1 / self.beta) - 1)
        self.fwhm_major, self.fwhm_minor = k * max(self.ax, self.ay), k * min(self.ax, self.ay)
        self.fwhm = float(np.sqrt(self.fwhm_major * self.fwhm_minor))
        self.os = 3 if self.fwhm_minor >= 2.5 else 5          # sub-pixels per axis (pixel integration)
        self._tpl = {}

    def params(self):
        return dict(ax=self.ax, ay=self.ay, th=self.th, beta=self.beta)

    def _point(self, dx, dy):
        c, s = np.cos(self.th), np.sin(self.th)
        u = (dx * c + dy * s) / self.ax
        v = (-dx * s + dy * c) / self.ay
        return (self.beta - 1) / (np.pi * self.ax * self.ay) * (1 + u * u + v * v) ** (-self.beta)

    def _direct(self, X, Y, x0, y0, L=0.0, ang=0.0):
        """Unit-flux image by direct summation (sub-pixels x trail samples). Slow; used to
        build the templates and as the reference in tests."""
        n = max(1, int(np.ceil(L / (0.25 * self.fwhm_minor))))
        t = (np.arange(n) + 0.5) / n - 0.5
        cx, cy = x0 + t * L * np.cos(ang), y0 + t * L * np.sin(ang)
        o = (np.arange(self.os) + 0.5) / self.os - 0.5
        out = np.zeros(np.shape(X), dtype=float)
        for sx in o:
            for sy in o:
                for a, b in zip(cx, cy):
                    out += self._point(X + sx - a, Y + sy - b)
        return out / (n * self.os ** 2)

    def _template(self, L, ang):
        """Pixel-integrated trailed PSF as a function of (dx, dy) = pixel centre - source
        centre, tabulated on a fine grid (step 1/4 px, 1/8 px for narrow PSFs) and cached."""
        key = (round(L / 0.05), round(ang / 0.004))
        tp = self._tpl.get(key)
        if tp is None:
            Lq, aq = key[0] * 0.05, key[1] * 0.004
            f = 5 if self.fwhm_minor >= 2.5 else 9          # odd: the pixel box is centred
            R = int(np.ceil(Lq / 2 + 4.0 * self.fwhm_major)) + 3
            g = np.arange(-R * f, R * f + 1) / f
            XX, YY = np.meshgrid(g, g)
            from scipy.ndimage import uniform_filter
            T = uniform_filter(self._point(XX, YY), size=f, mode="constant")     # pixel integration
            if Lq > 0:
                # convolution with the segment: samples every <= 0.5 fine cell, bilinear deposit
                from scipy.signal import fftconvolve
                n = max(2, int(np.ceil(Lq * f / 0.5)))
                t = (np.arange(n) + 0.5) / n - 0.5
                kx, ky = t * Lq * np.cos(aq) * f, t * Lq * np.sin(aq) * f
                h = int(np.ceil(Lq * f / 2)) + 2
                Kn = np.zeros((2 * h + 1, 2 * h + 1))
                ix, iy = np.floor(kx).astype(int), np.floor(ky).astype(int)
                fx, fy = kx - ix, ky - iy
                for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)),
                                  (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
                    np.add.at(Kn, (iy + dy + h, ix + dx + h), w)
                T = fftconvolve(T, Kn / Kn.sum(), mode="same")
            from scipy.ndimage import spline_filter
            tp = (spline_filter(T, order=3), f, R)
            if len(self._tpl) > 64:
                self._tpl.clear()
            self._tpl[key] = tp
        return tp

    def render(self, X, Y, x0, y0, L=0.0, ang=0.0):
        """Unit-flux image of a source centred at (x0, y0); L, ang = trail length (px) and
        direction (rad, from +x towards +y). Cubic-spline interpolation of the cached template."""
        from scipy.ndimage import map_coordinates
        T, f, R = self._template(L, ang)
        X, Y = np.asarray(X, dtype=float), np.asarray(Y, dtype=float)
        return map_coordinates(T, [((Y - y0) + R) * f, ((X - x0) + R) * f], order=3, mode="constant",
                               cval=0.0, prefilter=False)


def _linear(m, d, w):
    """Weighted LSQ of d = a*m + b. Returns a, b and the 2x2 covariance."""
    s1, sm, smm = w.sum(), (w * m).sum(), (w * m * m).sum()
    sd, smd = (w * d).sum(), (w * m * d).sum()
    det = smm * s1 - sm * sm
    if det <= 0 or not np.isfinite(det):
        return 0.0, float(sd / s1) if s1 > 0 else 0.0, np.full((2, 2), np.inf)
    a = (smd * s1 - sm * sd) / det
    b = (smm * sd - sm * smd) / det
    return float(a), float(b), np.array([[s1, -sm], [-sm, smm]]) / det


def cutout(data, rms, bad, x, y, half):
    """Pixels of a box of half-size `half` around (x, y). Returns X, Y, D, R (1-d) or None."""
    ny, nx = data.shape
    xi, yi = int(round(x)), int(round(y))
    xa, xb, ya, yb = max(xi - half, 0), min(xi + half + 1, nx), max(yi - half, 0), min(yi + half + 1, ny)
    if xb - xa < 5 or yb - ya < 5:
        return None
    D = np.asarray(data[ya:yb, xa:xb], dtype=float)
    R = np.asarray(rms[ya:yb, xa:xb], dtype=float)
    m = np.isfinite(D) & np.isfinite(R) & (R > 0)
    if bad is not None:
        m &= ~bad[ya:yb, xa:xb]
    Y, X = np.mgrid[ya:yb, xa:xb]
    return X[m].astype(float), Y[m].astype(float), D[m], R[m]


def fit_free_moffat(data, rms, bad, x, y, fwhm0, gain=np.inf):
    """Free elliptical Moffat fit to one bright star. Returns dict or None."""
    half = int(np.ceil(4 * fwhm0)) + 2
    c = cutout(data, rms, bad, x, y, half)
    if c is None or len(c[0]) < 0.8 * (2 * half + 1) ** 2:
        return None
    X, Y, D, R = c
    a0 = fwhm0 / (2 * np.sqrt(2 ** (1 / 3.0) - 1))
    amp0 = max(float(np.sum(D - np.median(D))), 1.0)

    def resid(p):
        x0, y0, lax, lay, th, beta, lamp, b = p
        psf = PSF(np.exp(lax), np.exp(lay), th, beta)
        m = np.exp(lamp) * psf._direct(X, Y, x0, y0) + b
        return (m - D) / np.sqrt(R ** 2 + np.maximum(m - b, 0) / gain)

    p0 = [x, y, np.log(a0), np.log(a0), 0.0, 3.0, np.log(amp0), float(np.median(D))]
    lo = [x - 2, y - 2, np.log(a0 / 4), np.log(a0 / 4), -np.pi, 1.3, np.log(amp0) - 5, -np.inf]
    hi = [x + 2, y + 2, np.log(a0 * 4), np.log(a0 * 4), np.pi, 12.0, np.log(amp0) + 5, np.inf]
    try:
        r = least_squares(resid, p0, bounds=(lo, hi), x_scale="jac")
    except Exception:
        return None
    if not r.success:
        return None
    x0, y0, lax, lay, th, beta, lamp, b = r.x
    ax, ay = np.exp(lax), np.exp(lay)
    if ay > ax:                       # major axis first, angle in (-pi/2, pi/2]
        ax, ay, th = ay, ax, th + np.pi / 2
    th = (th + np.pi / 2) % np.pi - np.pi / 2
    return dict(x=float(x0), y=float(y0), ax=float(ax), ay=float(ay), th=float(th), beta=float(beta),
                flux=float(np.exp(lamp)), chi2r=float(np.sum(r.fun ** 2) / max(len(D) - 8, 1)))


N_AGAIN = 3          # searches of the window repeated after the clipping removed the first peak
STATS = dict(calls=0, again=0)      # joint fits made / fits in which the window was searched again (diagnostics)


def fit_position(stamps, pos_fn, p0, span, gain=np.inf, clip=4.0, grid=True, common=None, grid_step=None):
    """Joint fit of ONE moving source in K frames.

    stamps : list of dicts with X, Y, D, R (1-d pixel arrays), psf (PSF), L, ang (trail length px,
             direction rad) for each frame.
    pos_fn : pos_fn(p) -> [(x_k, y_k)] pixel position of the trail midpoint in each frame for
             the 2 shared non-linear parameters p (e.g. offset east/north in arcsec).
    p0     : start; span = half-width of the allowed range in the units of p.
    common : None -> the flux a_k >= 0 of every frame is free (use for K = 1);
             list c_k -> ONE common flux F >= 0, a_k = F * c_k (c_k = counts per unit flux in a
             common photometric system). This is what makes the joint fit robust: a static star
             or cosmic ray in one frame cannot be absorbed by that frame's own amplitude.
    The background b_k is free per frame in both cases.
    Returns dict(p, cov (2x2), a (free per-frame flux at the solution), ea_fix, F, eF, ...).
    """
    K = len(stamps)
    STATS["calls"] += 1
    gains = gain if np.ndim(gain) else [gain] * K
    wts = [1.0 / s["R"] ** 2 for s in stamps]
    keep = [np.ones(len(s["D"]), bool) for s in stamps]

    def models(p):
        pos = pos_fn(p)
        return [s["psf"].render(s["X"], s["Y"], pos[k][0], pos[k][1], s["L"], s["ang"])
                for k, s in enumerate(stamps)]

    def free(m, k):
        """Free amplitude and background of frame k for model m (a >= 0)."""
        w = wts[k] * keep[k]
        a, b, cov = _linear(m, stamps[k]["D"], w)
        if a < 0:
            a, b = 0.0, float((w * stamps[k]["D"]).sum() / max(w.sum(), 1e-30))
        return a, b, cov

    def shared(ms):
        """Common flux F >= 0 and per-frame backgrounds. Returns F, [b_k], var(F)."""
        num = den = 0.0
        parts = []
        for k, m in enumerate(ms):
            w = wts[k] * keep[k]
            s1, sm, smm = w.sum(), (w * m).sum(), (w * m * m).sum()
            sd, smd = (w * stamps[k]["D"]).sum(), (w * m * stamps[k]["D"]).sum()
            if s1 <= 0:
                parts.append((0.0, 0.0, 1.0))
                continue
            num += common[k] * (smd - sm * sd / s1)
            den += common[k] ** 2 * (smm - sm * sm / s1)
            parts.append((sd, sm, s1))
        F = max(num / den, 0.0) if den > 0 else 0.0
        return F, [(sd - F * common[k] * sm) / s1 for k, (sd, sm, s1) in enumerate(parts)], \
            (1.0 / den if den > 0 else np.inf)

    def amps(p):
        ms = models(p)
        if common is None:
            ab = [free(m, k)[:2] for k, m in enumerate(ms)]
            return ms, [x[0] for x in ab], [x[1] for x in ab]
        F, bs, _ = shared(ms)
        return ms, [F * c for c in common], bs

    def resid(p):
        ms, a, b = amps(p)
        return np.concatenate([(a[k] * ms[k] + b[k] - stamps[k]["D"]) * np.sqrt(wts[k] * keep[k])
                               for k in range(K)])

    p0 = np.asarray(p0, dtype=float)
    best = p0

    def search():
        """Best grid point of the window with the current weights and clipping."""
        step = span / 3.0 if grid_step is None else min(span / 3.0, grid_step)
        ng = int(np.ceil(span / step))
        g = np.arange(-ng, ng + 1) * (span / ng)
        bestc, bp = np.inf, p0
        for du in g:
            for dv in g:
                c = float(np.sum(resid(p0 + [du, dv]) ** 2))
                if c < bestc:
                    bestc, bp = c, p0 + [du, dv]
        return bp

    if grid and span > 0:
        best = search()
    lo, hi = p0 - span - 1e-6, p0 + span + 1e-6
    r = None
    it, n_again = 0, 0
    while it < 3:
        try:
            r = least_squares(resid, np.clip(best, lo + 1e-9, hi - 1e-9), bounds=(lo, hi),
                              x_scale=max(span / 10, 1e-3), diff_step=None)
        except Exception as e:
            return dict(ok=False, why=f"fit error {str(e)[:60]}")
        best = r.x
        # update weights: Poisson term of the source, clip strong outliers (neighbours, cosmic rays)
        changed = False
        ms, a_, b_ = amps(best)
        f_before = shared(ms)[0] if common is not None else None
        for k in range(K):
            m, a, b = ms[k], a_[k], b_[k]
            s = stamps[k]
            var = s["R"] ** 2 + np.maximum(a * m, 0) / gains[k]
            wts[k] = 1.0 / var
            z = (a * m + b - s["D"]) / np.sqrt(var)
            newkeep = np.abs(z) < clip
            if common is None:
                # never clip the core of the model itself (a slightly wrong PSF must not eat the source)
                core = m > 0.3 * m.max()
                newkeep |= core & (z > -clip * 2)
            if (newkeep != keep[k]).any():
                changed = True
            keep[k] = newkeep
        # Found 2026-11-23 (2020 BP15): the first grid peak can be an artefact in one or two frames
        # (a star, a cosmic ray). The clipping then removes its pixels, the common flux at this
        # position drops to zero and the fit used to stay there, blind to a real source elsewhere
        # in the window. If the peak lost more than half of its common flux to the clipping, the
        # window is searched again with the clipping in force (at most N_AGAIN times).
        if common is not None and grid and span > 0 and n_again < N_AGAIN and f_before > 0 \
                and shared(models(best))[0] < 0.5 * f_before:
            best = search()
            n_again += 1
            STATS["again"] += n_again == 1
            it = 0
            continue
        if not changed and it > 0:
            break
        it += 1
    p = r.x
    # covariance of the position from the full Jacobian: d/dp (numerical) plus the linear
    # parameters (free: a_k, b_k per frame; common: F and b_k)
    eps = max(span / 200, 1e-4)
    ms, a_, b_ = amps(p)
    n = int(sum(k.sum() for k in keep))
    sw = [np.sqrt(wts[k] * keep[k]) for k in range(K)]
    sizes = [len(s["D"]) for s in stamps]
    off = np.concatenate([[0], np.cumsum(sizes)])
    J = []
    for j in range(2):
        dp = np.zeros(2)
        dp[j] = eps
        mp, mm = models(p + dp), models(p - dp)
        J.append(np.concatenate([a_[k] * (mp[k] - mm[k]) / (2 * eps) * sw[k] for k in range(K)]))
    if common is None:
        for k in range(K):
            col = np.zeros(off[-1])
            col[off[k]:off[k + 1]] = ms[k] * sw[k]
            J.append(col)
    else:
        J.append(np.concatenate([common[k] * ms[k] * sw[k] for k in range(K)]))
    for k in range(K):
        col = np.zeros(off[-1])
        col[off[k]:off[k + 1]] = sw[k]
        J.append(col)
    J = np.array(J).T
    chi2 = float(np.sum(resid(p) ** 2))
    dof = max(n - J.shape[1], 1)
    chi2r = chi2 / dof
    try:
        C = np.linalg.inv(J.T @ J) * max(chi2r, 1.0)
    except np.linalg.LinAlgError:
        # the position columns of J vanish when the flux at the solution is zero: no source there
        return dict(ok=False, why="singular covariance (no flux at the best position)" if not np.any(np.asarray(a_) > 0)
                    else "singular covariance")
    # free per-frame flux and its error at the FIXED solution (forced photometry; detection SNR)
    fr = [free(ms[k], k) for k in range(K)]
    a = np.array([x[0] for x in fr])
    ea_fix = np.sqrt(np.array([x[2][0, 0] for x in fr]) * max(chi2r, 1.0))
    out = dict(ok=True, p=p, cov=C[:2, :2], a=a, ea_fix=ea_fix, b=np.array([x[1] for x in fr]), n_again=n_again,
               chi2r=chi2r, npix=n, frac_clipped=float(1 - n / off[-1]),
               at_bound=bool(np.any(np.abs(p - p0) > 0.98 * span)))
    if common is not None:
        F, _, vF = shared(ms)
        out.update(F=float(F), eF=float(np.sqrt(vF * max(chi2r, 1.0))))
    return out


def fit_star(data, rms, bad, x, y, psf, gain=np.inf):
    """PSF-fit centre of a point source with fixed PSF shape. Returns dict or None."""
    half = int(np.ceil(2.5 * psf.fwhm_major)) + 2
    c = cutout(data, rms, bad, x, y, half)
    if c is None or len(c[0]) < 0.8 * (2 * half + 1) ** 2:
        return None
    X, Y, D, R = c
    st = [dict(X=X, Y=Y, D=D, R=R, psf=psf, L=0.0, ang=0.0)]
    f = fit_position(st, lambda p: [(p[0], p[1])], [x, y], span=2.0, gain=gain, grid=False)
    if not f.get("ok") or f["at_bound"]:
        return None
    return dict(x=float(f["p"][0]), y=float(f["p"][1]), ex=float(np.sqrt(f["cov"][0, 0])),
                ey=float(np.sqrt(f["cov"][1, 1])), flux=float(f["a"][0]), eflux=float(f["ea_fix"][0]),
                chi2r=f["chi2r"])
