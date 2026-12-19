# -*- coding: utf-8 -*-
"""orbit_fixed.py = copy of orbit.py (2026-11-26) with kepler fixed (convergence check + bisection fallback + KeplerError); everything else byte-identical.
Observer position (no network), two-body propagation, sky positions of synthetic bodies. Units: au, day, ICRS axes, barycentric."""
import numpy as np, warnings; warnings.filterwarnings('ignore')
from astropy.time import Time
from astropy.coordinates import get_body_barycentric, EarthLocation, solar_system_ephemeris
import astropy.units as u
from astropy.utils import iers
iers.conf.auto_download=False; iers.conf.iers_degraded_accuracy='warn'; solar_system_ephemeris.set('builtin')
CTIO=EarthLocation.from_geodetic(-70.8065*u.deg,-30.1697*u.deg,2207*u.m); AU_KM=1.495978707e8
GM=2.9591220828559093e-4*1.00134   # au^3/day^2, Sun + planets (bodies beyond 30 au)
LT=0.0057755183                    # day per au
def observer(mjd):
    """barycentric ICRS position of CTIO (au) at UTC MJD (array) -> (n,3)"""
    t=Time(np.atleast_1d(mjd),format='mjd',scale='utc'); E=get_body_barycentric('earth',t).xyz.to_value(u.au).T
    g=CTIO.get_gcrs_posvel(t)[0].xyz.to_value(u.km).T/AU_KM
    return E+g
def unit(ra,dec):
    ra,dec=np.radians(ra),np.radians(dec); return np.stack([np.cos(dec)*np.cos(ra),np.cos(dec)*np.sin(ra),np.sin(dec)],-1)
def radec(v):
    v=v/np.linalg.norm(v,axis=-1,keepdims=True); return np.degrees(np.arctan2(v[...,1],v[...,0]))%360, np.degrees(np.arcsin(v[...,2]))
class KeplerError(RuntimeError):
    """Kepler equation not solved (not a ValueError on purpose: callers that drop 'unbound' orbits on ValueError must not swallow it)"""
def kepler(r0,v0,dt):
    """elliptic two-body propagation of one state (3,),(3,) to offsets dt (n,) days -> positions (n,3)
    orbit_fixed (2026-11-26, defect of orbit.py: silent Newton non-convergence for e -> 1, verify4/kepler_audit.csv):
    1) the original Newton iteration, unchanged (identical results wherever it converged);
    2) check of every element: finite and |f|/(1-e cosE) <= 1e-11 rad (f = E - e sinE - M);
    3) failed elements: bisection on the reduced anomaly Mr in [-pi,pi] (E - e sinE is monotone for e<1, root in [Mr-1,Mr+1]) to float precision;
    4) a root not bracketed to <= 1e-12 rad after that -> KeplerError (explicit, never silent). Unbound (a<=0) -> ValueError('unbound') as before."""
    r0=np.asarray(r0,float); v0=np.asarray(v0,float); dt=np.atleast_1d(dt).astype(float); R=np.linalg.norm(r0); a=1/(2/R-v0@v0/GM)
    if not a>0: raise ValueError('unbound')
    n=np.sqrt(GM/a**3); ecosE0=1-R/a; esinE0=(r0@v0)/np.sqrt(GM*a); e=np.hypot(ecosE0,esinE0); E0=np.arctan2(esinE0,ecosE0); M=E0-esinE0+n*dt
    E=M+e*np.sin(M)
    with np.errstate(all='ignore'):
        for _ in range(60):
            d=(E-e*np.sin(E)-M)/(1-e*np.cos(E)); E-=d
            if np.max(np.abs(d))<1e-14: break
        bad=~(np.abs((E-e*np.sin(E)-M)/(1-e*np.cos(E)))<=1e-11)
    if bad.any():
        if not (np.isfinite(M).all() and np.isfinite(e) and e<1): raise KeplerError('kepler: non-finite input or e>=1 (e=%r)'%e)
        Mb=M[bad]; k=np.round(Mb/(2*np.pi)); Mr=Mb-2*np.pi*k; lo=Mr-1.0; hi=Mr+1.0
        for _ in range(200):
            mid=0.5*(lo+hi); f=mid-e*np.sin(mid)-Mr; lo=np.where(f<0,mid,lo); hi=np.where(f<0,hi,mid)
            if np.all(hi-lo<=4*np.spacing(np.maximum(np.abs(lo),np.abs(hi)))+1e-300): break
        if not (np.all(np.isfinite(lo)) and np.max(hi-lo)<=1e-12): raise KeplerError('kepler: bisection failed, bracket %.3e rad'%np.max(hi-lo))
        E=E.copy(); E[bad]=0.5*(lo+hi)+2*np.pi*k
    dE=E-E0; f=1-a/R*(1-np.cos(dE)); g=dt-(dE-np.sin(dE))/n
    return f[:,None]*r0+g[:,None]*v0
