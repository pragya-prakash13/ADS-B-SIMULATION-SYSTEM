"""
ADS-B Interactive Plotly Dashboard
Run: python export_plotly.py
Output: output/adsb_interactive.html
"""

import numpy as np
import json, os, sys

sys.path.insert(0, os.path.dirname(__file__))

# ── Generate all simulation data ──────────────────────────────────────────────
print("Generating simulation data...")

# BER data across all SNR values for slider
from layer1_rf.ber_analysis import compute_ber_simulated, compute_ber_theoretical
from layer4_analytics.traffic_simulator import simulate_airspace
from layer4_analytics.congestion import congestion_analysis
from layer4_analytics.clustering import cluster_aircraft_density
from layer2_coverage.link_budget import link_budget_table, link_snr_db
from layer2_coverage.heatmap import generate_coverage_heatmap
from layer3_security.attack_simulator import (simulate_ghost_injection,
                                               simulate_replay_attack,
                                               simulate_crc_attack,
                                               simulate_identity_spoofing)

SNR_RANGE = list(range(-5, 21, 1))

print("  Computing BER curves...")
bers_sim    = [compute_ber_simulated(s, num_messages=150) for s in SNR_RANGE]
bers_theory = [compute_ber_theoretical(s) for s in SNR_RANGE]

print("  Running traffic simulation...")
df = simulate_airspace(num_aircraft=150, duration_seconds=30)
df, cluster_centers = cluster_aircraft_density(df, n_clusters=8)
congestion = congestion_analysis([50, 100, 150, 200, 250, 300, 350, 400, 450, 500])

print("  Computing link budget...")
distances = [10, 50, 100, 150, 200, 250, 300, 350, 400, 450, 500]
lb_rows   = link_budget_table(distances)

print("  Computing coverage field...")
aircraft_positions = [
    (40.0, -75.0, 35000),
    (42.0, -75.0, 28000),
    (38.0, -75.0, 32000),
    (40.0, -71.0, 40000),
    (40.0, -79.0, 25000),
]
X, Y, coverage, snr_field = generate_coverage_heatmap(
    aircraft_positions, grid_size=80, area_km=1200, min_snr_db=6.0)

print("  Running security simulations...")
ghost_data    = simulate_ghost_injection(num_real=30, num_ghosts=10)
replay_events = simulate_replay_attack(num_messages=20, replay_delay_s=5.0)
crc_results   = simulate_crc_attack(num_attempts=100)
spoof_data    = simulate_identity_spoofing(num_real=20)

# ── Prepare serializable data ─────────────────────────────────────────────────
print("Building interactive dashboard...")

# Coverage field — clip for cleaner display
snr_display = np.where(snr_field > -50, snr_field, np.nan)
snr_display = np.clip(snr_display, -10, 50)

# Traffic snapshot
snap = df[df["time_s"] < 1].copy()
tc   = df.groupby(df["time_s"].round(0).astype(int)).size()
tc   = tc[tc.index <= 28]

# ── Animation frames — aircraft positions per second ──────────────
print("  Building animation frames...")
frames_data = {}
for t in range(0, 29):
    mask = (df["time_s"] >= t) & (df["time_s"] < t + 1)
    frame = df[mask].drop_duplicates(subset=["icao"])
    frames_data[t] = {
        "lons"  : frame["lon"].tolist(),
        "lats"  : frame["lat"].tolist(),
        "alts"  : frame["altitude_ft"].tolist(),
        "vels"  : frame["velocity_kts"].tolist(),
        "icaos" : frame["icao"].tolist(),
    }
    
# Replay data
original_times = [e["capture_time"]  for e in replay_events]
replay_undetected_x, replay_undetected_y = [], []
replay_detected_x,   replay_detected_y   = [], []
for i, e in enumerate(replay_events):
    if e["is_replayed"]:
        if e["detected"]:
            replay_detected_x.append(e["replay_time"])
            replay_detected_y.append(i)
        else:
            replay_undetected_x.append(e["replay_time"])
            replay_undetected_y.append(i)

# Identity spoofing
real_lons  = [p["lon"] for p in spoof_data["real_track"]]
real_lats  = [p["lat"] for p in spoof_data["real_track"]]
spoof_lons = [p["lon"] for p in spoof_data["spoof_track"]]
spoof_lats = [p["lat"] for p in spoof_data["spoof_track"]]

# ── Build BER slider frames data ──────────────────────────────────────────────
# For each SNR threshold, compute which points are "active"
slider_snr_values = list(range(-5, 21, 1))

# ── HTML Template ─────────────────────────────────────────────────────────────
HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ADS-B Interactive Simulation Dashboard</title>
<script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>
<link href="https://fonts.googleapis.com/css2?family=Share+Tech+Mono&family=Orbitron:wght@400;700;900&display=swap" rel="stylesheet">
<style>
  :root {{
    --bg:       #020c06;
    --surface:  #061410;
    --border:   #0f3d2a;
    --green:    #00ff88;
    --red:      #ff3355;
    --amber:    #ffaa00;
    --cyan:     #00e5ff;
    --dimtext:  #4a9e6e;
    --text:     #c8f0da;
  }}

  * {{ margin: 0; padding: 0; box-sizing: border-box; }}

  body {{
    background: var(--bg);
    color: var(--text);
    font-family: 'Share Tech Mono', monospace;
    min-height: 100vh;
    overflow-x: hidden;
  }}

  /* Scanline overlay */
  body::before {{
    content: '';
    position: fixed;
    top: 0; left: 0; right: 0; bottom: 0;
    background: repeating-linear-gradient(
      0deg,
      transparent,
      transparent 2px,
      rgba(0,255,136,0.015) 2px,
      rgba(0,255,136,0.015) 4px
    );
    pointer-events: none;
    z-index: 9999;
  }}

  header {{
    padding: 28px 40px 16px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: linear-gradient(180deg, #030f07 0%, transparent 100%);
  }}

  .logo-block h1 {{
    font-family: 'Orbitron', monospace;
    font-size: 1.6rem;
    font-weight: 900;
    color: var(--green);
    letter-spacing: 0.12em;
    text-shadow: 0 0 20px rgba(0,255,136,0.4);
  }}

  .logo-block p {{
    font-size: 0.72rem;
    color: var(--dimtext);
    letter-spacing: 0.2em;
    margin-top: 4px;
  }}

  .status-bar {{
    display: flex;
    gap: 24px;
    align-items: center;
  }}

  .status-pill {{
    font-size: 0.65rem;
    letter-spacing: 0.15em;
    padding: 4px 12px;
    border-radius: 2px;
    border: 1px solid;
  }}
  .status-pill.green {{ border-color: var(--green); color: var(--green); }}
  .status-pill.red   {{ border-color: var(--red);   color: var(--red);   }}
  .status-pill.amber {{ border-color: var(--amber); color: var(--amber); }}

  .blink {{ animation: blink 1.4s step-end infinite; }}
  @keyframes blink {{ 50% {{ opacity: 0; }} }}

  /* Tabs */
  .tabs {{
    display: flex;
    gap: 0;
    padding: 0 40px;
    border-bottom: 1px solid var(--border);
    background: var(--surface);
  }}

  .tab-btn {{
    font-family: 'Orbitron', monospace;
    font-size: 0.72rem;
    letter-spacing: 0.18em;
    padding: 14px 28px;
    border: none;
    background: none;
    color: var(--dimtext);
    cursor: pointer;
    border-bottom: 2px solid transparent;
    transition: all 0.2s;
    position: relative;
    top: 1px;
  }}

  .tab-btn:hover {{ color: var(--text); }}

  .tab-btn.active {{
    color: var(--green);
    border-bottom-color: var(--green);
    text-shadow: 0 0 12px rgba(0,255,136,0.5);
  }}

  .tab-btn.sec.active {{
    color: var(--red);
    border-bottom-color: var(--red);
    text-shadow: 0 0 12px rgba(255,51,85,0.5);
  }}

  /* Tab content */
  .tab-panel {{ display: none; padding: 24px 32px 40px; }}
  .tab-panel.active {{ display: block; }}

  /* Section labels */
  .section-label {{
    font-family: 'Orbitron', monospace;
    font-size: 0.65rem;
    letter-spacing: 0.25em;
    color: var(--dimtext);
    margin-bottom: 12px;
    padding-left: 4px;
    border-left: 2px solid var(--border);
    padding-left: 10px;
  }}

  /* Grid layouts */
  .grid-3 {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
    margin-bottom: 16px;
  }}
  .grid-2 {{
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 16px;
    margin-bottom: 16px;
  }}
  .grid-2-1 {{
    display: grid;
    grid-template-columns: 2fr 1fr;
    gap: 16px;
    margin-bottom: 16px;
  }}

  /* Plot cards */
  .plot-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 0;
    overflow: hidden;
    position: relative;
    transition: border-color 0.2s;
  }}

  .plot-card:hover {{ border-color: rgba(0,255,136,0.3); }}

  .plot-card .card-header {{
    padding: 10px 14px 6px;
    border-bottom: 1px solid var(--border);
    font-size: 0.65rem;
    letter-spacing: 0.18em;
    color: var(--dimtext);
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}

  .plot-card.sec-card {{ border-color: rgba(255,51,85,0.2); }}
  .plot-card.sec-card:hover {{ border-color: rgba(255,51,85,0.5); }}
  .plot-card.sec-card .card-header {{ color: rgba(255,51,85,0.6); }}

  /* Slider */
  .slider-container {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 16px 20px;
    margin-bottom: 16px;
    display: flex;
    align-items: center;
    gap: 20px;
  }}

  .slider-label {{
    font-family: 'Orbitron', monospace;
    font-size: 0.68rem;
    letter-spacing: 0.15em;
    color: var(--green);
    white-space: nowrap;
    min-width: 200px;
  }}

  #snr-display {{
    font-family: 'Orbitron', monospace;
    font-size: 1.1rem;
    color: var(--green);
    min-width: 80px;
    text-shadow: 0 0 10px rgba(0,255,136,0.5);
  }}

  #snr-slider {{
    -webkit-appearance: none;
    flex: 1;
    height: 3px;
    background: linear-gradient(90deg, var(--border) 0%, var(--green) 100%);
    border-radius: 2px;
    outline: none;
    cursor: pointer;
  }}

  #snr-slider::-webkit-slider-thumb {{
    -webkit-appearance: none;
    width: 18px;
    height: 18px;
    background: var(--green);
    border-radius: 2px;
    box-shadow: 0 0 12px rgba(0,255,136,0.6);
    cursor: pointer;
  }}

  .ber-readout {{
    font-size: 0.72rem;
    color: var(--dimtext);
    min-width: 200px;
    text-align: right;
  }}

  /* Security summary panel */
  .sec-summary {{
    background: var(--surface);
    border: 1px solid rgba(255,51,85,0.3);
    border-radius: 4px;
    padding: 20px 24px;
    font-size: 0.73rem;
    line-height: 1.9;
  }}

  .sec-summary h3 {{
    font-family: 'Orbitron', monospace;
    color: var(--red);
    font-size: 0.8rem;
    letter-spacing: 0.2em;
    margin-bottom: 14px;
    text-shadow: 0 0 10px rgba(255,51,85,0.4);
  }}

  .finding {{ margin-bottom: 10px; }}
  .finding .attack-name {{ color: var(--amber); font-weight: bold; }}
  .finding .critical {{ color: var(--red); }}
  .finding .safe {{ color: var(--green); }}
  .verdict {{
    margin-top: 16px;
    padding: 12px;
    border: 1px solid rgba(255,51,85,0.4);
    background: rgba(255,51,85,0.05);
    color: var(--red);
    font-family: 'Orbitron', monospace;
    font-size: 0.65rem;
    letter-spacing: 0.12em;
    line-height: 1.8;
  }}

  /* Corner decorations */
  .plot-card::after {{
    content: '';
    position: absolute;
    top: 0; right: 0;
    width: 20px; height: 20px;
    border-top: 1px solid var(--green);
    border-right: 1px solid var(--green);
    opacity: 0.3;
  }}
