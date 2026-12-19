# -*- coding: utf-8 -*-
"""Synthetic bodies for a pilot field (rule 2026-11-24 17:28, item 5): true bound Kepler orbits with radial velocity.
Each body is placed inside a random class-4 cell of the field at the middle of that cell's window, then its astrometric
place is computed for every exposure of the field.  usage: fakes.py FID [N]   seed = 20261124 + FID"""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from common import *; import orbit as ob
fid=int(sys.argv[1]); N=int(sys.argv[2]) if len(sys.argv)>2 else 720; rng=np.random.default_rng(20261124+fid)
F=[f for f in fields() if f['fid']==fid][0]; M=pd.read_parquet(os.path.join(PILOT,'manifest.parquet')); M=M[M.fid==fid].reset_index(drop=True)
C=pd.read_csv(os.path.join(P9,'cells_v2_tier4.csv')); C=C[(C.dec>=F['dec0'])&(C.dec<F['dec0']+5)&(((C.ra-F['ra0'])%360)*F['cd']<6)].reset_index(drop=True)
RCL=[30,45,80,150,300,600,1000,1500]; OBS=ob.observer(M.mjd_mid.values); EPS=np.radians(23.4392911); pole=np.array([0,-np.sin(EPS),np.cos(EPS)])
COL={'solar':dict(g=0.45,r=0.0,i=-0.10,VR=0.0),'red':dict(g=0.95,r=0.0,i=-0.40,VR=0.10)}
pop=[]; obs=[]
for k in range(N):
    c=C.iloc[rng.integers(len(C))]; nights=np.array(c.nights.split(),float); t0=nights.mean()+0.7
    ra=c.ra+(rng.random()-0.5)/np.cos(np.radians(c.dec)); dec=c.dec+rng.random()-0.5
    rc=RCL[k%8]; r=rc*rng.uniform(0.9,1.1) if rc>30 else rng.uniform(30,33); kind='regular' if rng.random()<0.7 else 'wild'
    P=ob.state_from_sky(ra,dec,r,t0); rh=P/r; vc=np.sqrt(ob.GM/r)
    if kind=='regular':   # prograde, motion within 40 deg of the ecliptic plane, |v_r| <= 0.3 v, speed 0.8..1.2 circular
        tz=np.cross(pole,rh); tz/=np.linalg.norm(tz); tn=np.cross(rh,tz); inc=np.radians(rng.uniform(-40,40)); f=rng.uniform(0.8,1.2); vr=rng.uniform(-0.3,0.3)
        V=vc*f*(np.sqrt(1-vr*vr)*(np.cos(inc)*tz+np.sin(inc)*tn)+vr*rh)
    else:                 # any direction, bound, speed 0.5..1.35 circular
        d=rng.normal(size=3); d/=np.linalg.norm(d); V=vc*rng.uniform(0.5,1.35)*d
    mr=rng.uniform(21.0,24.5); color='solar' if k%2==0 else 'red'
    a=1/(2/r-V@V/ob.GM); ecc=np.linalg.norm(np.cross(V,np.cross(P,V))/ob.GM-rh)
    pop.append(dict(fake_id=fid*100000+k,rclass=rc,r=r,kind=kind,color=color,mag_r=mr,cell=int(c.cell),t0=t0,ra0=ra,dec0=dec,a=a,e=ecc,vr_frac=float(V@rh/vc),x=P[0],y=P[1],z=P[2],vx=V[0],vy=V[1],vz=V[2]))
    ra_t,dec_t,dist=ob.sky(P,V,t0,M.mjd_mid.values,OBS)
    sepd=np.hypot((ra_t-M.ra_center.values)*np.cos(np.radians(dec_t)),dec_t-M.dec_center.values); m=sepd<1.25
    for i in np.where(m)[0]:
        obs.append((fid*100000+k,int(M.exp_key[i]),ra_t[i],dec_t[i],mr+COL[color][M.band[i]],dist[i]))
Pp=pd.DataFrame(pop); O=pd.DataFrame(obs,columns=['fake_id','exp_key','ra','dec','mag','dist'])
Pp.to_parquet(os.path.join(PILOT,'fakes_field%d.parquet'%fid),index=False); O.to_parquet(os.path.join(PILOT,'fake_obs_field%d.parquet'%fid),index=False)
nn=O.merge(M[['exp_key','nite']]).groupby('fake_id').nite.nunique(); print('field',fid,'bodies',len(Pp),'cells',len(C),'rows',len(O),'within 1.25 deg of an exposure centre on >=3 nights:',int((nn>=3).sum()),'e max %.2f'%Pp.e.max())
print(Pp.groupby(['rclass','kind']).size().unstack().to_string())
