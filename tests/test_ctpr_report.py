import json
import numpy as np
import pandas as pd
from research.ctpr import evaluate

def test_full_report(monkeypatch,tmp_path):
    idx=pd.bdate_range("1928-01-11","2026-12-16")
    rng=np.random.default_rng(12)
    close=pd.Series(100*np.exp(np.cumsum(rng.normal(0,.01,len(idx)))),index=idx)
    monkeypatch.setattr(evaluate,"fetch_long_term_index",lambda symbol:close)
    monkeypatch.chdir(tmp_path)
    evaluate.main()
    result=json.loads((tmp_path/"ctpr-report"/"summary.json").read_text())
    assert result["blocks"]>0
    assert result["status"]=="development_only"
    assert result["first_origin"]<=result["last_origin"]
    assert result["hits"]<=result["alerts"]