</style>
</head>
<body>

<header>
  <div class="logo-block">
    <h1>ADS-B SIMULATION SYSTEM</h1>
    <p>AUTOMATIC DEPENDENT SURVEILLANCE — BROADCAST // 1090 MHZ</p>
  </div>
  <div class="status-bar">
    <div class="status-pill green blink">● SIMULATION ACTIVE</div>
    <div class="status-pill amber">150 AIRCRAFT</div>
    <div class="status-pill red">4 VULNERABILITIES FOUND</div>
  </div>
</header>

<nav class="tabs">
  <button class="tab-btn active"     onclick="switchTab('engineering', this)">
    📡 ENGINEERING DASHBOARD
  </button>
  <button class="tab-btn sec"        onclick="switchTab('security', this)">
    🔐 SECURITY ATTACK ANALYSIS
  </button>
  <button class="tab-btn"            onclick="switchTab('animation', this)">
    ✈ LIVE TRAFFIC MAP
  </button>
  <button class="tab-btn"            onclick="switchTab('livetrack', this)">
    🌍 LIVE GLOBAL TRACKING
  </button>
</nav>

<!-- ═══════════════════════════════════════════════════════ ENGINEERING TAB -->
<div id="tab-engineering" class="tab-panel active">

  <div class="section-label">LAYER 1 — RF SIGNAL ANALYSIS</div>

  <!-- SNR Slider -->
  <div class="slider-container">
    <div class="slider-label">SNR THRESHOLD</div>
    <input type="range" id="snr-slider" min="-5" max="20" step="1" value="10"
           oninput="updateBER(this.value)">
    <div id="snr-display">10 dB</div>
    <div class="ber-readout" id="ber-readout">
      SIM BER: — &nbsp;|&nbsp; THEORY BER: —
    </div>
  </div>

  <div class="grid-3">
    <div class="plot-card">
      <div class="card-header">
        <span>BER vs SNR — SIMULATED vs THEORETICAL</span>
        <span>BPSK · erfc(√SNR)</span>
      </div>
      <div id="plot-ber" style="height:280px"></div>
    </div>
    <div class="plot-card">
      <div class="card-header"><span>PPM WAVEFORM — 8 BIT SEQUENCE</span></div>
      <div id="plot-ppm" style="height:280px"></div>
    </div>
    <div class="plot-card">
      <div class="card-header">
        <span>SIGNAL + AWGN</span>
        <span id="awgn-snr-label">SNR = 10 dB</span>
      </div>
      <div id="plot-awgn" style="height:280px"></div>
    </div>
  </div>

  <div class="section-label">LAYER 2 — RF COVERAGE & LINK BUDGET</div>
  <div class="grid-3">
    <div class="plot-card">
      <div class="card-header"><span>RF COVERAGE — LINK BUDGET SNR FIELD</span></div>
      <div id="plot-coverage" style="height:280px"></div>
    </div>
    <div class="plot-card">
      <div class="card-header">
        <span>LINK BUDGET — SNR vs DISTANCE</span>
        <span>MIN DECODE THRESHOLD: 6dB</span>
      </div>
      <div id="plot-linkbudget" style="height:280px"></div>
    </div>
    <div class="plot-card">
      <div class="card-header">
        <span>CHANNEL COLLISION PROBABILITY</span>
        <span>POISSON MODEL · 8 MSG/S</span>
      </div>
      <div id="plot-collision" style="height:280px"></div>
    </div>
  </div>

  <div class="section-label">LAYER 4 — AIRSPACE ANALYTICS</div>
  <div class="grid-3">
    <div class="plot-card">
      <div class="card-header">
        <span>AIRCRAFT DENSITY CLUSTERS</span>
        <span>KMeans k=8 · 150 AIRCRAFT</span>
      </div>
      <div id="plot-clusters" style="height:280px"></div>
    </div>
    <div class="plot-card">
      <div class="card-header"><span>MESSAGES / SECOND OVER TIME</span></div>
      <div id="plot-messages" style="height:280px"></div>
    </div>
    <div class="plot-card">
      <div class="card-header"><span>ALTITUDE DISTRIBUTION</span></div>
      <div id="plot-altitude" style="height:280px"></div>
    </div>
  </div>
</div>

