import numpy as np
from scipy.special import erfc
from .message_generator import generate_adsb_message
from .ppm_modulator import ppm_modulate, ppm_demodulate
from .channel import full_channel

def compute_ber_simulated(snr_db: float, num_messages: int = 200) -> float:
    """Monte Carlo simulated BER at a given SNR (dB)"""
    total_bits = 0
    error_bits = 0
    for _ in range(num_messages):
        msg = generate_adsb_message()
        bits = msg["bits"]
        signal = ppm_modulate(bits)
        received = full_channel(signal, snr_db,
                                enable_fading=False,
                                enable_doppler=False)
        recovered = ppm_demodulate(received)
        min_len = min(len(bits), len(recovered))
        errors = sum(b1 != b2 for b1, b2 in zip(bits[:min_len], recovered[:min_len]))
        error_bits += errors
        total_bits += min_len
    return error_bits / total_bits if total_bits > 0 else 1e-7

def compute_ber_theoretical(snr_db: float) -> float:
    """
    Theoretical BER for BPSK (PPM approximation):
        BER = 0.5 * erfc(sqrt(SNR_linear))
    This is the gold-standard formula from Proakis & Salehi.
    """
    snr_linear = 10 ** (snr_db / 10)
    return 0.5 * erfc(np.sqrt(snr_linear))

def ber_vs_snr_curve(snr_range=None) -> tuple:
    """
    Returns (snr_range, simulated_bers, theoretical_bers)
    Both curves on same SNR axis for direct comparison.
    """
    if snr_range is None:
        snr_range = np.arange(-5, 21, 2)
    simulated  = [compute_ber_simulated(s)    for s in snr_range]
    theoretical = [compute_ber_theoretical(s) for s in snr_range]
    return snr_range, simulated, theoretical