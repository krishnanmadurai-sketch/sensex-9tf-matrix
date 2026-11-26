import time
import yfinance as yf
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="BSE SENSEX 9-TF Cloud Matrix")

TICKER = "^BSESN"

THRESHOLDS = {
    "1m": 35.0, "5m": 50.0, "15m": 75.0,
    "1H": 110.0, "4H": 160.0, "1D": 250.0,
    "1W": 400.0, "1M": 650.0, "2M": 900.0,
}

CACHE = {"data": None, "ts": 0}

def calc_pivots(h: float, l: float, c: float, live_price: float, tf: str):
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
    return df.dropna() if df is not None and not df.empty else None

@app.get("/api/levels")
def get_levels():
    now = time.time()
    if CACHE["data"] and (now - CACHE["ts"]) < 15:
        return CACHE["data"]

    try:
        df_1m = fetch_df("2d", "1m")
        df_5m = fetch_df("5d", "5m")
        df_15m = fetch_df("5d", "15m")
        df_1h = fetch_df("1mo", "1h")
        df_1d = fetch_df("1mo", "1d")
        df_1w = fetch_df("3mo", "1wk")
        df_1mo = fetch_df("1y", "1mo")

        if df_1m is None and df_1d is None:
            return {"error": "Unable to fetch ^BSESN data from Yahoo Finance."}

        # Latest available price from 1m bar (or daily bar if market closed)
        src_price = df_1m if df_1m is not None else df_1d
        live_price = round(float(src_price["Close"].iloc[-1]), 2)

        results = []

        # Single closed bar timeframes (iloc[-2] = last completed bar)
        single_tfs = [
            ("1m", df_1m),
            ("5m", df_5m),
            ("15m", df_15m),
            ("1H", df_1h),
        ]
        for label, df in single_tfs:
            if df is not None and len(df) >= 2:
                bar = df.iloc[-2]
                results.append(calc_pivots(float(bar["High"]), float(bar["Low"]), float(bar["Close"]), live_price, label))

        # 4H aggregated from last 4 closed 1H bars (iloc[-5:-1])
        if df_1h is not None and len(df_1h) >= 5:
            closed_4h = df_1h.iloc[-5:-1]
            h_4h = float(closed_4h["High"].max())
            l_4h = float(closed_4h["Low"].min())
            c_4h = float(closed_4h["Close"].iloc[-1])
            results.append(calc_pivots(h_4h, l_4h, c_4h, live_price, "4H"))

        # 1D, 1W, 1M single closed bars
        for label, df in [("1D", df_1d), ("1W", df_1w), ("1M", df_1mo)]:
            if df is not None and len(df) >= 2:
                bar = df.iloc[-2]
                results.append(calc_pivots(float(bar["High"]), float(bar["Low"]), float(bar["Close"]), live_price, label))

        # 2M aggregated from last 2 closed 1M bars (iloc[-3:-1])
        if df_1mo is not None and len(df_1mo) >= 3:
            closed_2m = df_1mo.iloc[-3:-1]
            h_2m = float(closed_2m["High"].max())
            l_2m = float(closed_2m["Low"].min())
            c_2m = float(closed_2m["Close"].iloc[-1])
            results.append(calc_pivots(h_2m, l_2m, c_2m, live_price, "2M"))

        payload = {"symbol": "BSE SENSEX (^BSESN)", "mid": live_price, "timeframes": results}
        CACHE["data"] = payload
        CACHE["ts"] = now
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
  .price { font-size:24px; font-weight:700; color:#38bdf8; }
  .wrap { overflow-x:auto; border-radius:10px; }
  table { width:100%; border-collapse:collapse; background:#111827; min-width:720px; }
  th, td { padding:10px 12px; text-align:right; border-bottom:1px solid #1f2937; font-variant-numeric:tabular-nums; font-size:14px; }
  th { background:#1e293b; color:#94a3b8; font-size:11px; text-transform:uppercase; }
  td:first-child, th:first-child { text-align:left; font-weight:700; position:sticky; left:0; background:#111827; }
  td:last-child, th:last-child { text-align:left; }
  .r-col { color:#f87171; } .s-col { color:#34d399; } .eq-col { color:#60a5fa; font-weight:700; }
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
      <div style="font-size:11px;color:#94a3b8;">BSE SENSEX 9-TIMEFRAME CLOUD MATRIX</div>
      <div class="price" id="livePrice">Loading...</div>
    </div>
    <div style="color:#94a3b8;font-size:12px;">15s Refresh</div>
  </div>
  <div class="wrap">
    <table>
      <thead>
        <tr>
          <th>TF</th><th>S3</th><th>S2</th><th>S1</th><th>EQ (P)</th><th>R1</th><th>R2</th><th>R3</th><th>Status</th>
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
    document.getElementById('livePrice').innerText = `${data.symbol}: ${fmt(data.mid)}`;
    document.getElementById('matrixBody').innerHTML = data.timeframes.map(row => {
      const L = row.levels;
      const cell = (k, cls) => `<td class="${cls} ${row.is_active && row.closest===k ? 'active-cell' : ''}">${fmt(L[k])}</td>`;
      const bCls = row.is_active ? 'badge-active' : (row.bias==='BULLISH' ? 'badge-bull' : 'badge-bear');
      return `<tr>
        <td>${row.tf}</td>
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