<!-- ═══════════════════════════════════════════════════════ ANIMATION TAB -->
<div id="tab-animation" class="tab-panel">

  <div class="section-label">LAYER 4 — LIVE AIRSPACE SIMULATION · 150 AIRCRAFT · 30 SECONDS</div>

  <!-- Controls bar -->
  <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;
              padding:14px 20px;margin-bottom:14px;display:flex;align-items:center;gap:20px;">

    <button id="play-btn" onclick="togglePlay()"
      style="font-family:'Orbitron',monospace;font-size:.72rem;letter-spacing:.15em;
             padding:8px 24px;background:transparent;border:1px solid var(--green);
             color:var(--green);cursor:pointer;border-radius:2px;
             box-shadow:0 0 10px rgba(0,255,136,.2);transition:all .2s;">
      ▶ PLAY
    </button>

    <button onclick="resetAnim()"
      style="font-family:'Orbitron',monospace;font-size:.72rem;letter-spacing:.15em;
             padding:8px 18px;background:transparent;border:1px solid var(--border);
             color:var(--dimtext);cursor:pointer;border-radius:2px;">
      ↺ RESET
    </button>

    <input type="range" id="time-scrubber" min="0" max="28" step="1" value="0"
      oninput="scrubTo(+this.value)"
      style="-webkit-appearance:none;flex:1;height:3px;outline:none;cursor:pointer;
             background:linear-gradient(90deg,var(--green) 0%,var(--border) 100%);">

    <div id="time-display"
      style="font-family:'Orbitron',monospace;font-size:1rem;color:var(--green);
             min-width:90px;text-shadow:0 0 10px rgba(0,255,136,.5);">
      T = 0s
    </div>

    <div id="anim-stats"
      style="font-size:.68rem;color:var(--dimtext);min-width:180px;text-align:right;">
      AIRCRAFT: 0 · MSG/S: 0
    </div>
  </div>

  <!-- Map + sidebar -->
  <div style="display:grid;grid-template-columns:1fr 280px;gap:14px;">

    <div class="plot-card">
      <div class="card-header">
        <span>AIRSPACE — NORTHEAST US CORRIDOR</span>
        <span id="anim-time-badge">T+0s</span>
      </div>
      <div id="plot-anim" style="height:520px"></div>
    </div>

    <!-- Live sidebar -->
    <div style="display:flex;flex-direction:column;gap:12px;">

      <div style="background:var(--surface);border:1px solid var(--border);
                  border-radius:4px;padding:14px;">
        <div style="font-family:'Orbitron',monospace;font-size:.6rem;
                    letter-spacing:.2em;color:var(--dimtext);margin-bottom:10px;">
          TRAFFIC STATISTICS
        </div>
        <div id="stat-aircraft" style="font-size:.8rem;color:var(--green);
             margin-bottom:6px;">ACTIVE: —</div>
        <div id="stat-avgalt"   style="font-size:.75rem;color:var(--text);
             margin-bottom:4px;">AVG ALT: —</div>
        <div id="stat-avgvel"   style="font-size:.75rem;color:var(--text);
             margin-bottom:4px;">AVG VEL: —</div>
        <div id="stat-maxalt"   style="font-size:.75rem;color:var(--text);">
             MAX ALT: —</div>
      </div>

      <!-- Mini altitude histogram that updates -->
      <div class="plot-card" style="flex:1;">
        <div class="card-header"><span>ALTITUDE SNAPSHOT</span></div>
        <div id="plot-anim-alt" style="height:160px"></div>
      </div>

      <!-- Mini velocity histogram -->
      <div class="plot-card" style="flex:1;">
        <div class="card-header"><span>VELOCITY SNAPSHOT</span></div>
        <div id="plot-anim-vel" style="height:160px"></div>
      </div>

      <!-- Message rate bar -->
      <div style="background:var(--surface);border:1px solid var(--border);
                  border-radius:4px;padding:14px;">
        <div style="font-family:'Orbitron',monospace;font-size:.6rem;
                    letter-spacing:.2em;color:var(--dimtext);margin-bottom:8px;">
          CHANNEL LOAD
        </div>
        <div style="background:#0d0d0d;border-radius:2px;height:10px;overflow:hidden;">
          <div id="channel-bar"
            style="height:100%;background:var(--green);width:0%;
                   transition:width .3s;box-shadow:0 0 8px rgba(0,255,136,.4);">
          </div>
        </div>
        <div id="channel-pct"
          style="font-size:.68rem;color:var(--dimtext);margin-top:6px;">0%</div>
      </div>

    </div>
  </div>
</div>

<!-- ══════════════════════════════════ LIVE GLOBAL TRACKING TAB -->
<div id="tab-livetrack" class="tab-panel">

  <div class="section-label">LIVE GLOBAL ADS-B — CONNECT TO LOCAL MONITORING SERVERS</div>

  <!-- Region selector -->
  <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;
              padding:14px 20px;margin-bottom:14px;display:flex;align-items:center;gap:16px;">
    <button onclick="selectRegion('india',this)"
      style="font-family:'Orbitron',monospace;font-size:.7rem;letter-spacing:.15em;
             padding:8px 20px;background:transparent;border:1px solid var(--green);
             color:var(--green);cursor:pointer;border-radius:2px;" class="rgn-btn active-rgn">
      🇮🇳 INDIA
    </button>
    <button onclick="selectRegion('mideast',this)"
      style="font-family:'Orbitron',monospace;font-size:.7rem;letter-spacing:.15em;
             padding:8px 20px;background:transparent;border:1px solid var(--border);
             color:var(--dimtext);cursor:pointer;border-radius:2px;" class="rgn-btn">
      🕌 MIDDLE EAST
    </button>
    <button onclick="selectRegion('usa',this)"
      style="font-family:'Orbitron',monospace;font-size:.7rem;letter-spacing:.15em;
             padding:8px 20px;background:transparent;border:1px solid var(--border);
             color:var(--dimtext);cursor:pointer;border-radius:2px;" class="rgn-btn">
      🇺🇸 USA
    </button>

    <div style="margin-left:auto;display:flex;gap:20px;font-size:.65rem">
      <div>PORT: <span id="port-badge" style="color:var(--green);font-family:'Orbitron',monospace">8080</span></div>
      <div id="conn-status" style="color:var(--dimtext)">● CHECKING...</div>
    </div>
  </div>

  <!-- Stats row (populated from API) -->
  <div style="display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin-bottom:14px" id="lt-stats">
    <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:10px 12px">
      <div style="font-family:'Orbitron',monospace;font-size:1.3rem;color:var(--green)" id="lt-total">—</div>
      <div style="font-size:.53rem;color:var(--dimtext);letter-spacing:.12em;margin-top:4px">TOTAL AIRCRAFT</div>
    </div>
    <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:10px 12px">
      <div style="font-family:'Orbitron',monospace;font-size:1.3rem;color:var(--green)" id="lt-air">—</div>
      <div style="font-size:.53rem;color:var(--dimtext);letter-spacing:.12em;margin-top:4px">AIRBORNE</div>
    </div>
    <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:10px 12px">
      <div style="font-family:'Orbitron',monospace;font-size:1.3rem;color:var(--green)" id="lt-gnd">—</div>
      <div style="font-size:.53rem;color:var(--dimtext);letter-spacing:.12em;margin-top:4px">ON GROUND</div>
    </div>
    <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:10px 12px">
      <div style="font-family:'Orbitron',monospace;font-size:1.3rem;color:var(--green)" id="lt-alt">—</div>
      <div style="font-size:.53rem;color:var(--dimtext);letter-spacing:.12em;margin-top:4px">AVG ALT (ft)</div>
    </div>
    <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:10px 12px">
      <div style="font-family:'Orbitron',monospace;font-size:1.3rem;color:var(--green)" id="lt-vel">—</div>
      <div style="font-size:.53rem;color:var(--dimtext);letter-spacing:.12em;margin-top:4px">AVG SPEED (kts)</div>
    </div>
    <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:10px 12px">
      <div style="font-family:'Orbitron',monospace;font-size:1.3rem;color:#ff3355" id="lt-anom">—</div>
      <div style="font-size:.53rem;color:var(--dimtext);letter-spacing:.12em;margin-top:4px">ANOMALIES</div>
    </div>
  </div>

  <!-- Main map + anomaly log -->
  <div style="display:grid;grid-template-columns:1fr 340px;gap:14px">

    <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;overflow:hidden">
      <div style="padding:7px 12px 5px;border-bottom:1px solid var(--border);font-size:.58rem;
                  letter-spacing:.14em;color:var(--dimtext);display:flex;justify-content:space-between">
        <span id="lt-map-title">LIVE AIRCRAFT POSITIONS</span>
        <span id="lt-update">—</span>
      </div>
      <div id="lt-map" style="height:480px"></div>
    </div>

    <div style="display:flex;flex-direction:column;gap:12px">

      <!-- Anomaly log -->
      <div style="background:var(--surface);border:1px solid rgba(255,51,85,.25);
                  border-radius:4px;overflow:hidden;flex:1">
        <div style="padding:7px 12px 5px;border-bottom:1px solid rgba(255,51,85,.2);
                    font-size:.58rem;letter-spacing:.14em;color:rgba(255,51,85,.6);
                    display:flex;justify-content:space-between">
          <span>LIVE ANOMALY LOG</span><span id="lt-anom-count">0 FLAGS</span>
        </div>
        <div id="lt-alog" style="max-height:220px;overflow-y:auto;padding:7px">
          <div style="padding:20px;text-align:center;color:var(--green);
                      font-family:'Orbitron',monospace;font-size:.62rem">
            ● START A LIVE SERVER<br>
            <span style="color:var(--dimtext);font-size:.58rem;letter-spacing:.1em">
              python live_india.py<br>python live_middleeast.py<br>python live_america.py
            </span>
          </div>
        </div>
      </div>

      <!-- Airline breakdown -->
      <div style="background:var(--surface);border:1px solid var(--border);border-radius:4px;overflow:hidden">
        <div style="padding:7px 12px 5px;border-bottom:1px solid var(--border);
                    font-size:.58rem;letter-spacing:.14em;color:var(--dimtext)">
          TOP AIRLINES
        </div>
        <div id="lt-airlines" style="padding:8px;font-size:.63rem">
          <div style="color:var(--dimtext);padding:10px">No data yet</div>
        </div>
      </div>

      <!-- Connection info box -->
      <div style="background:var(--surface);border:1px solid var(--border);
                  border-radius:4px;padding:14px;font-size:.62rem;line-height:1.9;color:var(--dimtext)">
        <div style="font-family:'Orbitron',monospace;color:var(--amber);
                    font-size:.6rem;letter-spacing:.15em;margin-bottom:8px">HOW TO USE</div>
        Run servers in separate terminals:<br>
        <span style="color:var(--green)">python live_india.py</span> → :8080<br>
        <span style="color:var(--green)">python live_middleeast.py</span> → :8081<br>
        <span style="color:var(--green)">python live_america.py</span> → :8082<br>
        <br>
        This dashboard fetches live data from whichever server is running.
        <span style="color:var(--amber)">Rate limit: 400 req/day free tier.</span>
      </div>

    </div>
  </div>
