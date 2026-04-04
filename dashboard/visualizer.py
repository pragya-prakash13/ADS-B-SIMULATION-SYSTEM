import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec

def plot_full_dashboard(snr_range, bers_sim, bers_theory,
                         df_traffic, congestion_data, cluster_centers,
                         X, Y, coverage, snr_field,
                         doppler_velocities, doppler_bers,
                         freqs_clean, mag_clean, freqs_shifted, mag_shifted,
                         link_budget_rows):

    fig = plt.figure(figsize=(22, 20))
    fig.patch.set_facecolor('#0d1117')
    fig.suptitle("ADS-B Validated Engineering Dashboard",
                 fontsize=20, fontweight='bold', color='white', y=0.98)

    gs = gridspec.GridSpec(4, 3, figure=fig, hspace=0.50, wspace=0.38)

    label_kw  = dict(color='white', fontsize=9)
    title_kw  = dict(color='white', fontsize=10, fontweight='bold')
    tick_color = 'white'

    def style(ax, title, xlabel, ylabel):
        ax.set_facecolor('#161b22')
        ax.set_title(title, **title_kw)
        ax.set_xlabel(xlabel, **label_kw)
        ax.set_ylabel(ylabel, **label_kw)
        ax.tick_params(colors=tick_color, labelsize=8)
        for spine in ax.spines.values():
            spine.set_edgecolor('#30363d')
        ax.grid(True, color='#30363d', linewidth=0.5)

    # ── Row 1: RF Signal ──────────────────────────────────────────────────────

    # 1. BER — Simulated vs Theoretical
    ax1 = fig.add_subplot(gs[0, 0])
    ax1.semilogy(snr_range, np.maximum(bers_sim,    1e-7), 'b-o',
                 linewidth=2, markersize=5, label='Simulated (Monte Carlo)')
    ax1.semilogy(snr_range, np.maximum(bers_theory, 1e-7), 'r--',
                 linewidth=2, label='Theoretical BPSK\n½·erfc(√SNR)')
    ax1.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax1, "BER vs SNR — Simulated vs Theoretical", "SNR (dB)", "BER")

    # 2. PPM Waveform
    ax2 = fig.add_subplot(gs[0, 1])
    from layer1_rf.ppm_modulator import ppm_modulate
    wave = ppm_modulate([1, 0, 1, 1, 0, 0, 1, 0])
    ax2.plot(wave[:64], color='#00ff88', linewidth=1.5)
    style(ax2, "PPM Waveform (8 bits)", "Sample", "Amplitude")

    # 3. Signal + AWGN
    ax3 = fig.add_subplot(gs[0, 2])
    from layer1_rf.channel import add_awgn
    noisy = add_awgn(wave, snr_db=10)
    ax3.plot(noisy[:64], color='#ff6b6b', alpha=0.85, linewidth=1)
    style(ax3, "Signal + AWGN (SNR=10dB)", "Sample", "Amplitude")

    # ── Row 2: Coverage & Link Budget ────────────────────────────────────────

    # 4. SNR Field heatmap (continuous gradient, not binary)
    ax4 = fig.add_subplot(gs[1, 0])
    snr_plot = np.where(snr_field > -100, snr_field, np.nan)
    im = ax4.contourf(X, Y, snr_plot, levels=20, cmap='RdYlGn')
    plt.colorbar(im, ax=ax4, label='SNR (dB)').ax.yaxis.label.update(label_kw)
    style(ax4, "RF Coverage — Link Budget SNR", "km", "km")

    # 5. Link Budget Table as bar chart
    ax5 = fig.add_subplot(gs[1, 1])
    dists  = [r["distance_km"] for r in link_budget_rows]
    snrs   = [r["snr_db"]      for r in link_budget_rows]
    colors = ['#00ff88' if r["decodable"] else '#ff4444' for r in link_budget_rows]
    ax5.bar([str(d) for d in dists], snrs, color=colors, edgecolor='#30363d')
    ax5.axhline(6.0, color='yellow', linestyle='--', linewidth=1.5,
                label='Min decodable SNR (6dB)')
    ax5.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax5, "Link Budget — SNR vs Distance", "Distance (km)", "SNR (dB)")

    # 6. Channel Collision Probability
    ax6 = fig.add_subplot(gs[1, 2])
    counts = list(congestion_data.keys())
    probs  = list(congestion_data.values())
    ax6.plot(counts, probs, color='#da70d6', marker='s', linewidth=2)
    ax6.axhline(0.1, color='red', linestyle='--', linewidth=1.5,
                label='10% threshold')
    ax6.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax6, "Channel Collision Probability", "# Aircraft", "P(collision)")

    # ── Row 3: Doppler Physics ────────────────────────────────────────────────

    # 7. Doppler BER Degradation vs Velocity
    ax7 = fig.add_subplot(gs[2, 0])
    ax7.plot(doppler_velocities, doppler_bers, color='#ffa500',
             marker='o', linewidth=2, markersize=5)
    ax7.axvline(250, color='cyan', linestyle='--', linewidth=1.5,
                label='Typical cruise (250 m/s)')
    ax7.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax7, "Doppler: BER Degradation vs Velocity", "Velocity (m/s)", "BER")

    # 8. FFT Spectrum — Clean vs Doppler-Shifted
    ax8 = fig.add_subplot(gs[2, 1])
    ax8.plot(freqs_clean[:500],   mag_clean[:500],
             color='#00ff88', linewidth=1.2, label='Clean signal')
    ax8.plot(freqs_shifted[:500], mag_shifted[:500],
             color='#ff6b6b', linewidth=1.2, alpha=0.8, label='Doppler shifted')
    ax8.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax8, "FFT Spectrum — Doppler Frequency Shift", "Frequency (Hz)", "Magnitude (dB)")

    # 9. Doppler shift annotation — fd at various speeds
    ax9 = fig.add_subplot(gs[2, 2])
    speeds = np.linspace(0, 500, 100)
    fd_vals = (speeds / 3e8) * 1_090_000_000
    ax9.plot(speeds, fd_vals, color='#87ceeb', linewidth=2)
    ax9.axvline(250, color='cyan',   linestyle='--', label='250 m/s cruise')
    ax9.axvline(340, color='orange', linestyle='--', label='340 m/s (Mach 1)')
    ax9.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax9, "Doppler Shift fd = (v/c)·fc @ 1090 MHz", "Velocity (m/s)", "fd (Hz)")

    # ── Row 4: Airspace Analytics ─────────────────────────────────────────────

    # 10. Aircraft Density Clusters
    ax10 = fig.add_subplot(gs[3, 0])
    snap = df_traffic[df_traffic["time_s"] < 1]
    ax10.scatter(snap["lon"], snap["lat"], c=snap.get("cluster", 0),
                 cmap='tab10', s=15, alpha=0.7)
    ax10.scatter(cluster_centers[:, 1], cluster_centers[:, 0],
                 marker='*', s=250, c='red', label='Cluster Centers', zorder=5)
    ax10.legend(fontsize=7, facecolor='#161b22', labelcolor='white')
    style(ax10, "Aircraft Density Clusters", "Longitude", "Latitude")

    # 11. Messages/Second Over Time
    ax11 = fig.add_subplot(gs[3, 1])
    tc = df_traffic.groupby(df_traffic["time_s"].round(0).astype(int)).size()
    tc = tc[tc.index <= 28]
    ax11.plot(tc.index, tc.values, color='#ffa500', linewidth=2)
    style(ax11, "Messages/Second Over Time", "Time (s)", "Message count")

    # 12. Altitude Distribution
    ax12 = fig.add_subplot(gs[3, 2])
    ax12.hist(df_traffic["altitude_ft"], bins=30,
              color='#4682b4', edgecolor='#30363d')
    style(ax12, "Altitude Distribution", "Altitude (ft)", "Count")

    plt.savefig("adsb_dashboard.png", dpi=150, bbox_inches='tight',
                facecolor='#0d1117')
    plt.show()
    print("Dashboard saved → adsb_dashboard.png")