import numpy as np
from tqdm import tqdm

print("=" * 60)
print("  ADS-B Validated Engineering Simulation")
print("=" * 60)

# ── Layer 1: RF + BER ─────────────────────────────────────────
print("\n[Layer 1] BER — Simulated vs Theoretical...")
from layer1_rf.ber_analysis import ber_vs_snr_curve
snr_range, bers_sim, bers_theory = ber_vs_snr_curve(np.arange(-5, 21, 2))

for snr, bs, bt in zip(snr_range, bers_sim, bers_theory):
    print(f"  SNR={snr:4.0f}dB  Simulated={bs:.4f}  Theoretical={bt:.4f}")

# ── Layer 1: Doppler ──────────────────────────────────────────
print("\n[Layer 1] Doppler shift analysis...")
from layer1_rf.doppler_analysis import (doppler_ber_degradation,
                                         doppler_spectrum,
                                         apply_doppler,
                                         doppler_frequency_shift)
from layer1_rf.ppm_modulator import ppm_modulate
from layer1_rf.channel import add_awgn

velocities_ms = list(range(0, 501, 50))
doppler_bers  = doppler_ber_degradation(velocities_ms, snr_db=10, num_trials=300)

# Spectrum comparison
sample_bits = [1, 0, 1, 1, 0, 0, 1, 0] * 56      # 448 bits → longer FFT
wave        = ppm_modulate(sample_bits)
noisy       = add_awgn(wave, snr_db=15)
shifted     = apply_doppler(noisy, velocity_ms=250)

from scipy.fft import fft, fftfreq
def get_spectrum(sig, max_hz=3000):
    N      = len(sig)
    freqs  = fftfreq(N, d=1/2_000_000)
    mag    = 20 * np.log10(np.abs(fft(sig)) + 1e-12)
    mask   = (freqs >= 0) & (freqs <= max_hz)
    return freqs[mask], mag[mask]

freqs_clean,   mag_clean   = get_spectrum(noisy)
freqs_shifted, mag_shifted = get_spectrum(shifted)

fd = doppler_frequency_shift(250)
print(f"  Doppler shift at 250 m/s cruise: {fd:.1f} Hz")
print(f"  Doppler shift at 340 m/s Mach1:  {doppler_frequency_shift(340):.1f} Hz")

# ── Layer 2: Coverage + Link Budget ──────────────────────────
print("\n[Layer 2] Link budget + physics-based coverage...")
from layer2_coverage.link_budget import link_budget_table
from layer2_coverage.heatmap import generate_coverage_heatmap

distances = [10, 50, 100, 200, 300, 400, 500]
lb_rows   = link_budget_table(distances)
print(f"\n  {'Dist(km)':<10} {'FSPL(dB)':<10} {'SNR(dB)':<10} {'Decodable'}")
print(f"  {'-'*45}")
for r in lb_rows:
    flag = '✓' if r['decodable'] else '✗'
    print(f"  {r['distance_km']:<10} {r['fspl_db']:<10} {r['snr_db']:<10} {flag}")

aircraft_positions = [
    (40.0, -75.0, 35000),
    (42.0, -75.0, 28000),
    (38.0, -75.0, 32000),
    (40.0, -71.0, 40000),
    (40.0, -79.0, 25000),
]
X, Y, coverage, snr_field = generate_coverage_heatmap(
    aircraft_positions, grid_size=200, area_km=1200, min_snr_db=6.0)

# ── Layer 3: Security ─────────────────────────────────────────
print("\n[Layer 3] Security simulation...")
from layer3_security.ghost_injection import inject_ghost_aircraft
from layer3_security.mitigation import print_mitigations
from layer3_security.crc_bypass import tamper_and_recompute_crc, validate_crc
from layer1_rf.message_generator import generate_adsb_message

ghosts  = inject_ghost_aircraft(num_ghosts=5)
msg     = generate_adsb_message()
tampered = tamper_and_recompute_crc(msg["bits"], tamper_position=20, new_value=0)
print(f"  Ghost aircraft injected: {len(ghosts)}")
print(f"  CRC valid after adversarial tamper: {validate_crc(tampered)}")
print_mitigations()

# ── Layer 4: Analytics ────────────────────────────────────────
print("\n[Layer 4] Airspace traffic simulation...")
from layer4_analytics.traffic_simulator import simulate_airspace
from layer4_analytics.congestion import congestion_analysis
from layer4_analytics.clustering import cluster_aircraft_density

df = simulate_airspace(num_aircraft=150, duration_seconds=30)
print(f"  Total messages: {len(df):,}")

congestion = congestion_analysis([50, 100, 200, 300, 400, 500])
for n, p in congestion.items():
    print(f"  {n:4d} aircraft → P(collision) = {p:.4f}")

df, cluster_centers = cluster_aircraft_density(df, n_clusters=8)

# ── Dashboard ─────────────────────────────────────────────────
print("\n[Dashboard] Rendering 12-panel engineering dashboard...")
from dashboard.visualizer import plot_full_dashboard

plot_full_dashboard(
    snr_range, bers_sim, bers_theory,
    df, congestion, cluster_centers,
    X, Y, coverage, snr_field,
    velocities_ms, doppler_bers,
    freqs_clean, mag_clean, freqs_shifted, mag_shifted,
    lb_rows
)

print("\n✓ Validated engineering simulation complete.")

# ── Security Attack Dashboard ─────────────────────────────────
print("\n[Security] Running attack simulations...")
from layer3_security.attack_simulator import (simulate_ghost_injection,
                                               simulate_replay_attack,
                                               simulate_crc_attack,
                                               simulate_identity_spoofing)
from dashboard.security_dashboard import plot_security_dashboard

print("  Simulating ghost injection...")
ghost_data = simulate_ghost_injection(num_real=30, num_ghosts=10)

print("  Simulating replay attack...")
replay_events = simulate_replay_attack(num_messages=20, replay_delay_s=5.0)

print("  Simulating CRC bypass attempts...")
crc_results = simulate_crc_attack(num_attempts=100)

print("  Simulating identity spoofing...")
spoof_data = simulate_identity_spoofing(num_real=20)

print("  Rendering security dashboard...")
plot_security_dashboard(ghost_data, replay_events, crc_results, spoof_data)

# Print summary
replayed   = sum(1 for e in replay_events if e["is_replayed"])
detected   = sum(1 for e in replay_events if e["detected"])
bypass_pct = crc_results["tampered_valid"] / len(crc_results["positions"]) * 100

print(f"""
Security Assessment Results:
  Ghost aircraft injected:    {len(ghost_data['ghosts'])} (undetectable without MLAT)
  Replay messages:            {replayed}/20 → {detected} detected, {replayed-detected} undetected
  CRC bypass success rate:    {bypass_pct:.0f}% (adversarial recompute)
  Identity spoofing:          1 ICAO cloned, position divergence visible
  Encryption:                 NONE
  Authentication:             NONE
  Anti-replay protection:     NONE (without sequence numbers)
""")
