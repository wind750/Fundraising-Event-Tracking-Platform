# 金融戰情室｜Codex 工程交接
交接日期：2026-12-17（台灣）｜CTPR V0.4.1（UI 版本稱呼）
用途：接續現有金融戰情室工程；不重開已結案的 Allen 回測。

## 1. Canonical source / 版本
- Repo: https://github.com/wind750/Fundraising-Event-Tracking-Platform
- 正式分支 main：7ec9504022c3ae008893b57d7c482d55aeb68501（交接時實際查核）
- Streamlit 入口 market_dashboard.py；既有部署綁定 main（先前使用者畫面已確認 V0.4 上線，V0.4.1 畫面尚未取得複驗）。
- PR #1：V0.3 初始雷達與 CI，merge b10d443；#2：V0.4 提醒優先，merge 1bea514；#3：移除主畫面警示橫幅、紅漲綠跌，merge 7ec9504。
- main CI 已完成 SUCCESS：124 passed, 6 warnings in 9.02s。
  https://github.com/wind750/Fundraising-Event-Tracking-Platform/actions/runs/50017394056
- 不把本交接文件所在分支當作正式部署分支。

## 2. 已完成及使用者要求
- 新增「🔮 時間轉折雷達」於赫斯特循環之後、AI 資金之前，其他 Tab 不改動。
- 目標是市場日期區間與行情演變順序提醒：回檔、反彈、候選高低點、轉強轉弱，而不是報酬率、精準價格或買賣訊號。
- 主畫面依序為今日提醒、下一個提醒／倒數、未來事件日期圖卡、Allen 原始圖卡參考。歷史波形和研究證據預設收合；歷史回測按鈕已移除。
- 台灣紅漲綠跌：🔴 上漲／反彈／轉強；🟢 下跌／回檔／轉弱；⚪ 中性。高點候選按後續轉弱著色，低點候選按後續轉強著色。
- 已從主畫面移除黃色歷史命中率警示橫幅，數值及「未建立預測優勢」保留於收合研究證據；日期估算限制保留於 caption。
- Allen 參考為 2026/12/15 錄製、12/16 預測的使用者摘要圖卡，固定歷史版本，非模型輸出、非自動同步影片。日期：12/10～15 回檔、12/17 前後回測低點、12/23 前後反彈高點、2027/01/07 前後 B 波終點、1 月中～3 月初 C 波修正、3 月見底後轉強。保留模糊日期，不自行精確化。
- Allen 回測與參數研究已由使用者指示結案。除非重新明確授權，不重跑市場研究、不最佳化、不更改模型參數。

## 3. 架構與資料
- market_dashboard.py：import cycle_turning_radar as ctpr；sp500_hist_df = fetch_long_term_index("^GSPC")；with t_ctpr: ctpr.render(st, sp500_hist_df)。
- 既有 Yahoo Finance 長期日線下載，Streamlit 24h 快取，不另建資料庫；seasonal_lib.fetch_long_term_index 為無頭研究下載口徑。
- cycle_turning_engine.py：V0.3 凍結核心。Config lookback=60、horizon=65、min_corr=.35、min_votes=3、swing_radius=3、amplitude=1、tolerance=2；54/147週與7/22/34/37/60/88年候選，正反向波形、等權合成。這是近似模型，不是 Allen 專有 HRF。
- cycle_turning_radar.py：render、alert_calendar、alert_status、render_timeline、render_reference、direction_marker、reminder_marker；22/44/65 工作日推演，提前7日曆天，美東日期基準，排除當天日線保守處理。
- 頁面載入／重新整理時計算，候選日期會變動；沒有固定預報快照、背景推播、LINE/Email；工作日日期尚未扣除交易所休市。不可宣稱這些已完成。
- research/ctpr/evaluate.py、EVALUATION.md、README.md：已結案研究；.github/workflows/ctpr-research.yml 僅舊 feature/financial-dashboard-ci 相關路徑 push 或手動觸發，不需觸發。
- tests/test_cycle_turning.py、tests/test_ctpr_report.py、tests/test_ctpr_alert_ui.py：核心、報告、介面及配色；後者8項測試。

## 4. 研究結案紀錄（不要重新最佳化）
- 1928-01-11～2026-12-16，24,851筆；初步資料缺口檢查通過，非逐日交易所日曆審計。1933-03-03～03-15 特殊休市例外。
- Data SHA256: 2e3b799d4e8a45392db255adaa6acb2adfa8a18e2199d7edef5d5a5cb95ff1b6
- 2000年起104個非重疊65日結果區間；101次提醒、28命中（27.72%），隨機期望29.88次（29.58%）；實際轉折756，捕捉率3.70%；229波段、112命中（48.91%）；65日方向55.34%，平均路徑相關0.0734。
- 研究執行 PASS；預測優勢未建立；無獨立 OOS。僅測近似模型，不代表 Allen 本人方法無效。
- 原始報告：https://github.com/wind750/Fundraising-Event-Tracking-Platform/actions/runs/50011874698
- Artifact：https://github.com/wind750/Fundraising-Event-Tracking-Platform/actions/runs/50011874698/artifacts/17094713867

## 5. 交接後唯一未完成的驗收
- V0.4.1 正式 main 源碼確認已移除橫幅且配色正確；main CI 124/124 PASS。
- 正式 Streamlit 實際載入 V0.4.1 畫面尚未有新截圖確認。重新整理後確認黃色橫幅消失、日期卡紅漲綠跌、其他 Tab 正常顯示。未實際驗證前不可宣稱整站 UI PASS。
- 6 項既有測試警告未在本次改版處理，屬非阻塞項。完整主程式瀏覽器渲染不同於 AppTest 或健康端點測試。
- 無其他開發需求排隊；等待新的明確任務，不自動發起研究或改版。

## 6. 未來工程交付規則
- 先核對 main 最新 SHA、需求範圍及既有程式；小範圍修改，保留其他模組與資料口徑。
- feature 分支修改、測試、GitHub Actions 完整驗收後再 PR 合併 main。主分支重驗、Streamlit 畫面驗收分開回報。
- 本專案 CI：.github/workflows/python-tests.yml；Python 3.11；python -m pip install -r requirements.txt pytest altair；python -m compileall -q .；python -m pytest -q tests；streamlit run market_dashboard.py。
- 健康端點僅證明服務啟動；AppTest 是獨立介面測試，不等於正式環境全部分頁正常。若失敗，先查 Log 再最小修復。
- 使用者希望一次完成可執行的工程步驟，不需要逐項要求「繼續」。如遇工具或部署限制，明確列出已完成與未完成，絕不把 feature push 稱為正式部署。
- 使用繁體中文。新功能須按使用者需求，不擅自延伸至交易建議或研究最佳化。