</div>

<!-- ═══════════════════════════════════════════════════════ SECURITY TAB -->
<div id="tab-security" class="tab-panel">

  <div class="section-label">ATTACK SURFACE ANALYSIS — ADS-B 1090ES</div>

  <div class="grid-3">
    <div class="plot-card sec-card">
      <div class="card-header"><span>ATTACK 1 — GHOST AIRCRAFT INJECTION</span></div>
      <div id="plot-ghost" style="height:300px"></div>
    </div>
    <div class="plot-card sec-card">
      <div class="card-header"><span>ATTACK 2 — REPLAY ATTACK TIMELINE</span></div>
      <div id="plot-replay" style="height:300px"></div>
    </div>
    <div class="plot-card sec-card">
      <div class="card-header">
        <span>ATTACK 3 — CRC VALIDATION BYPASS</span>
        <span>n=100 ATTEMPTS</span>
      </div>
      <div id="plot-crc" style="height:300px"></div>
    </div>
  </div>

  <div class="grid-2-1">
    <div class="grid-2" style="margin:0">
      <div class="plot-card sec-card">
        <div class="card-header"><span>ATTACK 3 — TAMPER BIT DISTRIBUTION</span></div>
        <div id="plot-tamper" style="height:280px"></div>
      </div>
      <div class="plot-card sec-card">
        <div class="card-header"><span>ATTACK 4 — IDENTITY SPOOFING TRACK</span></div>
        <div id="plot-spoof" style="height:280px"></div>
      </div>
    </div>
    <div class="sec-summary">
      <h3>SECURITY ASSESSMENT REPORT</h3>
      <div class="finding">
        <div class="attack-name">ATTACK 1 — GHOST INJECTION</div>
        <div>Injected: <span class="critical">{len(ghost_data['ghosts'])} fake aircraft</span></div>
        <div>Alongside: {len(ghost_data['real'])} real aircraft</div>
        <div>Detection: <span class="critical">NONE without MLAT</span></div>
      </div>
      <div class="finding">
        <div class="attack-name">ATTACK 2 — REPLAY ATTACK</div>
        <div>Replayed: <span class="critical">{sum(1 for e in replay_events if e['is_replayed'])}/20 messages</span></div>
        <div>Detected: <span class="critical">{sum(1 for e in replay_events if e['detected'])} (0%)</span></div>
        <div>Undetected: <span class="critical">{sum(1 for e in replay_events if e['is_replayed'] and not e['detected'])}</span></div>
      </div>
      <div class="finding">
        <div class="attack-name">ATTACK 3 — CRC BYPASS</div>
        <div>Bypass rate: <span class="critical">100% adversarial</span></div>
        <div>Accidental catch: <span class="safe">{crc_results['tampered_caught']}/100</span></div>
        <div>CRC-24: <span class="critical">NO auth security</span></div>
      </div>
      <div class="finding">
        <div class="attack-name">ATTACK 4 — IDENTITY SPOOFING</div>
        <div>ICAO cloned: <span class="critical">{spoof_data['victim_icao']}</span></div>
        <div>Mitigation: Secondary radar</div>
      </div>
      <div class="verdict">
        VERDICT: ADS-B HAS NO ENCRYPTION,<br>
        NO AUTHENTICATION, NO ANTI-REPLAY<br>
        PROTECTION, AND NO ANTI-SPOOFING.<br>
        ALL ATTACKS SUCCEED WITHOUT DETECTION.
      </div>
    </div>
  </div>
</div>

<script>
// ═══════════════════════════════════════════════════════════════════
// DATA
// ═══════════════════════════════════════════════════════════════════

const SNR_RANGE   = {json.dumps(SNR_RANGE)};
const BERS_SIM    = {json.dumps([float(b) for b in bers_sim])};
const BERS_THEORY = {json.dumps([float(b) for b in bers_theory])};

// PPM waveform
const PPM_BITS = [1,0,1,1,0,0,1,0];
function ppmWave(bits) {{
  let s = [];
  bits.forEach(b => {{
    if (b===1) {{ s.push(1,1,1,1,0,0,0,0); }}
    else       {{ s.push(0,0,0,0,1,1,1,1); }}
  }});
  return s;
}}
const WAVE = ppmWave(PPM_BITS);

// Coverage field
const COV_X      = {json.dumps(X[0].tolist())};
const COV_Y      = {json.dumps([float(r[0]) for r in Y])};
const SNR_FIELD  = {json.dumps([[float(v) if not np.isnan(v) else None for v in row] for row in snr_display.tolist()])};

// Link budget
const LB_DIST   = {json.dumps([r['distance_km'] for r in lb_rows])};
const LB_SNR    = {json.dumps([r['snr_db']      for r in lb_rows])};
const LB_DECODE = {json.dumps([int(int(r['decodable'])) for r in lb_rows])};
// Congestion
const CONG_N    = {json.dumps(list(congestion.keys()))};
const CONG_P    = {json.dumps([float(v) for v in congestion.values()])};

// Traffic clusters
const SNAP_LON  = {json.dumps(snap['lon'].tolist())};
const SNAP_LAT  = {json.dumps(snap['lat'].tolist())};
const SNAP_CLU  = {json.dumps(snap['cluster'].tolist() if 'cluster' in snap.columns else [0]*len(snap))};
const CC_LON    = {json.dumps(cluster_centers[:,1].tolist())};
const CC_LAT    = {json.dumps(cluster_centers[:,0].tolist())};

// Messages over time
const MSG_T     = {json.dumps(tc.index.tolist())};
const MSG_V     = {json.dumps(tc.values.tolist())};

// Altitude
const ALT       = {json.dumps(df['altitude_ft'].tolist())};

// Security data
const REAL_LONS = {json.dumps([a['lon'] for a in ghost_data['real']])};
const REAL_LATS = {json.dumps([a['lat'] for a in ghost_data['real']])};
const GHOST_LONS= {json.dumps([a['lon'] for a in ghost_data['ghosts']])};
const GHOST_LATS= {json.dumps([a['lat'] for a in ghost_data['ghosts']])};
const ORI_T     = {json.dumps(original_times)};
const ORI_IDX   = {json.dumps(list(range(len(replay_events))))};
const REP_UND_T = {json.dumps(replay_undetected_x)};
const REP_UND_I = {json.dumps(replay_undetected_y)};
const REP_DET_T = {json.dumps(replay_detected_x)};
const REP_DET_I = {json.dumps(replay_detected_y)};
const CRC_CATS  = ['Original Valid', 'Adversarial Bypass', 'Accidental Caught'];
const CRC_VALS  = [{crc_results['original_valid']}, {crc_results['tampered_valid']}, {crc_results['tampered_caught']}];
const TAMP_POS  = {json.dumps(crc_results['positions'])};
const REAL_RLON = {json.dumps(real_lons)};
const REAL_RLAT = {json.dumps(real_lats)};
const SPOOF_LON = {json.dumps(spoof_lons)};
const SPOOF_LAT = {json.dumps(spoof_lats)};

// ═══════════════════════════════════════════════════════════════════
// THEME
// ═══════════════════════════════════════════════════════════════════
const LAYOUT_BASE = {{
  paper_bgcolor: '#061410',
  plot_bgcolor:  '#020c06',
  font:          {{ family: 'Share Tech Mono', color: '#c8f0da', size: 10 }},
  margin:        {{ t: 10, b: 40, l: 50, r: 16 }},
  xaxis: {{ gridcolor: '#0f3d2a', linecolor: '#0f3d2a', zerolinecolor: '#0f3d2a' }},
  yaxis: {{ gridcolor: '#0f3d2a', linecolor: '#0f3d2a', zerolinecolor: '#0f3d2a' }},
  legend: {{ bgcolor: 'rgba(6,20,16,0.9)', bordercolor: '#0f3d2a', borderwidth: 1 }},
  hoverlabel: {{ bgcolor: '#061410', bordercolor: '#00ff88',
                 font: {{ family: 'Share Tech Mono', color: '#00ff88' }} }}
}};

function layout(overrides) {{
  return Object.assign({{...LAYOUT_BASE,
    xaxis: {{...LAYOUT_BASE.xaxis}},
    yaxis: {{...LAYOUT_BASE.yaxis}}
  }}, overrides);
}}

const CFG = {{ responsive: true, displayModeBar: false }};

