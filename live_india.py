"""
ADS-B Live Indian Airspace Security Monitor
Run:  python live_india.py
Open: http://localhost:8080

Uses OpenSky Network free API — no token needed, no extra installs.
All maps use Plotly scattergeo (no Mapbox token required).
"""

import json, time, threading, math, webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime
from urllib.request import urlopen, Request
from urllib.parse import urlencode
from urllib.error import URLError, HTTPError

# ── India bounding box ────────────────────────────────────────────
INDIA = {"lamin": 6.0, "lamax": 37.0, "lomin": 68.0, "lomax": 97.5}
POLL_INTERVAL = 60  # seconds between fetches

# ── Known ADS-B receiver positions in India ───────────────────────
RECEIVERS = [
    {"name": "Delhi",      "lat": 28.57, "lon": 77.10, "range_km": 350},
    {"name": "Mumbai",     "lat": 19.09, "lon": 72.87, "range_km": 350},
    {"name": "Chennai",    "lat": 12.99, "lon": 80.17, "range_km": 350},
    {"name": "Bengaluru",  "lat": 13.20, "lon": 77.71, "range_km": 300},
    {"name": "Kolkata",    "lat": 22.65, "lon": 88.45, "range_km": 350},
    {"name": "Hyderabad",  "lat": 17.24, "lon": 78.43, "range_km": 300},
    {"name": "Ahmedabad",  "lat": 23.08, "lon": 72.63, "range_km": 300},
    {"name": "Kochi",      "lat": 10.15, "lon": 76.40, "range_km": 300},
    {"name": "Guwahati",   "lat": 26.11, "lon": 91.59, "range_km": 250},
    {"name": "Jaipur",     "lat": 26.82, "lon": 75.81, "range_km": 280},
    {"name": "Pune",       "lat": 18.58, "lon": 73.92, "range_km": 250},
    {"name": "Bhopal",     "lat": 23.29, "lon": 77.34, "range_km": 250},
]

COVERAGE_GAPS = [
    {"name": "GAP: NE India",      "lat": 27.0, "lon": 94.0},
    {"name": "GAP: Himalayas",     "lat": 32.0, "lon": 77.0},
    {"name": "GAP: A&N Islands",   "lat": 11.5, "lon": 92.5},
    {"name": "GAP: Central India", "lat": 22.0, "lon": 82.0},
]

# ── Airline prefix lookup ─────────────────────────────────────────
AIRLINES = {
    "IGO": ("IndiGo",            "#0066cc"),
    "AIC": ("Air India",         "#e8001d"),
    "SXR": ("SpiceJet",          "#cc0000"),
    "GAL": ("Go First",          "#ff6600"),
    "IAD": ("Air India Express", "#ff4400"),
    "VTI": ("Vistara",           "#5c2d91"),
    "AAH": ("AirAsia India",     "#ff0000"),
    "UAE": ("Emirates",          "#d4a017"),
    "QTR": ("Qatar Airways",     "#5c0632"),
    "SIA": ("Singapore Air",     "#f0c040"),
    "BAW": ("British Airways",   "#2b5aa0"),
    "AFR": ("Air France",        "#003189"),
    "KLM": ("KLM",               "#00a1e4"),
    "DLH": ("Lufthansa",         "#05164d"),
    "ETH": ("Ethiopian",         "#009900"),
    "THA": ("Thai Airways",      "#560082"),
}

def get_airline(callsign):
    if not callsign:
        return "Unknown", "#666666"
    cs = callsign.strip().upper()
    for prefix, (name, color) in AIRLINES.items():
        if cs.startswith(prefix):
            return name, color
    return "Other", "#888888"

# ── Shared cache (thread-safe via lock) ───────────────────────────
cache = {
    "aircraft":    [],
    "anomalies":   [],
    "stats":       {},
    "last_update": "Never",
    "fetch_count": 0,
    "error":       None,
    "history":     {},
}
lock = threading.Lock()

# ═══════════════════════════════════════════════════════════════════
# OPENSKY API FETCH
# ═══════════════════════════════════════════════════════════════════

def fetch_opensky():
    try:
        params = urlencode(INDIA)
        url    = f"https://opensky-network.org/api/states/all?{params}"
        req    = Request(url, headers={"User-Agent": "ADS-B-Research/1.0"})
        with urlopen(req, timeout=20) as resp:
            data   = json.loads(resp.read().decode())
            states = data.get("states") or []

        aircraft = []
        for s in states:
            if not s or s[5] is None or s[6] is None:
                continue
            lon = float(s[5])
            lat = float(s[6])
            if not (INDIA["lamin"] <= lat <= INDIA["lamax"]):
                continue
            if not (INDIA["lomin"] <= lon <= INDIA["lomax"]):
                continue

            icao     = (s[0] or "").upper().strip()
            callsign = (s[1] or "").strip()
            alt_m    = float(s[7]) if s[7] else 0.0
            on_gnd   = bool(s[8])
            vel_ms   = float(s[9]) if s[9] else 0.0
            heading  = float(s[10]) if s[10] else 0.0
            vert_ms  = float(s[11]) if s[11] else 0.0

            airline, color = get_airline(callsign)
            aircraft.append({
                "icao":      icao,
                "callsign":  callsign or icao,
                "lat":       round(lat, 4),
                "lon":       round(lon, 4),
                "alt_ft":    round(alt_m * 3.281),
                "vel_kts":   round(vel_ms * 1.944),
                "heading":   round(heading, 1),
                "on_ground": on_gnd,
                "vert_ms":   round(vert_ms, 1),
                "airline":   airline,
                "color":     color,
            })
        return aircraft, None

    except HTTPError as e:
        msg = "Rate limited (free tier 400 req/day) — wait 60s." if e.code == 429 \
              else f"HTTP {e.code}: {e.reason}"
        return [], msg
    except URLError as e:
        return [], f"Network error: {e.reason}"
    except Exception as e:
        return [], f"Error: {str(e)}"

