import numpy as np
from scipy.stats import rayleigh

def add_awgn(signal: np.ndarray, snr_db: float) -> np.ndarray:
    """Additive White Gaussian Noise"""
    snr_linear = 10 ** (snr_db / 10)
    signal_power = np.mean(signal ** 2)
    noise_power = signal_power / snr_linear
    noise = np.random.normal(0, np.sqrt(noise_power), signal.shape)
    return signal + noise

def apply_rayleigh_fading(signal: np.ndarray, scale: float = 0.5) -> np.ndarray:
    """Rayleigh fading — models multipath in low-altitude environments"""
    fading = rayleigh.rvs(scale=scale, size=len(signal))
    # Normalize fading to preserve average power
    fading /= np.mean(fading)
    return signal * fading

def apply_doppler_shift(signal: np.ndarray, velocity_ms: float,
                         sample_rate: float, carrier_freq: float) -> np.ndarray:
    """
    Doppler shift: fd = (v/c) * fc
    For 450 kts (~231 m/s) at 1090 MHz → ~840 Hz shift
    """
    c = 3e8
    fd = (velocity_ms / c) * carrier_freq
    t = np.arange(len(signal)) / sample_rate
    doppler_carrier = np.exp(1j * 2 * np.pi * fd * t)
    # Apply as phase rotation on complex envelope
    complex_signal = signal.astype(complex)
    return np.real(complex_signal * doppler_carrier)

def full_channel(signal: np.ndarray, snr_db: float, velocity_ms: float = 231,
                  enable_fading: bool = True, enable_doppler: bool = True) -> np.ndarray:
    from config.settings import SAMPLE_RATE, ADSB_FREQUENCY_HZ
    s = add_awgn(signal, snr_db)
    if enable_fading:
        s = apply_rayleigh_fading(s)
    if enable_doppler:
        s = apply_doppler_shift(s, velocity_ms, SAMPLE_RATE, ADSB_FREQUENCY_HZ)
    return s