// ═══════════════════════════════════════════════════════════════════
// PLOT: BER vs SNR
// ═══════════════════════════════════════════════════════════════════
function berTraces(snrThreshold) {{
  const logSim    = BERS_SIM.map(b    => Math.log10(Math.max(b,    1e-7)));
  const logTheory = BERS_THEORY.map(b => Math.log10(Math.max(b,    1e-7)));

  const idx = SNR_RANGE.indexOf(snrThreshold);
  const markerColors = SNR_RANGE.map((_,i) =>
    i <= idx ? '#00ff88' : 'rgba(0,255,136,0.2)'
  );

  return [
    {{
      x: SNR_RANGE, y: logSim,
      mode: 'lines+markers',
      name: 'Simulated (Monte Carlo)',
      line: {{ color: '#00e5ff', width: 2 }},
      marker: {{ color: markerColors, size: 7, symbol: 'circle' }},
      hovertemplate: 'SNR: %{{x}} dB<br>BER: 10^%{{y:.2f}}<extra>Simulated</extra>'
    }},
    {{
      x: SNR_RANGE, y: logTheory,
      mode: 'lines',
      name: 'Theoretical ½·erfc(√SNR)',
      line: {{ color: '#ff3355', width: 2, dash: 'dash' }},
      hovertemplate: 'SNR: %{{x}} dB<br>BER: 10^%{{y:.2f}}<extra>Theoretical</extra>'
    }},
    {{
      x: [snrThreshold, snrThreshold],
      y: [-7, 0],
      mode: 'lines',
      name: 'Current SNR',
      line: {{ color: '#ffaa00', width: 1.5, dash: 'dot' }},
      hoverinfo: 'skip'
    }}
  ];
}}

