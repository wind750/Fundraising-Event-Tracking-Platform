"""Fixed V0.3 development evaluation; not untouched OOS."""
import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import pandas as pd
from seasonal_lib import fetch_long_term_index
from cycle_turning_engine import Config, clean, forecast, walk_forward

def main():
    out=Path("ctpr-report")
    out.mkdir(exist_ok=True)
    cutoff=pd.Timestamp("2026-12-16")
    raw=fetch_long_term_index("^GSPC")
    if not isinstance(raw,pd.Series) or raw.empty:
        raise RuntimeError("DATA COLLECTION FAILURE: no S&P 500 series")
    raw=raw.loc[pd.DatetimeIndex(raw.index).tz_localize(None).normalize()<=cutoff]
    s=clean(raw)
    if len(s)<10000 or s.index[0]>pd.Timestamp("1966-01-01") or s.index[-1]!=cutoff:
        raise RuntimeError(f"DATA COLLECTION FAILURE: insufficient coverage {len(s)} {s.index.min()} {s.index.max()}")
    gaps=(s.index[1:]-s.index[:-1]).days
    gap_table=pd.DataFrame({"previous":s.index[:-1],"next":s.index[1:],"calendar_days":gaps})
    flagged=gap_table.loc[gap_table.calendar_days>10]
    flagged.to_csv(out/"data-gaps.csv",index=False)
    # Federal Reserve History: March 15 was the first trading day after the extended closure.
    # https://www.federalreservehistory.org/essays/emergency-banking-act-of-1933
    known=(flagged.previous.eq(pd.Timestamp("1933-03-03")) &
           flagged.next.eq(pd.Timestamp("1933-03-15")))
    flagged=flagged.assign(verified_closure=known)
    flagged.to_csv(out/"data-gaps.csv",index=False)
    unknown=flagged.loc[~known]
    audit=dict(symbol="^GSPC",first=str(s.index[0].date()),last=str(s.index[-1].date()),
               observations=len(s),max_gap_calendar_days=int(gaps.max()),
               flagged_gaps=len(flagged),data_sha256=hashlib.sha256(s.to_csv(header=True).encode()).hexdigest(),
               status="DATA_COLLECTION_FAILURE" if len(unknown) else "coarse_gap_check_pass", verified_closures=int(known.sum()), unknown_gaps=len(unknown))
    (out/"data-audit.json").write_text(json.dumps(audit,indent=2),encoding="utf-8")
    print(json.dumps(audit,indent=2),flush=True)
    print(flagged.to_string(index=False),flush=True)
    if len(unknown):
        raise RuntimeError("DATA COLLECTION FAILURE: unverified gap exceeds 10 calendar days")
    cfg=Config()
    data=s.to_csv(header=True).encode()
    r=walk_forward(s,"2000-01-01",cfg=cfg,stride=65)
    if r.empty:
        raise RuntimeError("No evaluation blocks")
    r.to_csv(out/"blocks.csv",index=False)
    n=int(r.forecasts.sum()); h=int(r.hits.sum()); a=int(r.actual_turns.sum())
    legs=int(r.legs.sum()); lh=int(r.leg_hits.sum())
    f=forecast(s,cfg=cfg)
    f["events"].to_csv(out/"current-events.csv",index=False)
    f["candidates"].to_csv(out/"current-cycles.csv",index=False)
    f["paths"].to_csv(out/"current-paths.csv")
    def ratio(x,y): return x/y if y else None
    def finite(x): return float(x) if pd.notna(x) else None
    summary=dict(status="development_only",symbol="^GSPC",source="seasonal_lib.fetch_long_term_index",data_sha256=hashlib.sha256(data).hexdigest(),first=str(s.index[0].date()),last=str(s.index[-1].date()),observations=len(s),max_gap_calendar_days=int(gaps.max()),config=asdict(cfg),stride=65,start="2000-01-01",blocks=len(r),first_origin=str(r["asof"].iloc[0]),last_origin=str(r["asof"].iloc[-1]),alerts=n,hits=h,actual_turns=a,random_expected_hits=float(r.random_hits.sum()),precision=ratio(h,n),recall=ratio(h,a),false_alerts=n-h,missed_turns=a-h,legs=legs,leg_hits=lh,leg_hit_rate=ratio(lh,legs),direction_blocks=int(r.direction_hit.count()),direction_accuracy=finite(r.direction_hit.mean()),mean_path_corr=finite(r.path_corr.mean()),current_cycles=len(f["paths"].columns),current_events=len(f["events"]))
    report=json.dumps(summary,indent=2,allow_nan=False)
    (out/"summary.json").write_text(report,encoding="utf-8")
    print(report)
    print("CURRENT CANDIDATES")
    print(f["candidates"].to_string(index=False))
    print("CURRENT EVENTS (session offsets, not confirmed dates)")
    print(f["events"].to_string(index=False))

if __name__=="__main__":
    main()
