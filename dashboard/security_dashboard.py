import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D

def plot_security_dashboard(ghost_data, replay_events,
                             crc_results, spoof_data):

    fig = plt.figure(figsize=(22, 16))
    fig.patch.set_facecolor('#0d1117')
    fig.suptitle("ADS-B Security Attack Dashboard",
                 fontsize=20, fontweight='bold', color='#ff4444', y=0.98)

    gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.45, wspace=0.38)

    label_kw = dict(color='white', fontsize=9)
    title_kw = dict(color='#ff4444', fontsize=11, fontweight='bold')

    def style(ax, title, xlabel, ylabel):
        ax.set_facecolor('#0d1117')
        ax.set_title(title, **title_kw)
        ax.set_xlabel(xlabel, **label_kw)
        ax.set_ylabel(ylabel, **label_kw)
        ax.tick_params(colors='white', labelsize=8)
        for spine in ax.spines.values():
            spine.set_edgecolor('#ff4444')
        ax.grid(True, color='#1e2a38', linewidth=0.5)

    # ── Panel 1: Ghost Injection Map ──────────────────────────────────────────
    ax1 = fig.add_subplot(gs[0, 0])

    real   = ghost_data["real"]
    ghosts = ghost_data["ghosts"]

    real_lats = [a["lat"] for a in real]
    real_lons = [a["lon"] for a in real]
    g_lats    = [a["lat"] for a in ghosts]
    g_lons    = [a["lon"] for a in ghosts]

    ax1.scatter(real_lons, real_lats, c='#00ff88', s=40, zorder=3,
                label=f'Real aircraft ({len(real)})', marker='o')
    ax1.scatter(g_lons, g_lats, c='#ff4444', s=120, zorder=4,
                label=f'Ghost injected ({len(ghosts)})', marker='X')

    # Draw "ghost signal" halos
    for glon, glat in zip(g_lons, g_lats):
        circle = plt.Circle((glon, glat), 0.4, color='#ff4444',
                             alpha=0.15, zorder=2)
        ax1.add_patch(circle)

    ax1.legend(fontsize=7, facecolor='#161b22', labelcolor='white',
               loc='upper right')
    style(ax1, "ATTACK 1 — Ghost Aircraft Injection",
          "Longitude", "Latitude")

    # ── Panel 2: Replay Attack Timeline ──────────────────────────────────────
    ax2 = fig.add_subplot(gs[0, 1])

    for i, ev in enumerate(replay_events):
        ct = ev["capture_time"]
        # Original transmission
        ax2.scatter(ct, i, c='#00ff88', s=30, zorder=3)

        if ev["is_replayed"]:
            rt = ev["replay_time"]
            color = '#ff4444' if not ev["detected"] else '#ffaa00'
            ax2.scatter(rt, i, c=color, s=60, marker='D', zorder=4)
            ax2.plot([ct, rt], [i, i], color='#ff4444',
                     alpha=0.3, linewidth=1, linestyle='--')

    legend_elements = [
        Line2D([0], [0], marker='o',  color='w', markerfacecolor='#00ff88',
               markersize=7, label='Original message'),
        Line2D([0], [0], marker='D',  color='w', markerfacecolor='#ff4444',
               markersize=7, label='Replayed (undetected)'),
        Line2D([0], [0], marker='D',  color='w', markerfacecolor='#ffaa00',
               markersize=7, label='Replayed (detected)'),
    ]
    ax2.legend(handles=legend_elements, fontsize=7,
               facecolor='#161b22', labelcolor='white')
    style(ax2, "ATTACK 2 — Replay Attack Timeline",
          "Time (s)", "Message index")

    # ── Panel 3: CRC Attack Analysis ──────────────────────────────────────────
    ax3 = fig.add_subplot(gs[0, 2])

    total = len(crc_results["positions"])
    categories = ['Original\nValid', 'Adversarial\nTamper Passes',
                  'Accidental\nFlip Caught']
    values     = [crc_results["original_valid"],
                  crc_results["tampered_valid"],
                  crc_results["tampered_caught"]]
    colors_bar = ['#00ff88', '#ff4444', '#ffaa00']

    bars = ax3.bar(categories, values, color=colors_bar,
                   edgecolor='#30363d', width=0.5)

    for bar, val in zip(bars, values):
        ax3.text(bar.get_x() + bar.get_width() / 2,
                 bar.get_height() + 0.5,
                 f'{val}/{total}\n({100*val/total:.0f}%)',
                 ha='center', va='bottom', color='white', fontsize=8)

    ax3.set_ylim(0, total * 1.2)
    style(ax3, "ATTACK 3 — CRC Validation Bypass",
          "Attack Type", "Count")

    # ── Panel 4: Tamper Position Heatmap ─────────────────────────────────────
    ax4 = fig.add_subplot(gs[1, 0])

    positions = crc_results["positions"]
    # Show which bit positions were most tampered
    counts, edges = np.histogram(positions, bins=22, range=(0, 88))
    bin_centers = (edges[:-1] + edges[1:]) / 2

    ax4.bar(bin_centers, counts, width=3.5, color='#ff4444',
            alpha=0.8, edgecolor='#0d1117')
    ax4.axvspan(0,  8,  alpha=0.1, color='cyan',   label='DF field (bits 0–7)')
    ax4.axvspan(8,  32, alpha=0.1, color='yellow', label='ICAO field (bits 8–31)')
    ax4.axvspan(32, 88, alpha=0.1, color='magenta',label='Payload ME (bits 32–87)')
    ax4.legend(fontsize=6, facecolor='#161b22', labelcolor='white')
    style(ax4, "ATTACK 3 — Tampered Bit Position Distribution",
          "Bit Position (0–87)", "Tamper Count")

    # ── Panel 5: Identity Spoofing — Track Divergence ────────────────────────
    ax5 = fig.add_subplot(gs[1, 1])

    real_track  = spoof_data["real_track"]
    spoof_track = spoof_data["spoof_track"]
    victim_icao = spoof_data["victim_icao"]

    r_lats = [p["lat"] for p in real_track]
    r_lons = [p["lon"] for p in real_track]
    s_lats = [p["lat"] for p in spoof_track]
    s_lons = [p["lon"] for p in spoof_track]

    ax5.plot(r_lons, r_lats, 'o-', color='#00ff88', linewidth=2,
             markersize=4, label=f'Real {victim_icao}')
    ax5.plot(s_lons, s_lats, 'X--', color='#ff4444', linewidth=2,
             markersize=6, label=f'Spoofed {victim_icao}')

    # Mark start points
    ax5.scatter(r_lons[0], r_lats[0], s=120, c='#00ff88',
                marker='*', zorder=5, label='Real origin')
    ax5.scatter(s_lons[0], s_lats[0], s=120, c='#ff4444',
                marker='*', zorder=5, label='Spoof origin')

    # Highlight divergence with a line connecting last points
    ax5.plot([r_lons[-1], s_lons[-1]], [r_lats[-1], s_lats[-1]],
             'w--', linewidth=1, alpha=0.5, label='Position divergence')

    # Compute distance divergence
    dist = np.sqrt((r_lats[-1] - s_lats[-1])**2 +
                   (r_lons[-1] - s_lons[-1])**2) * 111
    ax5.text(0.05, 0.05, f'Divergence: ~{dist:.0f} km',
             transform=ax5.transAxes, color='#ffaa00', fontsize=9,
             bbox=dict(boxstyle='round', facecolor='#0d1117', alpha=0.8))

    ax5.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax5, "ATTACK 4 — Identity Spoofing Track",
          "Longitude", "Latitude")

    # ── Panel 6: Attack Detection Summary ────────────────────────────────────
    ax6 = fig.add_subplot(gs[1, 2])
    ax6.set_facecolor('#0d1117')
    ax6.axis('off')

    replayed  = sum(1 for e in replay_events if e["is_replayed"])
    detected  = sum(1 for e in replay_events if e["detected"])
    undetected = replayed - detected

    detection_rate_replay = detected / replayed * 100 if replayed else 0
    crc_bypass_rate = (crc_results["tampered_valid"] /
                       len(crc_results["positions"]) * 100)

    lines = [
        ("ADS-B SECURITY ASSESSMENT", '#ff4444', 13, True),
        ("", 'white', 9, False),
        ("ATTACK 1 — Ghost Injection", '#ffaa00', 10, True),
        (f"  Injected:        {len(ghosts)} fake aircraft", '#00ff88', 9, False),
        (f"  Alongside:       {len(real)} real aircraft", 'white', 9, False),
        (f"  Detection:       MLAT required", '#ffaa00', 9, False),
        ("", 'white', 9, False),
        ("ATTACK 2 — Replay Attack", '#ffaa00', 10, True),
        (f"  Replayed msgs:   {replayed}/{len(replay_events)}", '#ff4444', 9, False),
        (f"  Detected:        {detected} ({detection_rate_replay:.0f}%)", '#00ff88', 9, False),
        (f"  Undetected:      {undetected}", '#ff4444', 9, False),
        ("", 'white', 9, False),
        ("ATTACK 3 — CRC Bypass", '#ffaa00', 10, True),
        (f"  Bypass rate:     {crc_bypass_rate:.0f}% (adversarial)", '#ff4444', 9, False),
        (f"  Noise catch:     {crc_results['tampered_caught']} accidental flips", '#00ff88', 9, False),
        ("  CRC-24 provides: NO auth security", '#ff4444', 9, False),
        ("", 'white', 9, False),
        ("ATTACK 4 — Identity Spoofing", '#ffaa00', 10, True),
        ("  ICAO cloned:     1 victim aircraft", '#ff4444', 9, False),
        ("  Mitigation:      SSR cross-check", '#ffaa00', 9, False),
        ("", 'white', 9, False),
        ("VERDICT: ADS-B has NO encryption,", '#ff4444', 9, True),
        ("NO authentication, NO anti-spoofing.", '#ff4444', 9, True),
    ]

    y = 0.97
    for text, color, size, bold in lines:
        weight = 'bold' if bold else 'normal'
        ax6.text(0.03, y, text, transform=ax6.transAxes,
                 color=color, fontsize=size, fontweight=weight,
                 fontfamily='monospace', va='top')
        y -= 0.045

    style(ax6, "ATTACK SUMMARY REPORT", "", "")

    plt.savefig("adsb_security_dashboard.png", dpi=150,
                bbox_inches='tight', facecolor='#0d1117')
    plt.show()
    print("Security dashboard saved → adsb_security_dashboard.png")