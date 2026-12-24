"""CTPR V0.4: time-alert-first presentation; unchanged V0.3 model."""
import pandas as pd
from cycle_turning_engine import forecast, Config, score_legs

LEAD_DAYS = 7


def direction_marker(direction):
    return {'up':'🔴','down':'🟢'}.get(direction,'⚪')


def reminder_marker(text):
    # Classify the candidate move, not the preceding trend.
    if text in ('留意上漲後轉弱／回檔','留意下跌／回檔'):
        return direction_marker('down')
    if text in ('留意下跌後轉強／反彈','留意上漲／反彈'):
        return direction_marker('up')
    return direction_marker(None)
COLUMNS = ['類型','起日','中心日','迄日','提醒','共振']

def alert_calendar(f, cfg):
    dates = pd.bdate_range(f['asof'], periods=cfg.horizon+1)
    rows=[]
    for e in f['events'].itertuples():
        rows.append({'類型':'轉折候選','起日':dates[max(0,e.offset-cfg.tolerance)].date(),
                     '中心日':dates[e.offset].date(),'迄日':dates[min(cfg.horizon,e.offset+cfg.tolerance)].date(),
                     '提醒':'留意上漲後轉弱／回檔' if e.direction=='top' else '留意下跌後轉強／反彈',
                     '共振':f'{e.votes}/{e.total}'})
    if len(f['paths'].columns)>=cfg.min_votes:
        for leg in score_legs(f['mean'],f['mean'],cfg):
            rows.append({'類型':'候選波段','起日':dates[leg['start']].date(),'中心日':None,
                         '迄日':dates[leg['end']].date(),'提醒':'留意上漲／反彈' if leg['direction']=='up' else '留意下跌／回檔',
                         '共振':'—'})
    return pd.DataFrame(rows,columns=COLUMNS).sort_values(['起日','類型'],kind='stable').reset_index(drop=True)

def alert_status(start,end,today,lead=LEAD_DAYS):
    days=(start-today).days
    if today>end: return '已過期'
    if days<=0: return '觀察窗內'
    if days<=lead: return '即將進入'
    return '尚未到期'

# User-supplied summary card, recorded Dec 15 / forecast Dec 16, 2026.
# Literal time descriptions are retained; vague dates are not converted to exact windows.
ALLEN_REFERENCE = (
    ('2026/12/10 ～ 12/15','短線回檔尋求支撐','留意回測支撐與止跌跡象。','down'),
    ('2026/12/17 前後','短線回測低點','留意震盪測試低點及反彈契機。','up'),
    ('2026/12/23 前後','聖誕節前波段反彈高點','留意反彈高點與漲勢轉弱。','down'),
    ('2027/01/07 前後','B 波反彈終點／波段高點','留意反彈結束及下一階段修正風險。','down'),
    ('2027/01 月中 ～ 03 月初','C 波深幅修正段','留意持續回檔及波段下跌風險。','down'),
    ('2027/03 月見底後','長線上漲情境','留意止跌確認後的轉強；圖卡未指定確切見底日期。','up'),
)

# User-supplied Nasdaq summary card (2/3), recorded Dec 22 / forecast Dec 23, 2026.
# Same rule: literal time descriptions only. kind=None -> neutral trigger, no direction.
ALLEN_NASDAQ_REFERENCE = (
    ('2026/12/14 ～ 12/16','關鍵轉折觸發｜雙行星逆順行轉換','土星結束逆行、木星開始逆行；搭配 97 交易日循環，圖卡稱吻合 7 月與去年 10 月急漲。',None),
    ('至 2027/01 月初','反彈窗口仍未結束','預期溫和走高，有機會再急拉一段洗掉空方；圖卡同時認為反彈力道漸近尾聲。','up'),
    ('2027/02 月底 ～ 03 月初','與標普同步回檔見低點','預期將跌破 12 月低點，與標普同步修正。','down'),
    ('2027 年底','長線回檔','雖有回檔，但圖卡認為仍非大熊市起點（60 年與 37 年循環對照）。','down'),
    ('2033 年附近','長線大空頭','圖卡預估真正大空頭在此附近才展開（60 年與 37 年循環對照）。','down'),
)

def render_reference_cards(st, items):
    for period,title,detail,kind in items:
        with st.container(border=True):
            st.markdown(f"**{direction_marker(kind)} {period}｜{title}**")
            st.write(detail)

def render_reference(st):
    st.subheader('📌 Allen 納斯達克 Nasdaq 劇本｜最新圖卡參考')
    st.caption('來源：使用者提供的 2026/12/22 錄製、12/23 預測摘要圖卡（2/3，科技股與週期專場）。日期保留原意，非本模型輸出，未獨立核對影片。')
    st.write('技術面特徵：反彈力道漸近尾聲。前 4 天強於標普，12/22 拉回卻比標普弱。')
    render_reference_cards(st, ALLEN_NASDAQ_REFERENCE)
    st.subheader('📌 Allen 日期劇本｜12/15 錄製版原始圖卡參考')
    st.caption('來源：使用者提供的 2026/12/15 錄製、12/16 預測摘要圖卡。下列日期保留原意，非本模型輸出，未獨立核對影片；省略價格目標及機率。')
    render_reference_cards(st, ALLEN_REFERENCE)
    st.caption('以上兩份圖卡皆為固定歷史版本，非即時 Allen 更新；「前後」「月中」「月初」「月底」「附近」「見底後」均不另造確切日期。')

