from datetime import date
import pandas as pd
from cycle_turning_engine import Config
from cycle_turning_radar import alert_calendar, alert_status

def test_status_boundaries():
    a,b=date(2027,2,19),date(2027,2,25)
    assert alert_status(a,b,date(2027,2,11))=='尚未到期'
    assert alert_status(a,b,date(2027,2,12))=='即將進入'
    assert alert_status(a,b,a)=='觀察窗內'
    assert alert_status(a,b,b)=='觀察窗內'
    assert alert_status(a,b,date(2027,2,26))=='已過期'

def test_calendar_maps_engine_event_without_price():
    cfg=Config(horizon=22)
    f={'asof':pd.Timestamp('2026-12-16'),'events':pd.DataFrame([dict(offset=5,direction='top',votes=3,total=6)]),'paths':pd.DataFrame()}
    r=alert_calendar(f,cfg)
    assert len(r)==1
    assert r.iloc[0]['中心日']==date(2026,12,23)
    assert r.iloc[0]['起日']==date(2026,12,21)
    assert r.iloc[0]['迄日']==date(2026,12,25)
    assert '回檔' in r.iloc[0]['提醒']
    f['events']=f['events'].iloc[:0]
    assert alert_calendar(f,cfg).empty

def test_alert_first_ui():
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
    assert any('今日提醒' in x.value for x in app.subheader)
    assert any('未來事件日曆' in x.value for x in app.subheader)
    assert len(app.button)==0