# ═══════════════════════════════════════════════════════════════════
# ANOMALY DETECTION ENGINE
# ═══════════════════════════════════════════════════════════════════

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

def detect_anomalies(aircraft, history):
    anomalies = []
    now = time.time()

    # Layer 1 — Duplicate ICAO (ghost injection indicator)
    seen = {}
    for ac in aircraft:
        icao = ac["icao"]
        if icao in seen:
            d = haversine(ac["lat"], ac["lon"], seen[icao]["lat"], seen[icao]["lon"])
            if d > 50:
                anomalies.append({
                    "type": "DUPLICATE_ICAO", "severity": "CRITICAL",
                    "icao": icao, "callsign": ac["callsign"],
                    "detail": f"Same ICAO at two positions {d:.0f} km apart — ghost injection indicator",
                    "lat": ac["lat"], "lon": ac["lon"], "color": "#ff0055", "icon": "👻"
                })
        else:
            seen[icao] = ac

    for ac in aircraft:
        icao = ac["icao"]

        # Layer 2 — Impossible speed
        if ac["vel_kts"] > 750 and not ac["on_ground"]:
            anomalies.append({
                "type": "SPEED_ANOMALY", "severity": "HIGH",
                "icao": icao, "callsign": ac["callsign"],
                "detail": f"{ac['vel_kts']} kts exceeds max commercial speed (750 kts)",
                "lat": ac["lat"], "lon": ac["lon"], "color": "#ff6600", "icon": "⚡"
            })

        # Layer 3 — Impossible altitude
        if ac["alt_ft"] > 51000 and not ac["on_ground"]:
            anomalies.append({
                "type": "ALTITUDE_ANOMALY", "severity": "MEDIUM",
                "icao": icao, "callsign": ac["callsign"],
                "detail": f"{ac['alt_ft']:,} ft exceeds commercial ceiling (51,000 ft)",
                "lat": ac["lat"], "lon": ac["lon"], "color": "#ffaa00", "icon": "🔺"
            })

        # Layer 4 — Position jump (replay attack signature)
        if icao in history and history[icao]:
            prev = history[icao][-1]
            dt   = now - prev["time"]
            if 0 < dt <= 30:
                dist = haversine(ac["lat"], ac["lon"], prev["lat"], prev["lon"])
                if dt > 0 and (dist / dt) * 3600 > 4000:
                    anomalies.append({
                        "type": "POSITION_JUMP", "severity": "CRITICAL",
                        "icao": icao, "callsign": ac["callsign"],
                        "detail": f"Jumped {dist:.0f} km in {dt:.0f}s — replay attack signature",
                        "lat": ac["lat"], "lon": ac["lon"], "color": "#ff0000", "icon": "⏪"
                    })

        # Layer 5 — Abnormal vertical rate
        if abs(ac["vert_ms"]) > 50 and not ac["on_ground"]:
            anomalies.append({
                "type": "VERTICAL_ANOMALY", "severity": "MEDIUM",
                "icao": icao, "callsign": ac["callsign"],
                "detail": f"Vertical rate {ac['vert_ms']} m/s ({ac['vert_ms']*197:.0f} ft/min) — abnormal",
                "lat": ac["lat"], "lon": ac["lon"], "color": "#ffdd00", "icon": "↕"
            })

        # Update history
        if icao not in history:
            history[icao] = []
        history[icao].append({"lat": ac["lat"], "lon": ac["lon"], "time": now})
        history[icao] = history[icao][-20:]

    return anomalies

def compute_stats(aircraft, anomalies):
    if not aircraft:
        return {}
    air  = [a for a in aircraft if not a["on_ground"]]
    alts = [a["alt_ft"]  for a in air if a["alt_ft"]  > 0]
    vels = [a["vel_kts"] for a in air if a["vel_kts"] > 0]

    counts = {}
    colors = {}
    for ac in aircraft:
        al = ac["airline"]
        counts[al] = counts.get(al, 0) + 1
        colors[al] = ac["color"]

    top = sorted(counts.items(), key=lambda x: -x[1])[:10]

    return {
        "total":        len(aircraft),
        "airborne":     len(air),
        "on_ground":    len(aircraft) - len(air),
        "anomalies":    len(anomalies),
        "avg_alt":      round(sum(alts)/len(alts)) if alts else 0,
        "avg_vel":      round(sum(vels)/len(vels)) if vels else 0,
        "top_airlines": [[n, c, colors.get(n, "#888")] for n, c in top],
    }

# ═══════════════════════════════════════════════════════════════════
# BACKGROUND FETCHER THREAD
# ═══════════════════════════════════════════════════════════════════

def background_fetcher():
    print("  Background fetcher started...")
    while True:
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"  [{ts}] Fetching OpenSky...", end=" ", flush=True)
        aircraft, error = fetch_opensky()
        with lock:
            if aircraft:
                anom = detect_anomalies(aircraft, cache["history"])
                st   = compute_stats(aircraft, anom)
                cache["aircraft"]    = aircraft
                cache["anomalies"]   = anom
                cache["stats"]       = st
                cache["fetch_count"] += 1
                print(f"{len(aircraft)} aircraft · {len(anom)} anomalies")
            else:
                print(f"No data — {error}")
            cache["last_update"] = datetime.now().strftime("%H:%M:%S")
            cache["error"]       = error
        # Back off longer if rate limited
sleep_time = 120 if cache["error"] and "Rate limited" in str(cache["error"]) else POLL_INTERVAL
time.sleep(sleep_time)