def render_timeline(st, rows):
    st.subheader('📅 未來事件日曆｜模型候選行情劇本')
    if rows.empty:
        st.info('沒有符合模型條件的候選事件；空白期間不代表市場安全。')
        return
    for _,e in rows.iterrows():
        kind=reminder_marker(e['提醒'])
        with st.container(border=True):
            st.markdown(f"**{kind} {e['起日']} ～ {e['迄日']}｜{e['提醒']}**")
            if pd.notna(e['中心日']):
                st.write(f"候選轉折中心日：{e['中心日']}｜共振 {e['共振']}（非機率）")
            else:
                st.write('候選波段期間；留意市場是否出現上述方向，非確定轉折。')
            st.caption(f"{e['類型']}｜{e['狀態']}｜距起日 {e['距起日（日曆天）']} 個日曆天")
    st.caption('按估計起日排序；轉折時間窗與候選波段可重疊，並非兩個獨立訊號。')

def render(st, close):
    st.header('🔮 時間轉折雷達｜時間提醒')
    st.caption('Allen 公開方法啟發的獨立近似模型；不是原版 HRF。以日期及候選市場現象為主，不預測點位。')
    st.caption('🔴 上漲／反彈／轉強　🟢 下跌／回檔／轉弱｜日期以工作日估算，未扣除交易所休市日。')
    if not isinstance(close,pd.Series) or close.empty:
        st.info('缺少標普日線資料，暫不產生模型提醒。'); render_reference(st); return
    today=pd.Timestamp.now(tz='America/New_York').date()
    cutoff=pd.Timestamp(today)-pd.Timedelta(days=1)
    cfg=Config(horizon=st.selectbox('觀察範圍（交易日）',[22,44,65],index=2,key='ctpr_horizon'))
    try:
        f=forecast(close,asof=cutoff,cfg=cfg)
    except ValueError as exc:
        st.info(f'資料不足或不合規：{exc}'); render_reference(st); return
    st.caption(f'最後完整日線：{f["asof"].date()}｜狀態基準：美東日期 {today}｜提前 {LEAD_DAYS} 個日曆天提示')
    rows=alert_calendar(f,cfg)
    rows['狀態']=[alert_status(a,b,today) for a,b in zip(rows['起日'],rows['迄日'])]
    rows['距起日（日曆天）']=[max(0,(a-today).days) for a in rows['起日']]
    live=rows.loc[rows['狀態']!='已過期']
    active=live.loc[live['狀態']=='觀察窗內']
    near=live.loc[live['狀態']=='即將進入']
    st.subheader('📣 今日提醒')
    if not active.empty:
        st.markdown('**目前位於候選觀察窗：** '+'；'.join(f'{reminder_marker(x)} {x}' for x in active['提醒'].unique()))
    elif not near.empty:
        st.markdown('**即將進入候選觀察窗：** '+'；'.join(f'{reminder_marker(x)} {x}' for x in near['提醒'].unique()))
    else:
        st.info('目前無進入或即將進入的候選觀察窗；不代表市場安全。')
    future=live.loc[live['起日']>today]
    st.subheader('⏳ 下一個時間提醒')
    if future.empty:
        st.info('本次推演沒有下一個候選時間窗。')
    else:
        e=future.iloc[0]
        st.metric('距下一觀察窗（日曆天）',int(e['距起日（日曆天）']))
        st.markdown(f"**{reminder_marker(e['提醒'])} {e['起日']} ～ {e['迄日']}｜{e['提醒']}**")
        if pd.notna(e['中心日']): st.caption(f"候選中心日：{e['中心日']}；共振 {e['共振']}（非機率）")
    render_timeline(st, live)
    render_reference(st)
    st.caption('提醒於頁面載入或重新整理時更新；不發送 LINE、Email 或背景推播。每日重算的候選日期可變動，不是固定預告。')
    with st.expander('歷史波形與週期依據（輔助參考）',expanded=False):
        if f['paths'].empty: st.info('無合格歷史波形。')
        else:
            dates=pd.bdate_range(f['asof'],periods=cfg.horizon+1)
            chart=f['paths'].copy(); chart['等權綜合']=f['mean']; chart.index=dates
            st.line_chart(chart)
            st.caption('標準化歷史波形，非價格或報酬率預測。')
            st.dataframe(f['candidates'],hide_index=True)
    with st.expander('已結案的歷史研究證據',expanded=False):
        st.write('V0.3：104 個前推區間；101 次轉折提醒、28 次命中（27.72%）；隨機期望 29.88 次（29.58%）。未建立預測優勢。保留原始研究結果，不重新最佳化。')
        st.markdown('[原始研究報告](https://github.com/wind750/Fundraising-Event-Tracking-Platform/actions/runs/50011874698)')
