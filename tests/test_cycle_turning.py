import numpy as np
import pandas as pd
import pytest
from pathlib import Path
from cycle_turning_engine import Config, forecast, clean, swings, walk_forward, score_legs


def sample():
    idx=pd.bdate_range('1928-01-01','2026-12-16')
    rng=np.random.default_rng(42)
    return pd.Series(100*np.exp(np.cumsum(rng.normal(.0001,.008,len(idx)))),index=idx)


def test_no_future_leakage():
    s=sample(); cutoff=s.index[-200]
    a=forecast(s,cutoff); b=forecast(s.loc[:cutoff])
    pd.testing.assert_frame_equal(a['paths'],b['paths'])
    pd.testing.assert_frame_equal(a['events'],b['events'])


def test_inverted_cycle(monkeypatch):
    import cycle_turning_engine as eng
    idx=pd.bdate_range('2020-01-01',periods=500)
    rng=np.random.default_rng(9); r=rng.normal(0,.01,500)
    r[-60:]=-r[239:299]
    s=pd.Series(np.exp(np.cumsum(r)),index=idx)
    monkeypatch.setattr(eng,'CYCLES',(('test',pd.DateOffset(days=(idx[-1]-idx[298]).days)),))
    f=forecast(s,cfg=Config(min_votes=1)); assert f['candidates'].iloc[0].polarity==-1
    assert f['candidates'].iloc[0].shape_corr>0.999
    assert f['paths'].iloc[0,0]==0


def test_missing_history_and_flat():
    s=sample(); assert forecast(s.iloc[-100:])['events'].empty
    with pytest.raises(ValueError): forecast(s.iloc[-10:])
    with pytest.raises(ValueError): forecast(s*0+1)
    with pytest.raises(ValueError): clean(pd.concat([s,s.iloc[-1:]]))
    with pytest.raises(ValueError): clean(s*float('nan'))


def test_turns_are_not_price_targets():
    cfg=Config(swing_radius=2,amplitude=1)
    assert swings([0,1,3,1,0,-2,0,1],cfg)==[(2,'top'),(5,'bottom')]


def test_walk_forward_reproducible():
    s=sample(); a=walk_forward(s,'2024-01-01'); b=walk_forward(s,'2024-01-01')
    pd.testing.assert_frame_equal(a,b)
    assert len(a)>0 and (a.hits<=a.forecasts).all() and (a.hits<=a.actual_turns).all()
    with pytest.raises(ValueError): walk_forward(s,'2024-01-01',stride=1)


def test_paths_scale_invariance():
    s=sample(); a=forecast(s); b=forecast(s*100)
    pd.testing.assert_frame_equal(a['paths'],b['paths'],atol=1e-9)


def test_integration_anchors():
    src=(Path(__file__).resolve().parents[1]/'market_dashboard.py').read_text(encoding='utf-8')
    compile(src,'market_dashboard.py','exec')
    assert src.count('ctpr.render(st, sp500_hist_df)')==1
    assert '"📊 赫斯特循環", "🔮 時間轉折雷達", "💀 AI 資金"' in src


def test_leg_does_not_require_breaking_previous_low():
    cfg=Config(swing_radius=2, amplitude=1, tolerance=0)
    p=[0,2,4,2,0,-2,0,2,4]
    a=[0,2,5,4,3,2,3,4,5]
    legs=score_legs(p,a,cfg)
    assert any(x['direction']=='down' and x['hit'] for x in legs)
    assert any(x['direction']=='up' and x['hit'] for x in legs)
    assert not any(x['hit'] for x in score_legs(p,[-v for v in p],cfg))


def test_panel_renders_with_synthetic_data():
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string("""
import streamlit as st
import pandas as pd
import numpy as np
from cycle_turning_radar import render
idx=pd.bdate_range('1928-01-01','2026-12-16')
rng=np.random.default_rng(42)
render(st,pd.Series(100*np.exp(np.cumsum(rng.normal(.0001,.008,len(idx)))),index=idx))
""").run(timeout=30)
    assert not app.exception
    assert any('時間轉折雷達' in h.value for h in app.header)
