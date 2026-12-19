# -*- coding: utf-8 -*-
"""conv2 (rules_changelog 2026-11-30 (A19)-3): null mode dshuf:K for link.null_geom.  The old shuffle:K permutes nights only inside runs (gaps <= 30.5 d):
on M83 2021 (7 nights, runs 3+1+3) it gives only 4 different permutations and the lonely night never moves.  dshuf:K: every night takes the first-exposure
epoch of ANOTHER night at most L days away (a derangement of all nights); L = the smallest whole number of days >= 1 with >= NPERM = 10 such derangements.
All such derangements (exhaustive up to 9 nights, else 200000 random draws, deduplicated) sorted lexicographically, shuffled once with seed 20261130;
K = 1..10 takes the K-th: the 10 are different by construction, checked by assert.  Exposure times inside a night keep their offsets (as shuffle)."""
import itertools, numpy as np
NPERM = 10; SEED = 20261130


def derangements(base):
    n = len(base); dt = np.abs(base[:, None] - base[None])
    if n <= 9: P = np.array([p for p in itertools.permutations(range(n)) if all(p[i] != i for i in range(n))])
    else:
        r = np.random.default_rng(SEED); P = np.array([r.permutation(n) for _ in range(200000)]); P = np.unique(P[(P != np.arange(n)).all(1)], axis=0)
    mx = dt[np.arange(n), P].max(1)
    for L in range(1, int(np.ceil(dt.max())) + 2):
        S = P[mx <= L]
        if len(S) >= NPERM: break
    S = S[np.lexsort(S.T[::-1])]; S = S[np.random.default_rng(SEED).permutation(len(S))][:NPERM]
    assert len({tuple(p) for p in S}) == NPERM and (S != np.arange(n)).all(), 'dshuf: not 10 different derangements'
    return S, L


def null_geom_dshuf(E, mode, ob):
    k = int(mode.split(':')[1]); assert 1 <= k <= NPERM
    nite = E.nite.values; nights = np.unique(nite); base = np.array([E.mjd.values[nite == n].min() for n in nights])
    S, L = derangements(base); new = base[S[k - 1]]; mp = dict(zip(nights, new - base))
    t_e = E.mjd.values.astype(float) + np.array([mp[n] for n in nite]); return t_e, ob.observer(t_e), np.zeros((len(E), 2))


def install(L_, ob):
    old = L_.null_geom
    L_.null_geom = lambda E, mode: null_geom_dshuf(E, mode, ob) if mode.startswith('dshuf') else old(E, mode)