def sky(r0,v0,t0,mjd,obs=None):
    """astrometric ra, dec (deg), distance (au) of a body with state (r0,v0) at t0 seen at UTC MJD (n,) with light time"""
    mjd=np.atleast_1d(mjd).astype(float); O=observer(mjd) if obs is None else obs; d=np.full(len(mjd),np.linalg.norm(r0))
    for _ in range(3):
        P=kepler(r0,v0,mjd-t0-d*LT); d=np.linalg.norm(P-O,axis=1)
    ra,dec=radec(P-O); return ra,dec,d
def state_from_sky(ra,dec,r,t0):
    """barycentric position at distance r seen from CTIO in direction (ra,dec) at t0"""
    O=observer(t0)[0]; s=unit(ra,dec); b=O@s; D=-b+np.sqrt(b*b-(O@O-r*r)); return O+D*s
if __name__=='__main__':
    rng=np.random.default_rng(1); worst=0
    for r,ecc in ((30,0.0),(30,0.8),(45,0.3),(300,0.5),(1500,0.1)):
        P=state_from_sky(180.,0.,r,57000.); vc=np.sqrt(GM/r); z=np.cross(P,[0,0,1.]); z/=np.linalg.norm(z); V=vc*np.sqrt(1-ecc)*z+0.3*vc*ecc*P/r
        T=np.array([0.,30.,400.,2000.]); K=kepler(P,V,T)
        x=np.r_[P,V]; h=0.25; acc=lambda p:-GM*p/np.linalg.norm(p)**3; f=lambda s:np.r_[s[3:],acc(s[:3])]; t=0.; out=[]
        for tt in T:
            while t<tt-1e-9:
                k1=f(x);k2=f(x+h/2*k1);k3=f(x+h/2*k2);k4=f(x+h*k3); x=x+h/6*(k1+2*k2+2*k3+k4); t+=h
            out.append(x[:3].copy())
        err=np.max(np.linalg.norm(K-np.array(out),axis=1))/r*206265; worst=max(worst,err); print('r %5d e~%.1f  Kepler vs RK4, max diff %.2e arcsec'%(r,ecc,err))
    print('SELFTEST','OK' if worst<1e-3 else 'FAIL')
    # Optional cross-check of observer() against the project's independent parallax module (not included in this copy).
    import sys,os; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','out','planet9'))
    try:
        import parallax_reference as pr
    except ImportError:
        print('observer cross-check skipped: parallax_reference is not part of the public copy')
    else:
        from astropy.coordinates import get_body_barycentric as gb
        m=np.array([57000.0,58500.0]); S=gb('sun',Time(m,format='mjd',scale='utc')).xyz.to_value(u.au).T   # arbitrary self-test epochs
        print('observer vs parallax_reference (km):',np.abs((observer(m)-S)-pr.observer_helio(m)).max()*AU_KM)