Plotly.newPlot('plot-ber', berTraces(10), layout({{
  yaxis: {{ title: 'log₁₀(BER)', range: [-7.2, 0.2], gridcolor: '#0f3d2a',
            linecolor: '#0f3d2a', zerolinecolor: '#0f3d2a',
            tickvals: [-7,-6,-5,-4,-3,-2,-1,0],
            ticktext: ['10⁻⁷','10⁻⁶','10⁻⁵','10⁻⁴','10⁻³','10⁻²','10⁻¹','10⁰'] }},
  xaxis: {{ title: 'SNR (dB)', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  legend: {{ x: 0.6, y: 0.95, bgcolor: 'rgba(6,20,16,0.9)',
             bordercolor: '#0f3d2a', borderwidth: 1 }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// PLOT: PPM Waveform
// ═══════════════════════════════════════════════════════════════════
Plotly.newPlot('plot-ppm', [{{
  y: WAVE, mode: 'lines',
  line: {{ color: '#00ff88', width: 2, shape: 'hv' }},
  fill: 'tozeroy', fillcolor: 'rgba(0,255,136,0.06)',
  hovertemplate: 'Sample %{{x}}<br>Amplitude: %{{y}}<extra>PPM</extra>'
}}], layout({{
  xaxis: {{ title: 'Sample', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  yaxis: {{ title: 'Amplitude', range: [-0.1, 1.2], gridcolor: '#0f3d2a',
            linecolor: '#0f3d2a', zerolinecolor: '#0f3d2a' }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// PLOT: AWGN (generated in JS)
// ═══════════════════════════════════════════════════════════════════
function awgnSignal(snr_db) {{
  const snrLin = Math.pow(10, snr_db/10);
  const sigPow = WAVE.reduce((s,v)=>s+v*v,0) / WAVE.length;
  const noisePow = sigPow / snrLin;
  const std = Math.sqrt(noisePow);
  return WAVE.map(v => v + (()=>{{
    let u=0,v2=0;
    while(u===0) u=Math.random();
    while(v2===0) v2=Math.random();
    return std * Math.sqrt(-2*Math.log(u)) * Math.cos(2*Math.PI*v2);
  }})());
}}

function plotAWGN(snr_db) {{
  const noisy = awgnSignal(snr_db);
  Plotly.react('plot-awgn', [{{
    y: noisy, mode: 'lines',
    line: {{ color: '#ff6b6b', width: 1.2 }},
    hovertemplate: 'Sample %{{x}}<br>%{{y:.3f}}<extra>SNR='+snr_db+'dB</extra>'
  }}], layout({{
    xaxis: {{ title: 'Sample', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
              zerolinecolor: '#0f3d2a' }},
    yaxis: {{ title: 'Amplitude', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
              zerolinecolor: '#0f3d2a' }}
  }}), CFG);
}}
plotAWGN(10);

// ═══════════════════════════════════════════════════════════════════
// PLOT: Coverage Heatmap
// ═══════════════════════════════════════════════════════════════════
Plotly.newPlot('plot-coverage', [{{
  type: 'heatmap',
  x: COV_X, y: COV_Y, z: SNR_FIELD,
  colorscale: [
    [0.0,  '#1a0a0a'], [0.2, '#7a1a1a'],
    [0.4,  '#cc4400'], [0.6, '#ffaa00'],
    [0.8,  '#88ff44'], [1.0, '#00ff88']
  ],
  colorbar: {{ title: 'SNR dB', tickfont: {{ color:'#c8f0da', size:9 }},
               titlefont: {{ color:'#c8f0da', size:9 }},
               thickness: 12, len: 0.8 }},
  hovertemplate: 'X: %{{x:.0f}} km<br>Y: %{{y:.0f}} km<br>SNR: %{{z:.1f}} dB<extra></extra>',
  zsmooth: 'best'
}}], layout({{
  margin: {{ t:10, b:40, l:50, r:70 }},
  xaxis: {{ title: 'km', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  yaxis: {{ title: 'km', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// PLOT: Link Budget
// ═══════════════════════════════════════════════════════════════════
Plotly.newPlot('plot-linkbudget', [
  {{
    x: LB_DIST, y: LB_SNR,
    type: 'bar',
    marker: {{ color: LB_SNR.map(s => s > 6 ? '#00ff88' : '#ff3355'),
               line: {{ color: '#0f3d2a', width: 1 }} }},
    hovertemplate: '%{{x}} km<br>SNR: %{{y:.1f}} dB<extra></extra>',
    name: 'Link SNR'
  }},
  {{
    x: [LB_DIST[0], LB_DIST[LB_DIST.length-1]],
    y: [6, 6],
    mode: 'lines', name: 'Min Decodable (6dB)',
    line: {{ color: '#ffaa00', dash: 'dash', width: 2 }}
  }}
], layout({{
  xaxis: {{ title: 'Distance (km)', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  yaxis: {{ title: 'SNR (dB)', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  showlegend: true,
  legend: {{ x:0.5, y:0.98, bgcolor:'rgba(6,20,16,0.9)',
             bordercolor:'#0f3d2a', borderwidth:1 }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// PLOT: Collision Probability
// ═══════════════════════════════════════════════════════════════════
Plotly.newPlot('plot-collision', [
  {{
    x: CONG_N, y: CONG_P,
    mode: 'lines+markers',
    line: {{ color: '#da70d6', width: 2.5 }},
    marker: {{ color: '#da70d6', size: 7, symbol: 'square' }},
    fill: 'tozeroy', fillcolor: 'rgba(218,112,214,0.08)',
    hovertemplate: '%{{x}} aircraft<br>P(collision): %{{y:.4f}}<extra></extra>'
  }},
  {{
    x: [CONG_N[0], CONG_N[CONG_N.length-1]],
    y: [0.1, 0.1],
    mode: 'lines', name: '10% Threshold',
    line: {{ color: '#ff3355', dash: 'dash', width: 1.5 }}
  }}
], layout({{
  xaxis: {{ title: '# Aircraft', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  yaxis: {{ title: 'P(collision)', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  showlegend: true,
  legend: {{ x:0.05, y:0.95, bgcolor:'rgba(6,20,16,0.9)',
             bordercolor:'#0f3d2a', borderwidth:1 }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// PLOT: Aircraft Clusters
// ═══════════════════════════════════════════════════════════════════
Plotly.newPlot('plot-clusters', [
  {{
    x: SNAP_LON, y: SNAP_LAT,
    mode: 'markers',
    marker: {{
      color: SNAP_CLU,
      colorscale: 'Turbo',
      size: 7, opacity: 0.8,
      line: {{ color: 'rgba(0,0,0,0.3)', width: 0.5 }}
    }},
    hovertemplate: 'Lon: %{{x:.2f}}<br>Lat: %{{y:.2f}}<br>Cluster: %{{marker.color}}<extra></extra>',
    name: 'Aircraft'
  }},
  {{
    x: CC_LON, y: CC_LAT,
    mode: 'markers',
    marker: {{ symbol: 'star', size: 16, color: '#ff3355',
               line: {{ color: '#ffaa00', width: 1 }} }},
    name: 'Cluster Centers',
    hovertemplate: 'Center<br>Lon: %{{x:.2f}}<br>Lat: %{{y:.2f}}<extra></extra>'
  }}
], layout({{
  xaxis: {{ title: 'Longitude', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  yaxis: {{ title: 'Latitude', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  legend: {{ x:0.02, y:0.98, bgcolor:'rgba(6,20,16,0.9)',
             bordercolor:'#0f3d2a', borderwidth:1 }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// PLOT: Messages over time
// ═══════════════════════════════════════════════════════════════════
Plotly.newPlot('plot-messages', [{{
  x: MSG_T, y: MSG_V, mode: 'lines',
  line: {{ color: '#ffaa00', width: 2.5 }},
  fill: 'tozeroy', fillcolor: 'rgba(255,170,0,0.07)',
  hovertemplate: 't=%{{x}}s<br>%{{y}} messages<extra></extra>'
}}], layout({{
  xaxis: {{ title: 'Time (s)', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  yaxis: {{ title: 'Messages', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// PLOT: Altitude histogram
// ═══════════════════════════════════════════════════════════════════
Plotly.newPlot('plot-altitude', [{{
  x: ALT, type: 'histogram', nbinsx: 30,
  marker: {{ color: '#4682b4', line: {{ color: '#0f3d2a', width: 1 }} }},
  hovertemplate: 'Alt: %{{x}}<br>Count: %{{y}}<extra></extra>'
}}], layout({{
  xaxis: {{ title: 'Altitude (ft)', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }},
  yaxis: {{ title: 'Count', gridcolor: '#0f3d2a', linecolor: '#0f3d2a',
            zerolinecolor: '#0f3d2a' }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// SECURITY PLOTS
// ═══════════════════════════════════════════════════════════════════

// Ghost injection
Plotly.newPlot('plot-ghost', [
  {{
    x: REAL_LONS, y: REAL_LATS, mode: 'markers', name: 'Real Aircraft',
    marker: {{ color: '#00ff88', size: 9, symbol: 'circle',
               line: {{ color: '#00aa55', width: 1 }} }},
    hovertemplate: 'REAL<br>Lon: %{{x:.2f}}<br>Lat: %{{y:.2f}}<extra></extra>'
  }},
  {{
    x: GHOST_LONS, y: GHOST_LATS, mode: 'markers', name: 'Ghost Injected',
    marker: {{ color: '#ff3355', size: 14, symbol: 'x',
               line: {{ color: '#ff3355', width: 2 }} }},
    hovertemplate: '⚠ GHOST<br>Lon: %{{x:.2f}}<br>Lat: %{{y:.2f}}<extra></extra>'
  }}
], layout({{
  margin: {{ t:10, b:40, l:50, r:16 }},
  xaxis: {{ title: 'Longitude', gridcolor: '#1e0a0a', linecolor: '#3d0f0f',
            zerolinecolor: '#3d0f0f' }},
  yaxis: {{ title: 'Latitude', gridcolor: '#1e0a0a', linecolor: '#3d0f0f',
            zerolinecolor: '#3d0f0f' }},
  legend: {{ x:0.02, y:0.98, bgcolor:'rgba(6,2,2,0.9)',
             bordercolor:'#3d0f0f', borderwidth:1 }}
}}), CFG);

// Replay timeline
Plotly.newPlot('plot-replay', [
  {{
    x: ORI_T, y: ORI_IDX, mode: 'markers', name: 'Original',
    marker: {{ color: '#00ff88', size: 8, symbol: 'circle' }},
    hovertemplate: 'ORIGINAL<br>t=%{{x:.1f}}s<br>msg #%{{y}}<extra></extra>'
  }},
  {{
    x: REP_UND_T, y: REP_UND_I, mode: 'markers', name: 'Replayed (undetected)',
    marker: {{ color: '#ff3355', size: 12, symbol: 'diamond' }},
    hovertemplate: '⚠ REPLAYED — UNDETECTED<br>t=%{{x:.1f}}s<br>msg #%{{y}}<extra></extra>'
  }},
  {{
    x: REP_DET_T, y: REP_DET_I, mode: 'markers', name: 'Replayed (detected)',
    marker: {{ color: '#ffaa00', size: 12, symbol: 'diamond' }},
    hovertemplate: '✓ REPLAYED — DETECTED<br>t=%{{x:.1f}}s<br>msg #%{{y}}<extra></extra>'
  }}
], layout({{
  margin: {{ t:10, b:40, l:50, r:16 }},
  xaxis: {{ title: 'Time (s)', gridcolor: '#1e0a0a', linecolor: '#3d0f0f',
            zerolinecolor: '#3d0f0f' }},
  yaxis: {{ title: 'Message index', gridcolor: '#1e0a0a', linecolor: '#3d0f0f',
            zerolinecolor: '#3d0f0f' }},
  legend: {{ x:0.02, y:0.98, bgcolor:'rgba(6,2,2,0.9)',
             bordercolor:'#3d0f0f', borderwidth:1 }}
}}), CFG);

// CRC bar chart
Plotly.newPlot('plot-crc', [{{
  x: CRC_CATS, y: CRC_VALS, type: 'bar',
  marker: {{
    color: ['#00ff88','#ff3355','#ffaa00'],
    line: {{ color: '#0d0d0d', width: 1 }}
  }},
  hovertemplate: '%{{x}}<br>Count: %{{y}}<extra></extra>',
  text: CRC_VALS.map(v => v+'/100<br>('+Math.round(v)+'%)'),
  textposition: 'outside',
  textfont: {{ color: '#c8f0da', size: 10 }}
}}], layout({{
  margin: {{ t:10, b:60, l:50, r:16 }},
  xaxis: {{ gridcolor: '#1e0a0a', linecolor: '#3d0f0f', zerolinecolor: '#3d0f0f' }},
  yaxis: {{ title: 'Count', range: [0,120], gridcolor: '#1e0a0a',
            linecolor: '#3d0f0f', zerolinecolor: '#3d0f0f' }},
  showlegend: false
}}), CFG);

// Tamper bit histogram
function buildTamperHist(positions) {{
  const counts = new Array(22).fill(0);
  const binSize = 4;
  positions.forEach(p => {{
    const bin = Math.min(Math.floor(p/binSize), 21);
    counts[bin]++;
  }});
  const centers = counts.map((_,i) => i*binSize + binSize/2);
  return {{ centers, counts }};
}}
const th = buildTamperHist(TAMP_POS);

Plotly.newPlot('plot-tamper', [
  {{ x: th.centers, y: th.counts, type: 'bar',
     marker: {{ color: '#ff3355', opacity: 0.85, line: {{ color: '#0d0d0d', width: 0.5 }} }},
     hovertemplate: 'Bit ~%{{x}}<br>Count: %{{y}}<extra></extra>',
     name: 'Tamper count'
  }},
  {{ x: [4], y: [0], type: 'bar', marker: {{ color: 'rgba(0,229,255,0.15)' }},
     name: 'DF (0–7)', showlegend: true }},
  {{ x: [20], y: [0], type: 'bar', marker: {{ color: 'rgba(255,170,0,0.15)' }},
     name: 'ICAO (8–31)', showlegend: true }},
  {{ x: [60], y: [0], type: 'bar', marker: {{ color: 'rgba(218,112,214,0.15)' }},
     name: 'ME payload (32–87)', showlegend: true }}
], layout({{
  margin: {{ t:10, b:40, l:50, r:16 }},
  barmode: 'overlay',
  xaxis: {{ title: 'Bit Position (0–87)', range:[0,90],
            gridcolor:'#1e0a0a', linecolor:'#3d0f0f', zerolinecolor:'#3d0f0f' }},
  yaxis: {{ title: 'Count', gridcolor:'#1e0a0a',
            linecolor:'#3d0f0f', zerolinecolor:'#3d0f0f' }},
  legend: {{ x:0.4, y:0.98, bgcolor:'rgba(6,2,2,0.9)',
             bordercolor:'#3d0f0f', borderwidth:1 }}
}}), CFG);

// Identity spoofing track
Plotly.newPlot('plot-spoof', [
  {{
    x: REAL_RLON, y: REAL_RLAT, mode: 'lines+markers', name: 'Real A00005',
    line: {{ color: '#00ff88', width: 2.5 }},
    marker: {{ color: '#00ff88', size: 5 }},
    hovertemplate: 'REAL A00005<br>Lon: %{{x:.2f}}<br>Lat: %{{y:.2f}}<extra></extra>'
  }},
  {{
    x: SPOOF_LON, y: SPOOF_LAT, mode: 'lines+markers', name: '⚠ Spoofed A00005',
    line: {{ color: '#ff3355', width: 2.5, dash: 'dash' }},
    marker: {{ color: '#ff3355', size: 5, symbol: 'x' }},
    hovertemplate: '⚠ SPOOFED A00005<br>Lon: %{{x:.2f}}<br>Lat: %{{y:.2f}}<extra></extra>'
  }},
  {{
    x: [REAL_RLON[REAL_RLON.length-1], SPOOF_LON[SPOOF_LON.length-1]],
    y: [REAL_RLAT[REAL_RLAT.length-1], SPOOF_LAT[SPOOF_LAT.length-1]],
    mode: 'lines', name: 'Divergence',
    line: {{ color: 'white', dash: 'dot', width: 1.2 }},
    hoverinfo: 'skip'
  }}
], layout({{
  margin: {{ t:10, b:40, l:50, r:16 }},
  xaxis: {{ title: 'Longitude', gridcolor:'#1e0a0a',
            linecolor:'#3d0f0f', zerolinecolor:'#3d0f0f' }},
  yaxis: {{ title: 'Latitude', gridcolor:'#1e0a0a',
            linecolor:'#3d0f0f', zerolinecolor:'#3d0f0f' }},
  legend: {{ x:0.02, y:0.98, bgcolor:'rgba(6,2,2,0.9)',
             bordercolor:'#3d0f0f', borderwidth:1 }}
}}), CFG);

// ═══════════════════════════════════════════════════════════════════
// ANIMATION DATA
// ═══════════════════════════════════════════════════════════════════
const FRAMES = {json.dumps(frames_data)};
const FRAME_KEYS = Object.keys(FRAMES).map(Number).sort((a,b)=>a-b);

// ── Init animation map ────────────────────────────────────────────
const animLayout = layout({{
  margin: {{t:8, b:40, l:50, r:14}},
  xaxis: {{title:'Longitude', range:[-82,-68],
           gridcolor:'#0f3d2a', linecolor:'#0f3d2a', zerolinecolor:'#0f3d2a'}},
  yaxis: {{title:'Latitude',  range:[33,47],
           gridcolor:'#0f3d2a', linecolor:'#0f3d2a', zerolinecolor:'#0f3d2a'}},
  showlegend: false
}});

Plotly.newPlot('plot-anim', [
  {{
    x:[], y:[], mode:'markers+text',
    marker:{{color:'#00ff88', size:8, symbol:'triangle-up',
             line:{{color:'#00aa55', width:1}}}},
    text:[], textposition:'top center',
    textfont:{{color:'rgba(0,255,136,0.6)', size:8}},
    hovertemplate:'<b>%{{text}}</b><br>Lon:%{{x:.2f}} Lat:%{{y:.2f}}<extra></extra>'
  }},
  {{
    x:[], y:[], mode:'markers',
    marker:{{color:'rgba(0,255,136,0.15)', size:4, symbol:'circle'}},
    hoverinfo:'skip'
  }}
], animLayout, CFG);

// Mini histograms
const miniLayout = {{
  paper_bgcolor:'#061410', plot_bgcolor:'#020c06',
  font:{{family:'Share Tech Mono', color:'#c8f0da', size:8}},
  margin:{{t:4, b:28, l:32, r:8}},
  xaxis:{{gridcolor:'#0f3d2a', linecolor:'#0f3d2a', zerolinecolor:'#0f3d2a', tickfont:{{size:7}}}},
  yaxis:{{gridcolor:'#0f3d2a', linecolor:'#0f3d2a', zerolinecolor:'#0f3d2a', tickfont:{{size:7}}}}
}};

Plotly.newPlot('plot-anim-alt', [{{
  x:[], type:'histogram', nbinsx:15,
  marker:{{color:'#4682b4', line:{{color:'#0f3d2a', width:0.5}}}}
}}], miniLayout, CFG);

Plotly.newPlot('plot-anim-vel', [{{
  x:[], type:'histogram', nbinsx:15,
  marker:{{color:'#da70d6', line:{{color:'#0f3d2a', width:0.5}}}}
}}], miniLayout, CFG);

// ── Trail storage ──────────────────────────────────────────────────
const trailLength = 5;
let trailLons = [], trailLats = [];

// ── Animation state ────────────────────────────────────────────────
let animFrame   = 0;
let animPlaying = false;
let animTimer   = null;

function renderFrame(t) {{
  const f = FRAMES[t];
  if (!f || !f.lons || f.lons.length === 0) return;

  // Update trail
  if (trailLons.length >= trailLength) {{
    trailLons.shift(); trailLats.shift();
  }}
  const prevFrame = FRAMES[Math.max(0, t - 1)];
  if (prevFrame && prevFrame.lons) {{
    trailLons.push([...prevFrame.lons]);
    trailLats.push([...prevFrame.lats]);
  }}
  const flatTrailLon = trailLons.flat();
  const flatTrailLat = trailLats.flat();

  // Color by altitude
  const maxAlt = Math.max(...f.alts, 1);
  const colors = f.alts.map(a => {{
    const pct = a / maxAlt;
    const g   = Math.round(180 + pct * 75);
    const b   = Math.round(255 - pct * 200);
    return `rgb(0,${{g}},${{b}})`;
  }});

  // Size by velocity
  const maxVel = Math.max(...f.vels, 1);
  const sizes  = f.vels.map(v => 6 + (v / maxVel) * 8);

  Plotly.restyle('plot-anim', {{
    x:              [f.lons,       flatTrailLon],
    y:              [f.lats,       flatTrailLat],
    'marker.color': [colors,       'rgba(0,255,136,0.12)'],
    'marker.size':  [sizes,        new Array(flatTrailLon.length).fill(3)],
    text:           [f.icaos,      []]
  }}, [0, 1]);

  // Mini histograms
  Plotly.restyle('plot-anim-alt', {{'x': [f.alts]}}, [0]);
  Plotly.restyle('plot-anim-vel', {{'x': [f.vels]}}, [0]);

  // Sidebar stats
  const avgAlt  = Math.round(f.alts.reduce((a,b)=>a+b,0) / f.alts.length);
  const avgVel  = Math.round(f.vels.reduce((a,b)=>a+b,0) / f.vels.length);
  const maxAlt2 = Math.max(...f.alts);
  document.getElementById('stat-aircraft').textContent = `ACTIVE: ${{f.lons.length}} aircraft`;
  document.getElementById('stat-avgalt').textContent   = `AVG ALT: ${{avgAlt.toLocaleString()}} ft`;
  document.getElementById('stat-avgvel').textContent   = `AVG VEL: ${{avgVel}} kts`;
  document.getElementById('stat-maxalt').textContent   = `MAX ALT: ${{maxAlt2.toLocaleString()}} ft`;

  // Channel load bar
  const load = Math.min(100, Math.round((f.lons.length * 8) / 83.33));
  const bar  = document.getElementById('channel-bar');
  bar.style.width      = load + '%';
  bar.style.background = load > 80 ? '#ff3355' : load > 50 ? '#ffaa00' : '#00ff88';
  document.getElementById('channel-pct').textContent =
    `${{load}}% CAPACITY · ${{f.lons.length * 8}} MSG/S`;

  // Time
  document.getElementById('time-display').textContent    = `T = ${{t}}s`;
  document.getElementById('anim-time-badge').textContent = `T+${{t}}s`;
  document.getElementById('time-scrubber').value         = t;
  const pct = (t / 28) * 100;
  document.getElementById('time-scrubber').style.background =
    `linear-gradient(90deg, #00ff88 ${{pct}}%, #0f3d2a ${{pct}}%)`;
}}

function stepAnim() {{
  renderFrame(animFrame);
  animFrame = (animFrame + 1) % 29;
  if (animFrame === 0) {{ trailLons = []; trailLats = []; }}
}}

function togglePlay() {{
  animPlaying = !animPlaying;
  const btn = document.getElementById('play-btn');
  if (animPlaying) {{
    btn.textContent       = '⏸ PAUSE';
    btn.style.borderColor = '#ffaa00';
    btn.style.color       = '#ffaa00';
    animTimer = setInterval(stepAnim, 400);
  }} else {{
    btn.textContent       = '▶ PLAY';
    btn.style.borderColor = '#00ff88';
    btn.style.color       = '#00ff88';
    clearInterval(animTimer);
  }}
}}

function scrubTo(t) {{
  animFrame = t; trailLons = []; trailLats = [];
  renderFrame(t);
}}

function resetAnim() {{
  if (animPlaying) togglePlay();
  animFrame = 0; trailLons = []; trailLats = [];
  renderFrame(0);
}}

// Render frame 0 on load (deferred so Plotly finishes init)
setTimeout(() => renderFrame(0), 300);

// ═══════════════════════════════════════════════════════════════════
// LIVE GLOBAL TRACKING
// ═══════════════════════════════════════════════════════════════════
const REGION_PORTS = {{ india: 8080, mideast: 8081, usa: 8082 }};
const REGION_GEO   = {{
  india:   {{ lonaxis:{{range:[62,100]}},  lataxis:{{range:[4,40]}}  }},
  mideast: {{ lonaxis:{{range:[28,68]}},   lataxis:{{range:[10,43]}} }},
  usa:     {{ lonaxis:{{range:[-128,-65]}},lataxis:{{range:[23,52]}} }},
}};
const REGION_TITLES = {{
  india:'INDIA AIRSPACE', mideast:'MIDDLE EAST AIRSPACE', usa:'USA AIRSPACE'
}};

let ltRegion  = 'india';
let ltTimer   = null;

// Init live tracking map (empty)
Plotly.newPlot('lt-map', [
  {{ type:'scattergeo', mode:'markers', lat:[], lon:[], text:[],
    marker:{{ color:[], size:8, opacity:.88,
      colorscale:[[0,'#0033cc'],[.4,'#00aaff'],[.7,'#00ff88'],[1,'#ff6600']],
      colorbar:{{ title:'Alt ft',thickness:10,len:.65,
        tickfont:{{color:'#c8f0da',size:8}},titlefont:{{color:'#c8f0da',size:8}} }} }},
    hoverinfo:'text', name:'Aircraft' }},
  {{ type:'scattergeo', mode:'markers', lat:[], lon:[], text:[],
    marker:{{ color:'#ff3355',size:18,symbol:'x',line:{{color:'white',width:2}} }},
    hoverinfo:'text', name:'Anomaly', showlegend:false }}
], {{
  paper_bgcolor:'#061410',
  geo:{{ bgcolor:'#020c06', showland:true, landcolor:'#030f07',
    showocean:true, oceancolor:'#020808',
    showcoastlines:true, coastlinecolor:'#0f3d2a',
    showcountries:true, countrycolor:'#0f3d2a',
    showlakes:false, showframe:false,
    projection:{{type:'mercator'}},
    lonaxis:{{range:[62,100]}}, lataxis:{{range:[4,40]}} }},
  margin:{{t:0,b:0,l:0,r:0}},
  legend:{{bgcolor:'rgba(6,20,16,0.9)',bordercolor:'#0f3d2a',borderwidth:1}},
  hoverlabel:{{bgcolor:'#061410',bordercolor:'#00ff88',
               font:{{family:'Share Tech Mono',color:'#00ff88'}}}},
}}, {{responsive:true, displayModeBar:false}});

function selectRegion(region, btn) {{
  ltRegion = region;
  document.querySelectorAll('.rgn-btn').forEach(b => {{
    b.style.borderColor = 'var(--border)';
    b.style.color = 'var(--dimtext)';
  }});
  btn.style.borderColor = 'var(--green)';
  btn.style.color = 'var(--green)';
  document.getElementById('port-badge').textContent = REGION_PORTS[region];
  document.getElementById('lt-map-title').textContent = REGION_TITLES[region] + ' — LIVE POSITIONS';
  // Update map geo range
  const geo = REGION_GEO[region];
  Plotly.relayout('lt-map', {{
    'geo.lonaxis.range': geo.lonaxis.range,
    'geo.lataxis.range': geo.lataxis.range,
  }});
  fetchLiveData();
}}

async function fetchLiveData() {{
  const port = REGION_PORTS[ltRegion];
  const statusEl = document.getElementById('conn-status');
  try {{
    const resp = await fetch(`http://localhost:${{port}}/api/data`, {{signal: AbortSignal.timeout(4000)}});
    const d    = await resp.json();
    statusEl.textContent = '● CONNECTED';
    statusEl.style.color = '#00ff88';
    updateLiveTrack(d);
  }} catch(e) {{
    statusEl.textContent = '● SERVER OFFLINE';
    statusEl.style.color = '#ff3355';
    document.getElementById('lt-update').textContent = `Start: python live_${{ltRegion}}.py`;
  }}
}}

function updateLiveTrack(d) {{
  if (!d) return;
  const ac   = d.aircraft  || [];
  const anom = d.anomalies || [];
  const st   = d.stats     || {{}};
  const air  = ac.filter(a => !a.on_ground);

  // Stats
  document.getElementById('lt-total').textContent = st.total    || ac.length;
  document.getElementById('lt-air').textContent   = st.airborne || '—';
  document.getElementById('lt-gnd').textContent   = st.on_ground|| '—';
  document.getElementById('lt-alt').textContent   = st.avg_alt  ? st.avg_alt.toLocaleString() : '—';
  document.getElementById('lt-vel').textContent   = st.avg_vel  || '—';
  document.getElementById('lt-anom').textContent  = anom.length;
  document.getElementById('lt-update').textContent= 'UPDATED ' + d.last_update;
  document.getElementById('lt-anom-count').textContent = anom.length + ' FLAGS';

  // Map
  const anomSet = new Set(anom.map(a => a.icao));
  Plotly.restyle('lt-map', {{
    lat:  [air.map(a => a.lat)],
    lon:  [air.map(a => a.lon)],
    'marker.color': [air.map(a => a.alt_ft)],
    'marker.size':  [air.map(a => anomSet.has(a.icao) ? 16 : 8)],
    text: [air.map(a =>
      '<b>' + a.callsign + '</b> [' + a.icao + ']<br>' +
      a.airline + '<br>' +
      'Alt: ' + a.alt_ft.toLocaleString() + ' ft · ' + a.vel_kts + ' kts' +
      (anomSet.has(a.icao) ? '<br><b>⚠ ANOMALY</b>' : '')
    )],
  }}, [0]);
  const ap = anom.filter(x => x.lat);
  Plotly.restyle('lt-map', {{
    lat: [ap.map(a => a.lat)], lon: [ap.map(a => a.lon)],
    text:[ap.map(a => '⚠ ' + a.type + ': ' + a.icao)],
  }}, [1]);

  // Anomaly log
  const alog = document.getElementById('lt-alog');
  if (!anom.length) {{
    alog.innerHTML = '<div style="padding:14px;text-align:center;color:var(--green);'
      +'font-family:Orbitron,monospace;font-size:.62rem">✓ NO ANOMALIES DETECTED</div>';
  }} else {{
    alog.innerHTML = anom.map(a =>
      '<div style="padding:7px 10px;border-left:3px solid '+a.color+';border-radius:2px;'
      +'margin-bottom:5px;background:rgba(0,0,0,.2);font-size:.62rem;line-height:1.7">'
      +'<div style="font-family:Orbitron,monospace;font-size:.57rem;color:'+a.color+'">'
      +(a.icon||'⚠')+' '+a.type+'</div>'
      +'<div style="color:#00e5ff">'+a.callsign+' ['+a.icao+']</div>'
      +'<div style="color:var(--dimtext);font-size:.6rem">'+a.detail+'</div></div>'
    ).join('');
  }}

  // Airlines table
  if (st.top_airlines && st.top_airlines.length) {{
    document.getElementById('lt-airlines').innerHTML =
      '<table style="width:100%;font-size:.63rem;border-collapse:collapse">' +
      st.top_airlines.map(x =>
        '<tr><td style="padding:4px 9px"><span style="width:8px;height:8px;border-radius:50%;'
        +'display:inline-block;margin-right:6px;background:'+(x[2]||'#888')+'"></span>'+x[0]+'</td>'
        +'<td style="text-align:right;color:var(--green);padding:4px 9px">'+x[1]+'</td></tr>'
      ).join('') + '</table>';
  }}
}}

// Auto-refresh every 60s when on this tab
function startLiveRefresh() {{
  if (ltTimer) clearInterval(ltTimer);
  fetchLiveData();
  ltTimer = setInterval(fetchLiveData, 60000);
}}
function stopLiveRefresh() {{
  if (ltTimer) {{ clearInterval(ltTimer); ltTimer = null; }}
}}
// ═══════════════════════════════════════════════════════════════════
// SNR SLIDER LIVE UPDATE
// ═══════════════════════════════════════════════════════════════════
function updateBER(snrVal) {{
  const snr = parseInt(snrVal);
  document.getElementById('snr-display').textContent = snr + ' dB';
  document.getElementById('awgn-snr-label').textContent = 'SNR = ' + snr + ' dB';

  // Update BER traces
  const traces = berTraces(snr);
  Plotly.react('plot-ber', traces, layout({{
    yaxis: {{ title: 'log₁₀(BER)', range:[-7.2, 0.2], gridcolor:'#0f3d2a',
              linecolor:'#0f3d2a', zerolinecolor:'#0f3d2a',
              tickvals:[-7,-6,-5,-4,-3,-2,-1,0],
              ticktext:['10⁻⁷','10⁻⁶','10⁻⁵','10⁻⁴','10⁻³','10⁻²','10⁻¹','10⁰'] }},
    xaxis: {{ title:'SNR (dB)', gridcolor:'#0f3d2a',
              linecolor:'#0f3d2a', zerolinecolor:'#0f3d2a' }},
    legend: {{ x:0.6, y:0.95, bgcolor:'rgba(6,20,16,0.9)',
               bordercolor:'#0f3d2a', borderwidth:1 }}
  }}), CFG);

  // Update AWGN plot with new noise level
  plotAWGN(snr);

  // Update readout
  const idx = SNR_RANGE.indexOf(snr);
  const simBER    = idx >= 0 ? BERS_SIM[idx]    : '—';
  const theoryBER = idx >= 0 ? BERS_THEORY[idx] : '—';
  document.getElementById('ber-readout').innerHTML =
    'SIM BER: ' + (typeof simBER === 'number' ? simBER.toExponential(2) : '—') +
    ' &nbsp;|&nbsp; THEORY: ' + (typeof theoryBER === 'number' ? theoryBER.toExponential(2) : '—');
}}

// Init readout
updateBER(10);

// ═══════════════════════════════════════════════════════════════════
// TAB SWITCHING
// ═══════════════════════════════════════════════════════════════════
function switchTab(name, btn) {{
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  btn.classList.add('active');
  setTimeout(() => window.dispatchEvent(new Event('resize')), 60);
  if (name === 'animation') renderFrame(animFrame);
  if (name === 'livetrack') startLiveRefresh();
  else stopLiveRefresh();
}}
</script>
</body>
</html>"""

os.makedirs("output", exist_ok=True)
out_path = os.path.join("output", "adsb_interactive.html")
with open(out_path, "w", encoding="utf-8") as f:
    f.write(HTML)

print(f"\n✓ Interactive dashboard saved → {out_path}")
print("  Open in any browser. No server needed.")
print(f"  File size: {os.path.getsize(out_path) / 1024:.0f} KB")