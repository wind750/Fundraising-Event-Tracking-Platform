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


def test_reference_dates_are_separate_and_literal():
    from cycle_turning_radar import ALLEN_REFERENCE
    assert [x[0] for x in ALLEN_REFERENCE]==[
        '2026/12/10 ～ 12/15','2026/12/17 前後','2026/12/23 前後',
        '2027/01/07 前後','2027/01 月中 ～ 03 月初','2027/03 月見底後']

def test_nasdaq_reference_is_literal_and_shown_before_older_card():
    from cycle_turning_radar import ALLEN_NASDAQ_REFERENCE
    assert [(x[0],x[3]) for x in ALLEN_NASDAQ_REFERENCE]==[
        ('2026/12/14 ～ 12/16',None),('至 2027/01 月初','up'),
        ('2027/02 月底 ～ 03 月初','down'),('2027 年底','down'),('2033 年附近','down')]
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string("""
import streamlit as st
from cycle_turning_radar import render_reference
render_reference(st)
""").run(timeout=30)
    assert not app.exception
    heads=[x.value for x in app.subheader]
    assert 'Nasdaq' in heads[0] and '12/15 錄製' in heads[1]
    text=[x.value for x in app.markdown]
    assert any('⚪ 2026/12/14' in x for x in text)
    assert any('🔴 至 2027/01 月初' in x for x in text)
    assert any('🟢 2027/02 月底' in x for x in text)

def test_reference_visible_when_model_data_unavailable():
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string("""
import streamlit as st
import pandas as pd
from cycle_turning_radar import render
render(st,pd.Series(dtype=float))
""").run(timeout=30)
    assert not app.exception
    assert any('原始圖卡參考' in x.value for x in app.subheader)
    assert any('2027/01/07 前後' in x.value for x in app.markdown)

def test_timeline_card_displays_window_and_center():
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string("""
import streamlit as st
import pandas as pd
from datetime import date
from cycle_turning_radar import render_timeline
render_timeline(st,pd.DataFrame([{'類型':'轉折候選','起日':date(2027,2,19),'中心日':date(2027,2,23),'迄日':date(2027,2,25),'提醒':'留意上漲後轉弱／回檔','共振':'3/6','狀態':'尚未到期','距起日（日曆天）':64}]))
""").run(timeout=30)
    assert not app.exception
    assert any('2027-02-19 ～ 2027-02-25' in x.value for x in app.markdown)
    assert any('2027-02-23' in x.value for x in app.markdown)


def test_taiwan_direction_markers():
    from cycle_turning_radar import direction_marker, reminder_marker
    assert direction_marker('up')=='🔴'
    assert direction_marker('down')=='🟢'
    assert reminder_marker('留意上漲後轉弱／回檔')=='🟢'
    assert reminder_marker('留意下跌／回檔')=='🟢'
    assert reminder_marker('留意下跌後轉強／反彈')=='🔴'
    assert reminder_marker('留意上漲／反彈')=='🔴'
    assert reminder_marker('其他')=='⚪'

def test_reference_colors_and_no_research_banner():
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string("""
import streamlit as st
import pandas as pd
from cycle_turning_radar import render
render(st,pd.Series(dtype=float))
""").run(timeout=30)
    assert not app.exception
    assert not any('歷史轉折命中率' in x.value for x in app.warning)
    assert any('🟢 2026/12/10' in x.value for x in app.markdown)
    assert any('🔴 2026/12/17' in x.value for x in app.markdown)
