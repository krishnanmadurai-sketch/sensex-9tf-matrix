import time
from datetime import datetime
import pytz
import yfinance as yf
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="BSE SENSEX 9-TF Cloud Matrix")

TICKER = "^BSESN"
IST = pytz.timezone("Asia/Kolkata")

THRESHOLDS = {
    "1m": 35.0, "5m": 50.0, "15m": 75.0,
    "1H": 110.0, "4H": 160.0, "1D": 250.0,
    "1W": 400.0, "1M": 650.0, "2M": 900.0,
}

CACHE = {"data": None, "ts": 0}

def calc_pivots(h: float, l: float, c: float, live_price: float, tf: str, period_label: str):
    p = (h + l + c) / 3.0
    r1 = (2.0 * p) - l
    r2 = p + (h - l)
    r3 = h + 2.0 * (p - l)
    s1 = (2.0 * p) - h
    s2 = p - (h - l)
    s3 = l - 2.0 * (h - p)

    levels = {
        "R3": round(r3, 2), "R2": round(r2, 2), "R1": round(r1, 2),
        "EQ": round(p, 2),
        "S1": round(s1, 2), "S2": round(s2, 2), "S3": round(s3, 2),
    }

    closest = min(levels, key=lambda k: abs(live_price - levels[k]))
    dist = round(live_price - levels[closest], 2)
    is_active = abs(dist) <= THRESHOLDS[tf]

    if is_active:
        if closest.startswith("R"):
            status = f"ACTIVE RESISTANCE ({closest} @ {levels[closest]:,.2f})"
        elif closest.startswith("S"):
            status = f"ACTIVE SUPPORT ({closest} @ {levels[closest]:,.2f})"
        else:
            status = f"AT EQUILIBRIUM ({levels['EQ']:,.2f})"
    else:
        status = f"BULLISH (> EQ {levels['EQ']:,.2f})" if live_price > p else f"BEARISH (< EQ {levels['EQ']:,.2f})"

    return {
        "tf": tf,
        "period": period_label,
        "hlc": f"H:{h:,.2f} | L:{l:,.2f} | C:{c:,.2f}",
        "levels": levels,
        "closest": closest,
        "is_active": is_active,
        "status": status,
        "bias": "BULLISH" if live_price >= p else "BEARISH",
    }

def fetch_df(period: str, interval: str):
    df = yf.download(
        tickers=TICKER,
        period=period,
        interval=interval,
        progress=False,
        multi_level_index=False,
    )
    if df is None or df.empty:
        return None
    df = df.dropna()
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert(IST)
    else:
        df.index = df.index.tz_convert(IST)
    return df

def is_market_open(now_ist: datetime) -> bool:
    if now_ist.weekday() >= 5:  # Saturday (5) or Sunday (6)
        return False
    mins = now_ist.hour * 60 + now_ist.minute
    return (9 * 60 + 15) <= mins <= (15 * 60 + 30)

