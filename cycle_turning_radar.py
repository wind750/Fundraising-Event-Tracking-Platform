"""Experimental Streamlit panel. Data is supplied by the existing dashboard."""
import pandas as pd
from cycle_turning_engine import forecast, walk_forward, Config, score_legs


def render(st, close):
    st.header('🔮 時間轉折雷達｜研究版')
    st.caption('Allen 公開方法啟發的獨立近似模型；不是原版 HRF。只研究方向及時間，不預測點位。')
    st.warning('尚未取得獨立樣本外證據。共振票數不代表成功機率；日期以工作日估算，未扣除交易所休市日。')
    if not isinstance(close,pd.Series) or close.empty:
        st.info('缺少標普日線資料，暫不產生預測。'); return
    cutoff=pd.Timestamp.now(tz='America/New_York').tz_localize(None).normalize()-pd.Timedelta(days=1)
    cfg=Config(horizon=st.selectbox('推演交易日數', [22,44,65], index=2,key='ctpr_horizon'))
    try:
        f=forecast(close,asof=cutoff,cfg=cfg)
    except ValueError as exc:
        st.info(f'資料不足或不合規：{exc}'); return
    st.caption(f'最後使用完整日線：{f["asof"].date()}；近20日標準化報酬：{f["trend_20"]:.2f}')
    if f['paths'].empty:
        st.info('無合格歷史波形；不強制輸出轉折。')
    else:
        dates=pd.bdate_range(f['asof'],periods=cfg.horizon+1)
        chart=f['paths'].copy(); chart['等權綜合']=f['mean']; chart.index=dates
        st.line_chart(chart)
        st.caption('縱軸：各歷史波形的累積對數報酬 / 該波形日報酬標準差。不是指數點數。')
        st.dataframe(f['candidates'],hide_index=True)
        if len(f['paths'].columns)>=cfg.min_votes:
            legs=score_legs(f['mean'],f['mean'],cfg)
            st.subheader('候選波段路徑（非價格預測）')
            st.dataframe([{'估計起日':dates[x['start']].date(), '估計迄日':dates[x['end']].date(), '方向':'上漲／反彈' if x['direction']=='up' else '下跌／回檔'} for x in legs],hide_index=True)
        e=f['events'].copy()
        if e.empty:
            st.info('沒有符合最低票數的轉折時間窗。')
        else:
            e['估計中心日']=[dates[i].date() for i in e.offset]
            e['估計起日']=[dates[max(0,i-cfg.tolerance)].date() for i in e.offset]
            e['估計迄日']=[dates[min(cfg.horizon,i+cfg.tolerance)].date() for i in e.offset]
            e['候選現象']=e.direction.map({'top':'上漲後轉弱／回檔觀察','bottom':'下跌後轉強／反彈觀察'})
            st.dataframe(e[['估計起日','估計中心日','估計迄日','候選現象','votes','total','cycles']],hide_index=True)
    st.subheader('歷史前推｜開發證據')
    if st.button('執行歷史前推（2000年起）',key='ctpr_validate'):
        try:
            hist=close.loc[pd.to_datetime(close.index).tz_localize(None).normalize()<=cutoff]
            r=walk_forward(hist,'2000-01-01',cfg=cfg,stride=cfg.horizon)
            if r.empty: st.info('無可評估區間'); return
            n=int(r.forecasts.sum()); actual=int(r.actual_turns.sum()); hit=int(r.hits.sum())
            st.write({'區間數':len(r),'預警數':n,'命中數':hit,'實際轉折數':actual,'隨機日期期望命中':float(r.random_hits.sum()),'預警命中率':hit/n if n else None,'捕捉率':hit/actual if actual else None,'波段命中率':float(r.leg_hits.sum()/r.legs.sum()) if r.legs.sum() else None,'區間方向命中率':float(r.direction_hit.mean()),'平均路徑相關':float(r.path_corr.mean())})
            st.dataframe(r,hide_index=True)
        except ValueError as exc: st.info(str(exc))