# ═══════════════════════════════════════════════════════════════════
# HTTP SERVER
# ═══════════════════════════════════════════════════════════════════

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send_json(self, data):
        body = json.dumps(data, default=str).encode()
        self.send_response(200)
        self.send_header("Content-Type",   "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, html):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type",   "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/data":
            with lock:
                self.send_json({
                    "aircraft":    cache["aircraft"],
                    "anomalies":   cache["anomalies"],
                    "stats":       cache["stats"],
                    "receivers":   RECEIVERS,
                    "gaps":        COVERAGE_GAPS,
                    "last_update": cache["last_update"],
                    "fetch_count": cache["fetch_count"],
                    "error":       cache["error"],
                })
        elif path in ("/", "/index.html"):
            self.send_html(build_html())
        else:
            self.send_response(404)
            self.end_headers()

# ═══════════════════════════════════════════════════════════════════
# HTML BUILDER
# ═══════════════════════════════════════════════════════════════════

def make_circles():
    """Pre-compute receiver coverage circles as lat/lon lists."""
    circles = []
    for r in RECEIVERS:
        pts   = 60
        r_deg = r["range_km"] / 111.0
        lats, lons = [], []
        for i in range(pts + 1):
            a      = (i / pts) * 2 * math.pi
            clat   = math.cos(math.radians(r["lat"]))
            lats.append(round(r["lat"] + r_deg * math.cos(a), 4))
            lons.append(round(r["lon"] + (r_deg / max(clat, 0.01)) * math.sin(a), 4))
        circles.append({"name": r["name"], "lats": lats, "lons": lons})
    return circles

def build_html():
    circles         = make_circles()
    circles_js      = json.dumps(circles)
    receivers_js    = json.dumps(RECEIVERS)
    gaps_js         = json.dumps(COVERAGE_GAPS)
    n_circle_traces = len(circles)   # used to find the last trace index in cov-map

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ADS-B Live India</title>
<script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>
<link href="https://fonts.googleapis.com/css2?family=Share+Tech+Mono&family=Orbitron:wght@400;700;900&display=swap" rel="stylesheet">
<style>
:root{{--bg:#020c06;--sf:#061410;--bd:#0f3d2a;--g:#00ff88;--r:#ff3355;--a:#ffaa00;--d:#4a9e6e;--t:#c8f0da}}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{background:var(--bg);color:var(--t);font-family:'Share Tech Mono',monospace;min-height:100vh}}
body::before{{content:'';position:fixed;inset:0;pointer-events:none;z-index:9999;
  background:repeating-linear-gradient(0deg,transparent,transparent 2px,rgba(0,255,136,.012) 2px,rgba(0,255,136,.012) 4px)}}
header{{padding:16px 30px 12px;border-bottom:1px solid var(--bd);
  display:flex;align-items:center;justify-content:space-between;
  background:linear-gradient(180deg,#030f07,transparent)}}
.logo h1{{font-family:'Orbitron',monospace;font-size:1.3rem;font-weight:900;
  color:var(--g);letter-spacing:.1em;text-shadow:0 0 18px rgba(0,255,136,.4)}}
.logo p{{font-size:.6rem;color:var(--d);letter-spacing:.18em;margin-top:3px}}
.pills{{display:flex;gap:10px;flex-wrap:wrap}}
.pill{{font-size:.58rem;letter-spacing:.13em;padding:4px 10px;border-radius:2px;border:1px solid}}
.pg{{border-color:var(--g);color:var(--g)}}
.pa{{border-color:var(--a);color:var(--a)}}
.pr{{border-color:var(--r);color:var(--r)}}
.blink{{animation:blink 1.4s step-end infinite}}
@keyframes blink{{50%{{opacity:0}}}}
nav{{display:flex;padding:0 30px;border-bottom:1px solid var(--bd);background:var(--sf)}}
.tab{{font-family:'Orbitron',monospace;font-size:.63rem;letter-spacing:.13em;
  padding:11px 20px;border:none;background:none;color:var(--d);
  cursor:pointer;border-bottom:2px solid transparent;transition:all .2s;position:relative;top:1px}}
.tab:hover{{color:var(--t)}}
.tab.act{{color:var(--g);border-bottom-color:var(--g);text-shadow:0 0 10px rgba(0,255,136,.4)}}
.tab.racc{{color:var(--r);border-bottom-color:var(--r)}}
.panel{{display:none;padding:16px 24px 40px}}
.panel.act{{display:block}}
.topbar{{background:var(--sf);border:1px solid var(--bd);border-radius:4px;
  padding:8px 14px;margin-bottom:11px;display:flex;align-items:center;gap:14px;font-size:.6rem}}
.topbar span{{color:var(--d)}}
#live-st{{color:var(--g)}}  #err{{color:var(--r)}}
.spin{{width:12px;height:12px;border:2px solid var(--bd);border-top-color:var(--g);
  border-radius:50%;animation:sp 1s linear infinite;display:none}}
.spin.on{{display:block}}
@keyframes sp{{to{{transform:rotate(360deg)}}}}
.sg{{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin-bottom:11px}}
.sc{{background:var(--sf);border:1px solid var(--bd);border-radius:4px;padding:10px 12px}}
.sv{{font-family:'Orbitron',monospace;font-size:1.3rem;font-weight:700;
  color:var(--g);text-shadow:0 0 8px rgba(0,255,136,.3);line-height:1}}
.sv.w{{color:var(--a)}} .sv.r{{color:var(--r)}}
.sl{{font-size:.53rem;color:var(--d);letter-spacing:.12em;margin-top:4px}}
.gm{{display:grid;grid-template-columns:1fr 270px;gap:11px}}
.g2{{display:grid;grid-template-columns:repeat(2,1fr);gap:11px;margin-bottom:11px}}
.card{{background:var(--sf);border:1px solid var(--bd);border-radius:4px;overflow:hidden}}
.card:hover{{border-color:rgba(0,255,136,.2)}}
.cr{{border-color:rgba(255,51,85,.25)}} .cr:hover{{border-color:rgba(255,51,85,.5)}}
.ch{{padding:7px 12px 5px;border-bottom:1px solid var(--bd);
  font-size:.57rem;letter-spacing:.14em;color:var(--d);
  display:flex;justify-content:space-between}}
.cr .ch{{color:rgba(255,51,85,.6);border-bottom-color:rgba(255,51,85,.2)}}
.aside{{display:flex;flex-direction:column;gap:9px}}
.alog{{max-height:360px;overflow-y:auto;padding:7px}}
.alog::-webkit-scrollbar{{width:4px}}
.alog::-webkit-scrollbar-thumb{{background:var(--bd)}}
.ai{{padding:8px 11px;border-left:3px solid;border-radius:2px;
  margin-bottom:6px;background:rgba(0,0,0,.2);font-size:.63rem;line-height:1.7}}
.ai .at{{font-family:'Orbitron',monospace;font-size:.58rem;letter-spacing:.1em}}
.ai .ad{{color:var(--d);font-size:.6rem}}
.none{{padding:22px;text-align:center;color:var(--g);
  font-family:'Orbitron',monospace;font-size:.63rem;letter-spacing:.14em}}
.atbl{{width:100%;font-size:.63rem;border-collapse:collapse}}
.atbl td{{padding:5px 9px;border-bottom:1px solid rgba(15,61,42,.5)}}
.dot{{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:6px}}
.expl{{font-size:.63rem;color:var(--d);line-height:1.8;padding:14px;
  display:grid;grid-template-columns:repeat(4,1fr);gap:14px}}
.expl3{{font-size:.63rem;color:var(--d);line-height:1.8;padding:14px;
  display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}
</style>
</head>
<body>

<header>
  <div class="logo">
    <h1>ADS-B LIVE INDIAN AIRSPACE MONITOR</h1>
    <p>REAL-TIME SECURITY ANALYSIS · OPENSKY NETWORK API · 1090 MHZ</p>
  </div>
  <div class="pills">
    <div class="pill pg blink">● LIVE</div>
    <div class="pill pg" id="pill-ac">CONNECTING...</div>
    <div class="pill pa" id="pill-upd">—</div>
    <div class="pill pr" id="pill-an">— ANOMALIES</div>
  </div>
</header>

<nav>
  <button class="tab act" onclick="sw('live',this)">🛰 LIVE MAP</button>
  <button class="tab"     onclick="sw('anom',this)" id="tab-anom-btn">⚠ ANOMALY DETECTOR</button>
  <button class="tab"     onclick="sw('cov',this)">📡 COVERAGE MAP</button>
  <button class="tab"     onclick="sw('anal',this)">📊 ANALYTICS</button>
</nav>

<!-- ── LIVE MAP ─────────────────────────────────────────────────── -->
<div id="tab-live" class="panel act">
  <div class="topbar">
    <div class="spin" id="spin"></div>
    <span>LAST UPDATE: <span id="live-st">—</span></span>
    <span id="err"></span>
    <span style="margin-left:auto;color:var(--d)">AUTO-REFRESH 15s · OPENSKY NETWORK</span>
  </div>
  <div class="sg">
    <div class="sc"><div class="sv" id="s1">—</div><div class="sl">TOTAL AIRCRAFT</div></div>
    <div class="sc"><div class="sv" id="s2">—</div><div class="sl">AIRBORNE</div></div>
    <div class="sc"><div class="sv" id="s3">—</div><div class="sl">ON GROUND</div></div>
    <div class="sc"><div class="sv" id="s4">—</div><div class="sl">AVG ALT (ft)</div></div>
    <div class="sc"><div class="sv" id="s5">—</div><div class="sl">AVG SPEED (kts)</div></div>
    <div class="sc"><div class="sv r" id="s6">—</div><div class="sl">ANOMALIES</div></div>
  </div>
  <div class="gm">
    <div class="card">
      <div class="ch"><span>INDIA AIRSPACE — LIVE POSITIONS (hover for details)</span>
        <span id="map-b">—</span></div>
      <div id="map" style="height:520px"></div>
    </div>
    <div class="aside">
      <div class="card">
        <div class="ch"><span>AIRLINES IN AIRSPACE</span></div>
        <div style="padding:8px" id="atbl">
          <div style="color:var(--d);font-size:.62rem;padding:12px">Waiting for live data...</div>
        </div>
      </div>
      <div class="card"><div class="ch"><span>ALTITUDE DIST.</span></div>
        <div id="ah" style="height:160px"></div></div>
      <div class="card"><div class="ch"><span>SPEED DIST.</span></div>
        <div id="vh" style="height:160px"></div></div>
    </div>
  </div>
</div>

<!-- ── ANOMALY DETECTOR ────────────────────────────────────────── -->
<div id="tab-anom" class="panel">
  <div class="sg" style="grid-template-columns:repeat(4,1fr)">
    <div class="sc"><div class="sv r" id="a1">0</div><div class="sl">CRITICAL</div></div>
    <div class="sc"><div class="sv w" id="a2">0</div><div class="sl">HIGH</div></div>
    <div class="sc"><div class="sv"   id="a3">0</div><div class="sl">MEDIUM</div></div>
    <div class="sc"><div class="sv"   id="a4">0</div><div class="sl">TOTAL FLAGS</div></div>
  </div>
  <div class="g2">
    <div class="card cr">
      <div class="ch"><span>LIVE ANOMALY LOG</span><span id="ab">0 FLAGS</span></div>
      <div class="alog" id="alog">
        <div class="none">● MONITORING LIVE STREAM<br>
          <span style="color:var(--d);font-size:.58rem">First batch loading...</span></div>
      </div>
    </div>
    <div class="card">
      <div class="ch"><span>FLAGGED AIRCRAFT MAP</span></div>
      <div id="amap" style="height:400px"></div>
    </div>
  </div>
  <div class="card expl">
    <div><span style="color:var(--r)">DUPLICATE ICAO</span><br>
      Same 24-bit ICAO seen at two positions >50km apart simultaneously.
      Strong ghost injection indicator — attacker cloned a real ICAO
      and is broadcasting fake position data.</div>
    <div><span style="color:#ff6600">SPEED ANOMALY</span><br>
      Velocity >750 kts exceeds maximum for any commercial aircraft.
      Indicates spoofed or replayed data where a timestamp mismatch
      creates a physically impossible speed reading.</div>
    <div><span style="color:#ff0000">POSITION JUMP</span><br>
      Consecutive positions imply >4,000 km/h — physically impossible.
      Classic replay attack: an old captured ADS-B frame retransmitted
      after the real aircraft has already moved on.</div>
    <div><span style="color:var(--a)">ALTITUDE ANOMALY</span><br>
      Altitude >51,000 ft exceeds certified commercial ceiling.
      May indicate injected false data or a CRC-24 collision —
      a corrupt payload that passes the checksum by accident.</div>
  </div>
</div>

<!-- ── COVERAGE MAP ────────────────────────────────────────────── -->
<div id="tab-cov" class="panel">
  <div class="g2">
    <div class="card">
      <div class="ch"><span>RECEIVER COVERAGE + GAP ZONES</span><span>12 STATIONS</span></div>
      <div id="cmap" style="height:500px"></div>
    </div>
    <div class="card">
      <div class="ch"><span>LIVE TRAFFIC DENSITY</span></div>
      <div id="dmap" style="height:500px"></div>
    </div>
  </div>
  <div class="card expl3">
    <div><span style="color:var(--t)">WHY GAPS MATTER:</span><br>
      In zones with no ADS-B ground receivers, MLAT cannot cross-verify
      positions. Ghost injection attacks in these zones are completely
      undetectable — there is no independent triangulation baseline.</div>
    <div><span style="color:var(--t)">HIGH-RISK ZONES IN INDIA:</span><br>
      Northeast India, Himalayas, Andaman & Nicobar Islands, and remote
      central regions have sparse or zero receiver coverage. ADS-B
      traffic here cannot be independently authenticated.</div>
    <div><span style="color:var(--t)">RECOMMENDED FIX:</span><br>
      DGCA should deploy MLAT-capable ground stations in gap zones.
      ADS-B DO-260C authentication with ECDSA cryptographic signatures
      would eliminate ghost injection independent of receiver density.</div>
  </div>
</div>

<!-- ── ANALYTICS ─────────────────────────────────────────────── -->
<div id="tab-anal" class="panel">
  <div class="g2">
    <div class="card">
      <div class="ch"><span>ALTITUDE vs SPEED SCATTER</span><span>COLOR = HEADING</span></div>
      <div id="sc" style="height:320px"></div>
    </div>
    <div class="card">
      <div class="ch"><span>AIRLINE SHARE</span></div>
      <div id="pie" style="height:320px"></div>
    </div>
  </div>
  <div class="g2">
    <div class="card">
      <div class="ch"><span>HEADING COMPASS</span></div>
      <div id="hdg" style="height:300px"></div>
    </div>
    <div class="card">
      <div class="ch"><span>VERTICAL RATE DIST.</span></div>
      <div id="vr" style="height:300px"></div>
    </div>
  </div>
</div>

<script>
// ── Baked-in Python data ──────────────────────────────────────────
const CIRCLES = {circles_js};
const RECV    = {receivers_js};
const GAPS    = {gaps_js};
const N_CIRC  = {n_circle_traces};

// ── Theme helpers ─────────────────────────────────────────────────
const BG  = '#061410', PBG = '#020c06', GR = '#0f3d2a';
const GEO = {{
  paper_bgcolor: BG,
  geo: {{
    bgcolor: PBG, scope: 'asia',
    showland: true,  landcolor: '#030f07',
    showocean: true, oceancolor: '#020808',
    showcoastlines: true, coastlinecolor: GR,
    showcountries: true,  countrycolor:   GR,
    showlakes: false,
    lonaxis: {{range: [62, 100]}},
    lataxis: {{range: [4,  40]}},
    showframe: false,
  }},
  margin: {{t:0, b:0, l:0, r:0}},
  hoverlabel: {{bgcolor: BG, bordercolor: '#00ff88',
                font: {{family:'Share Tech Mono', color:'#00ff88'}}}},
}};
const HML = (xt) => ({{
  paper_bgcolor: BG, plot_bgcolor: PBG,
  font: {{family:'Share Tech Mono', color:'#c8f0da', size:9}},
  margin: {{t:4, b:30, l:36, r:8}},
  xaxis: {{title:xt, gridcolor:GR, linecolor:GR, zerolinecolor:GR}},
  yaxis: {{gridcolor:GR, linecolor:GR, zerolinecolor:GR}},
  hoverlabel: {{bgcolor:BG, bordercolor:'#00ff88', font:{{family:'Share Tech Mono',color:'#00ff88'}}}},
}});
const CFG = {{responsive: true, displayModeBar: false}};

// ── Init all plots ─────────────────────────────────────────────────
function initPlots() {{

  // Main live map: [0] all aircraft  [1] anomaly markers
  Plotly.newPlot('map', [
    {{type:'scattergeo', mode:'markers', lat:[], lon:[], text:[],
      marker:{{
        color:[], size:8, opacity:0.88,
        colorscale:[[0,'#0033cc'],[0.4,'#00aaff'],[0.7,'#00ff88'],[1,'#ff6600']],
        colorbar:{{title:'Alt ft', thickness:10, len:0.65,
          tickfont:{{color:'#c8f0da',size:8}}, titlefont:{{color:'#c8f0da',size:8}}}}
      }},
      hoverinfo:'text', name:'Aircraft'}},
    {{type:'scattergeo', mode:'markers', lat:[], lon:[], text:[],
      marker:{{color:'#ff3355', size:18, symbol:'x', line:{{color:'white',width:2}}}},
      hoverinfo:'text', name:'Anomaly', showlegend:false}}
  ], GEO, CFG);

  // Anomaly map: [0] background  [1] flagged
  Plotly.newPlot('amap', [
    {{type:'scattergeo', mode:'markers', lat:[], lon:[],
      marker:{{color:'rgba(0,255,136,0.25)', size:5}},
      hoverinfo:'none', showlegend:false}},
    {{type:'scattergeo', mode:'markers+text', lat:[], lon:[],
      text:[], textposition:'top right',
      textfont:{{color:'#ff8888', size:9}},
      marker:{{color:[], size:14, symbol:'x', line:{{color:'white',width:1.5}}}},
      hoverinfo:'text', name:'Flagged'}}
  ], GEO, CFG);

  // Histograms
  Plotly.newPlot('ah',[{{x:[],type:'histogram',nbinsx:20,
    marker:{{color:'#4682b4',line:{{color:GR,width:0.5}}}}}}], HML('Altitude (ft)'),CFG);
  Plotly.newPlot('vh',[{{x:[],type:'histogram',nbinsx:20,
    marker:{{color:'#da70d6',line:{{color:GR,width:0.5}}}}}}], HML('Speed (kts)'),CFG);

  // Coverage map — circles + gaps + receiver stations + aircraft overlay
  const covT = [];
  CIRCLES.forEach(c => {{
    covT.push({{type:'scattergeo', mode:'lines',
      lat:c.lats, lon:c.lons,
      line:{{color:'rgba(0,255,136,0.2)', width:1.5}},
      hoverinfo:'skip', showlegend:false}});
  }});
  covT.push({{type:'scattergeo', mode:'markers+text',
    lat:RECV.map(r=>r.lat), lon:RECV.map(r=>r.lon),
    text:RECV.map(r=>r.name), textposition:'top right',
    textfont:{{color:'rgba(0,255,136,0.8)', size:8}},
    marker:{{color:'#00ff88', size:10, symbol:'circle',
             line:{{color:'#00aa55',width:1}}}},
    hovertemplate:'<b>%{{text}}</b><br>Range: %{{customdata}} km<extra>Receiver</extra>',
    customdata:RECV.map(r=>r.range_km), name:'Receivers'}});
  covT.push({{type:'scattergeo', mode:'markers+text',
    lat:GAPS.map(g=>g.lat), lon:GAPS.map(g=>g.lon),
    text:GAPS.map(g=>g.name), textposition:'top center',
    textfont:{{color:'rgba(255,51,85,0.85)',size:8}},
    marker:{{color:'rgba(255,51,85,0.7)',size:14,symbol:'x',
             line:{{color:'#ff3355',width:2}}}},
    hovertemplate:'<b>%{{text}}</b><extra>Coverage Gap</extra>',
    name:'Coverage Gaps'}});
  // aircraft overlay — updated later
  covT.push({{type:'scattergeo', mode:'markers', lat:[], lon:[],
    marker:{{color:'rgba(255,200,0,0.5)',size:5}},
    hoverinfo:'none', name:'Live Traffic', showlegend:false}});
  const covLayout = Object.assign({{...GEO}},
    {{legend:{{bgcolor:'rgba(6,20,16,0.9)',bordercolor:GR,borderwidth:1,
               font:{{family:'Share Tech Mono',size:9,color:'#c8f0da'}}}}}});
  Plotly.newPlot('cmap', covT, covLayout, CFG);

  // Density map (grid-aggregated scattergeo)
  Plotly.newPlot('dmap', [
    {{type:'scattergeo', mode:'markers', lat:[], lon:[],
      marker:{{color:[], size:[], opacity:0.55,
        colorscale:[[0,'rgba(0,30,150,0.1)'],[0.4,'rgba(0,100,255,0.5)'],
                    [0.7,'rgba(255,160,0,0.7)'],[1,'rgba(255,0,60,0.9)']],
        colorbar:{{title:'Density', thickness:10, len:0.6,
          tickfont:{{color:'#c8f0da',size:8}}, titlefont:{{color:'#c8f0da',size:8}}}}}},
      hoverinfo:'skip', showlegend:false}}
  ], GEO, CFG);

  // Analytics
  const AL = (xlab,ylab) => ({{
    paper_bgcolor:BG, plot_bgcolor:PBG,
    font:{{family:'Share Tech Mono',color:'#c8f0da',size:10}},
    margin:{{t:8,b:40,l:48,r:14}},
    xaxis:{{title:xlab, gridcolor:GR, linecolor:GR, zerolinecolor:GR}},
    yaxis:{{title:ylab, gridcolor:GR, linecolor:GR, zerolinecolor:GR}},
    hoverlabel:{{bgcolor:BG,bordercolor:'#00ff88',font:{{family:'Share Tech Mono',color:'#00ff88'}}}},
  }});
  Plotly.newPlot('sc',[
    {{mode:'markers', x:[], y:[], text:[],
      marker:{{color:[], colorscale:'HSV', size:7, opacity:0.75,
               colorbar:{{title:'Hdg°',thickness:10,len:0.6,
                 tickfont:{{color:'#c8f0da',size:8}},titlefont:{{color:'#c8f0da',size:8}}}}}},
      hovertemplate:'%{{text}}<br>Alt: %{{x}} ft · %{{y}} kts<extra></extra>'}}
  ], AL('Altitude (ft)','Speed (kts)'), CFG);

  Plotly.newPlot('pie',[
    {{type:'pie', values:[], labels:[],
      marker:{{colors:['#0066cc','#e8001d','#cc0000','#5c2d91','#ff6600',
                       '#00aaff','#d4a017','#009900','#888888']}},
      textfont:{{family:'Share Tech Mono', size:9, color:'#c8f0da'}},
      hovertemplate:'%{{label}}: %{{value}} (%{{percent}})<extra></extra>'}}
  ], {{paper_bgcolor:BG, plot_bgcolor:PBG, margin:{{t:8,b:8,l:8,r:8}},
      legend:{{bgcolor:'rgba(6,20,16,0.9)',bordercolor:GR,borderwidth:1,
               font:{{family:'Share Tech Mono',size:9,color:'#c8f0da'}}}},
      hoverlabel:{{bgcolor:BG,bordercolor:'#00ff88',
                   font:{{family:'Share Tech Mono',color:'#00ff88'}}}}}}, CFG);

  Plotly.newPlot('hdg',[
    {{type:'barpolar', r:[], theta:[],
      marker:{{color:'rgba(0,255,136,0.6)', line:{{color:GR,width:0.5}}}}}}
  ], {{paper_bgcolor:BG, plot_bgcolor:PBG,
      polar:{{bgcolor:PBG,
              radialaxis:{{gridcolor:GR,linecolor:GR,tickfont:{{size:8,color:'#c8f0da'}}}},
              angularaxis:{{gridcolor:GR,linecolor:GR,tickfont:{{size:9,color:'#c8f0da'}}}}}},
      margin:{{t:8,b:8,l:8,r:8}},
      hoverlabel:{{bgcolor:BG,bordercolor:'#00ff88',
                   font:{{family:'Share Tech Mono',color:'#00ff88'}}}}}}, CFG);

  Plotly.newPlot('vr',[
    {{x:[], type:'histogram', nbinsx:30,
      marker:{{color:'#00e5ff', opacity:0.8, line:{{color:GR,width:0.5}}}},
      hovertemplate:'%{{x:.1f}} m/s: %{{y}}<extra></extra>'}}
  ], AL('Vertical Rate (m/s)','Count'), CFG);
}}

// ── Update all plots from API response ────────────────────────────
function update(d) {{
  if (!d) return;
  const ac   = d.aircraft  || [];
  const anom = d.anomalies || [];
  const st   = d.stats     || {{}};
  const air  = ac.filter(a => !a.on_ground);

  // Pill updates
  document.getElementById('pill-ac').textContent  = ac.length + ' AIRCRAFT';
  document.getElementById('pill-upd').textContent = 'UPDATED ' + d.last_update;
  document.getElementById('pill-an').textContent  = anom.length + ' ANOMAL' + (anom.length===1?'Y':'IES');
  document.getElementById('live-st').textContent  = d.last_update;
  document.getElementById('map-b').textContent    = air.length + ' AIRBORNE';
  document.getElementById('err').textContent      = d.error ? ('⚠ ' + d.error) : '';

  // Stat cards
  document.getElementById('s1').textContent = st.total     || ac.length;
  document.getElementById('s2').textContent = st.airborne  || '—';
  document.getElementById('s3').textContent = st.on_ground || '—';
  document.getElementById('s4').textContent = st.avg_alt   ? st.avg_alt.toLocaleString() : '—';
  document.getElementById('s5').textContent = st.avg_vel   || '—';
  const ae = document.getElementById('s6');
  ae.textContent = anom.length;
  ae.className   = 'sv ' + (anom.length > 5 ? 'r' : anom.length > 0 ? 'w' : '');

  // Anomaly tab button highlight
  if (anom.length > 0)
    document.getElementById('tab-anom-btn').style.color = '#ff3355';
  else
    document.getElementById('tab-anom-btn').style.color = '';

  // ── Main map ──────────────────────────────────────────────────
  const anomSet = new Set(anom.map(a => a.icao));
  Plotly.restyle('map', {{
    lat:  [air.map(a => a.lat)],
    lon:  [air.map(a => a.lon)],
    'marker.color': [air.map(a => a.alt_ft)],
    'marker.size':  [air.map(a => anomSet.has(a.icao) ? 16 : 8)],
    text: [air.map(a =>
      '<b>' + a.callsign + '</b> [' + a.icao + ']<br>' +
      a.airline + '<br>' +
      'Alt: ' + a.alt_ft.toLocaleString() + ' ft<br>' +
      'Speed: ' + a.vel_kts + ' kts  Hdg: ' + a.heading + '°' +
      (anomSet.has(a.icao) ? '<br><b>⚠ ANOMALY FLAGGED</b>' : '')
    )],
  }}, [0]);
  const ap = anom.filter(a => a.lat != null);
  Plotly.restyle('map', {{
    lat:  [ap.map(a => a.lat)],
    lon:  [ap.map(a => a.lon)],
    text: [ap.map(a => '⚠ ' + a.type + ': ' + a.icao)],
  }}, [1]);

  // ── Histograms ────────────────────────────────────────────────
  Plotly.restyle('ah', {{x:[air.map(a=>a.alt_ft).filter(v=>v>0)]}}, [0]);
  Plotly.restyle('vh', {{x:[air.map(a=>a.vel_kts).filter(v=>v>0)]}}, [0]);

  // ── Airline table ─────────────────────────────────────────────
  if (st.top_airlines && st.top_airlines.length) {{
    const rows = st.top_airlines.map(function(x) {{
      return '<tr><td><span class="dot" style="background:' + (x[2]||'#888') + '"></span>'
        + x[0] + '</td><td style="text-align:right;color:var(--g)">' + x[1] + '</td></tr>';
    }}).join('');
    document.getElementById('atbl').innerHTML = '<table class="atbl">' + rows + '</table>';
  }}

  // ── Anomaly panel ──────────────────────────────────────────────
  document.getElementById('a1').textContent = anom.filter(a=>a.severity==='CRITICAL').length;
  document.getElementById('a2').textContent = anom.filter(a=>a.severity==='HIGH').length;
  document.getElementById('a3').textContent = anom.filter(a=>a.severity==='MEDIUM').length;
  document.getElementById('a4').textContent = anom.length;
  document.getElementById('ab').textContent = anom.length + ' FLAGS';

  const alog = document.getElementById('alog');
  if (anom.length === 0) {{
    alog.innerHTML = '<div class="none">✓ NO ANOMALIES DETECTED<br>'
      + '<span style="color:var(--d);font-size:.58rem">Monitoring live stream...</span></div>';
  }} else {{
    alog.innerHTML = anom.map(function(a) {{
      return '<div class="ai" style="border-left-color:' + a.color + '">'
        + '<div class="at" style="color:' + a.color + '">' + (a.icon||'⚠') + ' ' + a.type
        + ' <span style="color:var(--a)">' + a.severity + '</span></div>'
        + '<div style="color:#00e5ff;font-weight:bold">' + a.callsign + ' [' + a.icao + ']</div>'
        + '<div class="ad">' + a.detail + '</div>'
        + '<div style="color:var(--d);font-size:.58rem">'
        + (a.lat||0).toFixed(3) + '°N · ' + (a.lon||0).toFixed(3) + '°E</div></div>';
    }}).join('');
  }}

  // Anomaly geo map
  Plotly.restyle('amap', {{
    lat:[air.map(a=>a.lat)], lon:[air.map(a=>a.lon)]
  }}, [0]);
  Plotly.restyle('amap', {{
    lat:  [ap.map(a=>a.lat)],
    lon:  [ap.map(a=>a.lon)],
    'marker.color': [ap.map(a=>a.color)],
    text: [ap.map(a=>a.type)],
    hovertext: [ap.map(a=>a.icao+': '+a.detail)],
  }}, [1]);

  // ── Coverage map — aircraft layer is last trace ───────────────
  Plotly.restyle('cmap', {{
    lat:[air.map(a=>a.lat)], lon:[air.map(a=>a.lon)]
  }}, [N_CIRC + 2]);   // circles + recv_markers + gap_markers = last index

  // ── Density map (grid aggregation) ───────────────────────────
  if (air.length > 0) {{
    const gsz = 1.5;
    const grid = {{}};
    air.forEach(function(a) {{
      const k = (Math.round(a.lat/gsz)*gsz) + ',' + (Math.round(a.lon/gsz)*gsz);
      grid[k] = (grid[k]||0) + 1;
    }});
    const keys = Object.keys(grid);
    Plotly.restyle('dmap', {{
      lat:  [keys.map(k=>+k.split(',')[0])],
      lon:  [keys.map(k=>+k.split(',')[1])],
      'marker.color': [keys.map(k=>grid[k])],
      'marker.size':  [keys.map(k=>Math.min(50, grid[k]*8))],
    }}, [0]);
  }}

  // ── Analytics ─────────────────────────────────────────────────
  const sa = air.filter(a=>a.alt_ft>0 && a.vel_kts>0);
  Plotly.restyle('sc', {{
    x:[sa.map(a=>a.alt_ft)], y:[sa.map(a=>a.vel_kts)],
    'marker.color':[sa.map(a=>a.heading)], text:[sa.map(a=>a.callsign)]
  }}, [0]);

  if (st.top_airlines && st.top_airlines.length) {{
    Plotly.restyle('pie', {{
      values:[st.top_airlines.map(x=>x[1])],
      labels:[st.top_airlines.map(x=>x[0])],
      'marker.colors':[st.top_airlines.map(x=>x[2]||'#888')],
    }}, [0]);
  }}

  const bc = 36, bs = 360/bc;
  const hr = new Array(bc).fill(0);
  air.forEach(function(a){{ if(a.heading>0) hr[Math.floor(a.heading/bs)%bc]++; }});
  Plotly.restyle('hdg', {{r:[hr], theta:[Array.from({{length:bc}},(_,i)=>i*bs)]}}, [0]);

  Plotly.restyle('vr', {{x:[ac.map(a=>a.vert_ms).filter(v=>Math.abs(v)>0)]}}, [0]);
}}

// ── Fetch from local server ────────────────────────────────────────
async function fetchData() {{
  document.getElementById('spin').classList.add('on');
  try {{
    const r = await fetch('/api/data');
    const d = await r.json();
    update(d);
  }} catch(e) {{
    document.getElementById('err').textContent = '⚠ ' + e.message;
  }} finally {{
    document.getElementById('spin').classList.remove('on');
  }}
}}

// ── Tab switch ─────────────────────────────────────────────────────
function sw(name, btn) {{
  document.querySelectorAll('.panel').forEach(p=>p.classList.remove('act'));
  document.querySelectorAll('.tab').forEach(b=>b.classList.remove('act'));
  document.getElementById('tab-'+name).classList.add('act');
  btn.classList.add('act');
  setTimeout(()=>window.dispatchEvent(new Event('resize')), 80);
}}

// ── Boot ───────────────────────────────────────────────────────────
initPlots();
fetchData();
setInterval(fetchData, 15000);
</script>
</body>
</html>"""

# ═══════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════

def main():
    print("=" * 51)
    print("  ADS-B LIVE INDIAN AIRSPACE SECURITY MONITOR")
    print("=" * 51)

    t = threading.Thread(target=background_fetcher, daemon=True)
    t.start()
    time.sleep(2)  # let first fetch complete

    port   = 8080
    server = HTTPServer(("localhost", port), Handler)
    url    = f"http://localhost:{port}"

    print(f"\n  ✓ Dashboard → {url}")
    print(f"  ✓ API data  → {url}/api/data")
    print(f"  ✓ Refresh   → every {POLL_INTERVAL}s")
    print(f"\n  Press Ctrl+C to stop.\n")

    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")

if __name__ == "__main__":
    main()