# -*- coding: utf-8 -*-
"""distant-search (Fable 5.2): shared paths and helpers. Rule: docs/rules_changelog.md 2026-11-24 17:28."""
import os, io, time, sqlite3, urllib.request, urllib.parse, numpy as np, pandas as pd
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P9=os.path.join(ROOT,'out','planet9'); PILOT=os.environ.get('DISTANT_PILOT') or os.path.join(P9,'pilot')   # DISTANT_PILOT: separate tree for a second backend
REFS=os.environ.get('DISTANT_REFS') or os.path.join(P9,'pilot','refs')
MARGIN=0.8   # deg around the 6x5 field kept in catalogs and reference lists
def fields():
    f=pd.read_csv(os.path.join(P9,'pilot_fields.csv')); out=[]
    for i,r in f.iterrows():
        cd=np.cos(np.radians(r.dec0+2.5)); out.append(dict(fid=i+1,ra0=r.ra0,dec0=r.dec0,cd=cd,ra_lo=r.ra0-MARGIN/cd,ra_hi=r.ra0+(6+MARGIN)/cd,dec_lo=r.dec0-MARGIN,dec_hi=r.dec0+5+MARGIN))
    return out
def tap(q,tries=4,timeout=900):
    data=urllib.parse.urlencode(dict(REQUEST='doQuery',LANG='ADQL',FORMAT='csv',QUERY=q)).encode(); err=None
    for k in range(tries):
        try:
            t=urllib.request.urlopen('https://datalab.noirlab.edu/tap/sync',data,timeout=timeout).read().decode()
            if t.lstrip().startswith('<'): raise RuntimeError('TAP error: '+t[:200])
            return pd.read_csv(io.StringIO(t))
        except Exception as e: err=e; time.sleep(10*(k+1))
    raise err
def db(path=None):
    c=sqlite3.connect(path or os.path.join(PILOT,'units.sqlite'),timeout=120); c.execute('pragma journal_mode=WAL'); return c