@app.get("/api/levels")
def get_levels():
    now_ts = time.time()
    if CACHE["data"] and (now_ts - CACHE["ts"]) < 15:
        return CACHE["data"]

    now_ist = datetime.now(IST)
    market_live = is_market_open(now_ist)

    try:
        df_1m = fetch_df("5d", "1m")
        df_5m = fetch_df("5d", "5m")
        df_15m = fetch_df("5d", "15m")
        df_1h = fetch_df("1mo", "1h")
        df_1d = fetch_df("1mo", "1d")
        df_1w = fetch_df("3mo", "1wk")
        df_1mo = fetch_df("1y", "1mo")

        if df_1d is None:
            return {"error": "Unable to fetch ^BSESN data from Yahoo Finance."}

        src_price = df_1m if (df_1m is not None and len(df_1m) > 0) else df_1d
        live_price = round(float(src_price["Close"].iloc[-1]), 2)

        results = []

        # When market is open, iloc[-1] is forming -> use iloc[-2].
        # When market is closed, iloc[-1] is the final closed bar -> use iloc[-1].
        idx = -2 if market_live else -1

        for label, df, fmt_str in [
            ("1m",  df_1m,  "%d %b %H:%M"),
            ("5m",  df_5m,  "%d %b %H:%M"),
            ("15m", df_15m, "%d %b %H:%M"),
            ("1H",  df_1h,  "%d %b %H:%M"),
        ]:
            if df is not None and len(df) >= abs(idx):
                bar = df.iloc[idx]
                ts_lbl = df.index[idx].strftime(fmt_str)
                results.append(calc_pivots(float(bar["High"]), float(bar["Low"]), float(bar["Close"]), live_price, label, ts_lbl))

        # 4H: Group completed 1H bars by trading day (first 4 hours: 9:15-13:15, or last completed session)
        if df_1h is not None and len(df_1h) >= 4:
            completed_1h = df_1h.iloc[:-1] if market_live else df_1h
            last_session_date = completed_1h.index[-1].date()
            session_bars = completed_1h[completed_1h.index.date == last_session_date]
            # Use first 4 hourly bars of session if >=4 exist, else last 4 completed hourly bars
            bars_4h = session_bars.iloc[:4] if len(session_bars) >= 4 else completed_1h.iloc[-4:]
            h_4h = float(bars_4h["High"].max())
            l_4h = float(bars_4h["Low"].min())
            c_4h = float(bars_4h["Close"].iloc[-1])
            ts_4h = f"{bars_4h.index[0].strftime('%d %b %H:%M')}-{bars_4h.index[-1].strftime('%H:%M')}"
            results.append(calc_pivots(h_4h, l_4h, c_4h, live_price, "4H", ts_4h))

        # 1D: If today's date matches last bar and market is live, use iloc[-2]; otherwise iloc[-1]
        if df_1d is not None and len(df_1d) >= 2:
            d_idx = -2 if (market_live and df_1d.index[-1].date() == now_ist.date()) else -1
            bar = df_1d.iloc[d_idx]
            results.append(calc_pivots(float(bar["High"]), float(bar["Low"]), float(bar["Close"]), live_price, "1D", df_1d.index[d_idx].strftime("%d %b %Y")))

        # 1W: If current week is still active (Mon-Fri before 15:30 Fri), use iloc[-2]; else iloc[-1]
        if df_1w is not None and len(df_1w) >= 2:
            same_week = df_1w.index[-1].isocalendar()[:2] == now_ist.isocalendar()[:2]
            w_idx = -2 if (same_week and (now_ist.weekday() < 4 or market_live)) else -1
            bar = df_1w.iloc[w_idx]
            results.append(calc_pivots(float(bar["High"]), float(bar["Low"]), float(bar["Close"]), live_price, "1W", f"Wk of {df_1w.index[w_idx].strftime('%d %b')}"))

        # 1M & 2M: Exclude current calendar month if it matches now_ist (year, month)
        if df_1mo is not None and len(df_1mo) >= 3:
            last_bar_dt = df_1mo.index[-1]
            curr_month_in_df = (last_bar_dt.year == now_ist.year and last_bar_dt.month == now_ist.month)
            closed_months = df_1mo.iloc[:-1] if curr_month_in_df else df_1mo

            # 1M (Last completed month)
            m1_bar = closed_months.iloc[-1]
            results.append(calc_pivots(
                float(m1_bar["High"]), float(m1_bar["Low"]), float(m1_bar["Close"]),
                live_price, "1M", closed_months.index[-1].strftime("%b %Y")
            ))

            # 2M (Last 2 completed months combined)
            m2_bars = closed_months.iloc[-2:]
            h_2m = float(m2_bars["High"].max())
            l_2m = float(m2_bars["Low"].min())
            c_2m = float(m2_bars["Close"].iloc[-1])
            lbl_2m = f"{m2_bars.index[0].strftime('%b')}-{m2_bars.index[1].strftime('%b %Y')}"
            results.append(calc_pivots(h_2m, l_2m, c_2m, live_price, "2M", lbl_2m))

        payload = {
            "symbol": "BSE SENSEX (^BSESN)",
            "mid": live_price,
            "market_status": "LIVE MARKET" if market_live else "MARKET CLOSED",
            "timeframes": results,
        }
        CACHE["data"] = payload
        CACHE["ts"] = now_ts
        return payload
    except Exception as e:
        return {"error": f"Server error: {str(e)}"}

