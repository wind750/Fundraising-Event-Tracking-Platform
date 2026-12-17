"""CTPR experimental historical analog model; not Allen's proprietary HRF.
All offsets use calendar dates; projections are on an approximate weekday grid.
No price targets, trade signals or calibrated probabilities.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd

CYCLES = (("54w", pd.DateOffset(weeks=54)), ("147w", pd.DateOffset(weeks=147)),
          ("7y", pd.DateOffset(years=7)), ("22y", pd.DateOffset(years=22)),
          ("34y", pd.DateOffset(years=34)), ("37y", pd.DateOffset(years=37)),
          ("60y", pd.DateOffset(years=60)), ("88y", pd.DateOffset(years=88)))

@dataclass(frozen=True)
class Config:
    lookback: int = 60
    horizon: int = 65
    min_corr: float = 0.35
    min_votes: int = 3
    swing_radius: int = 3
    amplitude: float = 1.0
    tolerance: int = 2


def clean(close):
    if not isinstance(close, pd.Series):
        raise ValueError('Expected daily close Series')
    s = close.copy()
    s.index = pd.DatetimeIndex(pd.to_datetime(s.index)).tz_localize(None).normalize()
    s = s.sort_index()
    if s.index.has_duplicates:
        raise ValueError('Duplicate daily dates')
    s = pd.to_numeric(s, errors='coerce')
    if not np.isfinite(s).all() or (s <= 0).any():
        raise ValueError('Invalid or missing close')
    if (s.index.day_of_week > 4).any():
        raise ValueError('Expected weekday equity sessions')
    return s


def swings(path, cfg):
    """Offline label or projected shape; not an immediately observable pivot."""
    x = np.asarray(path, dtype=float)
    out = []
    r = cfg.swing_radius
    for i in range(r, len(x)-r):
        a, b = x[i-r:i], x[i+1:i+r+1]
        if x[i] > max(a.max(), b.max()) and min(x[i]-a.min(), x[i]-b.min()) >= cfg.amplitude:
            out.append((i, 'top'))
        elif x[i] < min(a.min(), b.min()) and min(a.max()-x[i], b.max()-x[i]) >= cfg.amplitude:
            out.append((i, 'bottom'))
    return out


def forecast(close, asof=None, cfg=Config()):
    s = clean(close)
    if asof is not None:
        s = s.loc[:pd.Timestamp(asof)]
    if len(s) < cfg.lookback+1:
        raise ValueError('Insufficient current history')
    if min(cfg.lookback, cfg.horizon, cfg.min_votes, cfg.swing_radius) < 1 or cfg.tolerance < 0 or cfg.amplitude <= 0 or not 0 < cfg.min_corr <= 1:
        raise ValueError('Invalid configuration')
    t = s.index[-1]
    log = np.log(s.to_numpy())
    recent = np.diff(log[-cfg.lookback-1:])
    sigma = recent.std()
    if sigma <= 1e-12:
        raise ValueError('Flat current history')
    target = np.r_[0., np.cumsum(recent)]
    paths, rows = {}, []
    for name, offset in CYCLES:
        anchor = t-offset
        j = s.index.searchsorted(anchor, side='right')-1
        if j < cfg.lookback or j+cfg.horizon >= len(s) or (anchor-s.index[j]).days > 7:
            continue
        dates = s.index[j-cfg.lookback:j+cfg.horizon+1]
        if (dates[1:]-dates[:-1]).days.max() > 10:
            continue
        past = log[j-cfg.lookback:j+1]-log[j-cfg.lookback]
        vol = np.diff(past).std()
        if vol <= 1e-12 or past.std() <= 1e-12 or target.std() <= 1e-12:
            continue
        corr = float(np.corrcoef(target,past)[0,1])
        if not np.isfinite(corr) or abs(corr)<cfg.min_corr:
            continue
        sign = 1 if corr >= 0 else -1
        paths[name] = sign*(log[j:j+cfg.horizon+1]-log[j])/vol
        rows.append(dict(cycle=name, anchor=s.index[j], polarity=sign, shape_corr=abs(corr), return_corr=float(sign*np.corrcoef(recent,np.diff(past))[0,1])))
    frame = pd.DataFrame(paths, index=pd.RangeIndex(cfg.horizon+1,name='session_offset'))
    mean = frame.mean(axis=1)
    events = []
    votes = {k:swings(v,cfg) for k,v in paths.items()}
    for i, direction in swings(mean,cfg) if len(paths)>=cfg.min_votes else []:
        supporting = [k for k,ev in votes.items() if any(d==direction and abs(j-i)<=cfg.tolerance for j,d in ev)]
        if len(supporting)>=cfg.min_votes:
            events.append(dict(offset=i, direction=direction, votes=len(supporting), total=len(paths), cycles=', '.join(supporting)))
    return dict(asof=t, paths=frame, mean=mean, candidates=pd.DataFrame(rows), events=pd.DataFrame(events,columns=['offset','direction','votes','total','cycles']), trend_20=float((log[-1]-log[-min(21,len(log))])/sigma/np.sqrt(min(20,len(log)-1))), sigma=sigma)


def score_legs(projected, actual, cfg=Config()):
    """Score projected swing legs independently of earlier price extrema.
    Experimental definition: endpoint displacement in daily-volatility units.
    Allow endpoint timing tolerance, but never search outside the outcome block.
    """
    p, a = np.asarray(projected, float), np.asarray(actual, float)
    if len(p) != len(a) or not np.isfinite(p).all() or not np.isfinite(a).all():
        return []
    knots = [0] + [i for i, _ in swings(p, cfg)] + [len(p)-1]
    out = []
    for i, j in zip(knots, knots[1:]):
        delta = p[j]-p[i]
        if abs(delta)<cfg.amplitude or j-i<cfg.swing_radius:
            continue
        direction = 1 if delta>0 else -1
        ends = range(max(i+1,j-cfg.tolerance),min(len(a)-1,j+cfg.tolerance)+1)
        hit = any(direction*(a[k]-a[i])>=cfg.amplitude for k in ends)
        out.append(dict(start=i,end=j,direction='up' if direction>0 else 'down',hit=hit))
    return out


def walk_forward(close, start, cfg=Config(), stride=65):
    """Nonoverlapping outcome blocks; development evidence only."""
    s = clean(close)
    if stride < cfg.horizon:
        raise ValueError('Outcome blocks must not overlap')
    rng = np.random.default_rng(20261217)
    rows=[]
    for i in range(max(cfg.lookback,s.index.searchsorted(pd.Timestamp(start))),len(s)-cfg.horizon,stride):
        try:
            f=forecast(s.iloc[:i+1],cfg=cfg)
        except ValueError:
            continue
        actual=np.log(s.iloc[i:i+cfg.horizon+1].to_numpy()/s.iloc[i])/f['sigma']
        labels=swings(actual,cfg)
        ev=f['events']
        matched=set(); hits=0
        for e in ev.itertuples():
            options=[(abs(j-e.offset),k) for k,(j,d) in enumerate(labels) if k not in matched and d==e.direction and abs(j-e.offset)<=cfg.tolerance]
            if options:
                matched.add(min(options)[1]); hits+=1
        random_hits=[]
        for _ in range(100):
            used=set(); n=0
            for e in ev.itertuples():
                j0=int(rng.integers(cfg.swing_radius,cfg.horizon-cfg.swing_radius+1))
                options=[(abs(j-j0),k) for k,(j,d) in enumerate(labels) if k not in used and d==e.direction and abs(j-j0)<=cfg.tolerance]
                if options: used.add(min(options)[1]); n+=1
            random_hits.append(n)
        pred=f['mean'].iloc[-1]
        legs=score_legs(f['mean'],actual,cfg) if len(f['paths'].columns)>=cfg.min_votes else []
        rows.append(dict(asof=f['asof'], forecasts=len(ev), hits=hits, legs=len(legs), leg_hits=sum(x['hit'] for x in legs), actual_turns=len(labels), random_hits=float(np.mean(random_hits)), direction_hit=float(np.sign(pred)==np.sign(actual[-1])) if np.isfinite(pred) else np.nan, path_corr=float(np.corrcoef(f['mean'],actual)[0,1]) if np.isfinite(pred) and f['mean'].std()>0 and actual.std()>0 else np.nan))
    return pd.DataFrame(rows)
