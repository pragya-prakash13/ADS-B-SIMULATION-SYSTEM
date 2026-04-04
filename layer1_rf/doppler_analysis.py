import numpy as np
from scipy.fft import fft, fftfreq
from .ppm_modulator import ppm_modulate
from .channel import add_awgn

CARRIER_FREQ_HZ = 1_090_000_000
SPEED_OF_LIGHT  = 3e8
SAMPLE_RATE     = 2_000_000

def doppler_frequency_shift(velocity_ms: float,
                              carrier_hz: float = CARRIER_FREQ_HZ) -> float:
    """
    fd = (v / c) * fc
    At 250 m/s and 1090 MHz → fd ≈ 908 Hz
    """
    return (velocity_ms / SPEED_OF_LIGHT) * carrier_hz

def apply_doppler(signal: np.ndarray, velocity_ms: float,
                   sample_rate: float = SAMPLE_RATE,
                   carrier_hz: float = CARRIER_FREQ_HZ) -> np.ndarray:
    """
    Apply Doppler as a complex phase rotation:
        s_doppler(t) = Re[ s(t) * exp(j * 2π * fd * t) ]
    """
    fd = doppler_frequency_shift(velocity_ms, carrier_hz)
    t  = np.arange(len(signal)) / sample_rate
    rotation = np.exp(1j * 2 * np.pi * fd * t)
    return np.real(signal.astype(complex) * rotation)

def doppler_spectrum(signal: np.ndarray,
                      sample_rate: float = SAMPLE_RATE,
                      max_freq_hz: float = 5000) -> tuple:
    """FFT zoomed to low frequencies where Doppler shift is visible"""
    N     = len(signal)
    freqs = fftfreq(N, d=1 / sample_rate)
    mag   = np.abs(fft(signal))
    mag_db = 20 * np.log10(np.maximum(mag, 1e-12))
    # Zoom to ±max_freq_hz to make 908Hz shift visible
    mask = (freqs >= 0) & (freqs <= max_freq_hz)
    return freqs[mask], mag_db[mask]

def doppler_ber_degradation(velocities_ms: list, snr_db: float = 10.0,
                              num_trials: int = 100) -> list:
    """
    Measure BER degradation as aircraft velocity increases.
    Shows how Doppler phase error corrupts PPM decoding.
    """
    from .ppm_modulator import ppm_demodulate
    from .message_generator import generate_adsb_message

    bers = []
    for v in velocities_ms:
        errors = 0
        total  = 0
        for _ in range(num_trials):
            msg    = generate_adsb_message()
            bits   = msg["bits"]
            signal = ppm_modulate(bits)
            noisy  = add_awgn(signal, snr_db)
            shifted = apply_doppler(noisy, v)
            recovered = ppm_demodulate(shifted)
            min_len = min(len(bits), len(recovered))
            errors += sum(b1 != b2 for b1, b2 in zip(bits[:min_len], recovered[:min_len]))
            total  += min_len
        bers.append(errors / total if total > 0 else 0)
    return bers