@app.get("/", response_class=HTMLResponse)
def dashboard():
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SENSEX 9-TF Cloud Matrix</title>
<style>
  body { background:#0b0f19; color:#e2e8f0; font-family:system-ui,sans-serif; margin:0; padding:14px; }
  .header { display:flex; justify-content:space-between; align-items:center; background:#111827; padding:14px 18px; border-radius:10px; border:1px solid #1f2937; margin-bottom:14px; }
  .price { font-size:22px; font-weight:700; color:#38bdf8; }
  .wrap { overflow-x:auto; border-radius:10px; }
  table { width:100%; border-collapse:collapse; background:#111827; min-width:860px; }
  th, td { padding:10px 12px; text-align:right; border-bottom:1px solid #1f2937; font-variant-numeric:tabular-nums; font-size:13px; }
  th { background:#1e293b; color:#94a3b8; font-size:11px; text-transform:uppercase; }
  td:first-child, th:first-child { text-align:left; font-weight:700; position:sticky; left:0; background:#111827; }
  td:nth-child(2), th:nth-child(2), td:last-child, th:last-child { text-align:left; }
  .r-col { color:#f87171; } .s-col { color:#34d399; } .eq-col { color:#60a5fa; font-weight:700; }
  .hlc-col { color:#94a3b8; font-size:11px; white-space:nowrap; }
  .active-cell { background:rgba(56,189,248,0.22); border:1px solid #38bdf8; border-radius:4px; font-weight:700; }
  .badge { padding:4px 8px; border-radius:6px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block; }
  .badge-active { background:#0c4a6e; color:#bae6fd; border:1px solid #0284c7; }
  .badge-bull { background:#064e3b; color:#6ee7b7; }
  .badge-bear { background:#7f1d1d; color:#fca5a5; }
</style>
</head>
<body>
  <div class="header">
    <div>
      <div style="font-size:11px;color:#94a3b8;" id="mktStatus">BSE SENSEX 9-TIMEFRAME MATRIX</div>
      <div class="price" id="livePrice">Loading...</div>
    </div>
    <div style="color:#94a3b8;font-size:12px;">15s Refresh</div>
  </div>
  <div class="wrap">
    <table>
      <thead>
        <tr>
          <th>TF</th><th>Source Candle</th><th>S3</th><th>S2</th><th>S1</th><th>EQ (P)</th><th>R1</th><th>R2</th><th>R3</th><th>Status</th>
        </tr>
      </thead>
      <tbody id="matrixBody"></tbody>
    </table>
  </div>
<script>
const fmt = n => n.toLocaleString('en-IN', {minimumFractionDigits:2, maximumFractionDigits:2});
async function refresh() {
  try {
    const res = await fetch('/api/levels');
    const data = await res.json();
    if (data.error) { document.getElementById('livePrice').innerText = data.error; return; }
    document.getElementById('mktStatus').innerText = `BSE SENSEX 9-TF MATRIX • ${data.market_status}`;
    document.getElementById('livePrice').innerText = `${data.symbol}: ${fmt(data.mid)}`;
    document.getElementById('matrixBody').innerHTML = data.timeframes.map(row => {
      const L = row.levels;
      const cell = (k, cls) => `<td class="${cls} ${row.is_active && row.closest===k ? 'active-cell' : ''}">${fmt(L[k])}</td>`;
      const bCls = row.is_active ? 'badge-active' : (row.bias==='BULLISH' ? 'badge-bull' : 'badge-bear');
      return `<tr>
        <td>${row.tf}</td>
        <td><div>${row.period}</div><div class="hlc-col">${row.hlc}</div></td>
        ${cell('S3','s-col')}${cell('S2','s-col')}${cell('S1','s-col')}
        ${cell('EQ','eq-col')}
        ${cell('R1','r-col')}${cell('R2','r-col')}${cell('R3','r-col')}
        <td><span class="badge ${bCls}">${row.status}</span></td>
      </tr>`;
    }).join('');
  } catch (e) { console.error(e); }
}
refresh();
setInterval(refresh, 15000);
</script>
</body>
</html>"""
