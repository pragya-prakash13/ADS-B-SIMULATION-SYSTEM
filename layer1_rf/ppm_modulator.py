import numpy as np
from config.settings import SAMPLE_RATE, BIT_RATE

SAMPLES_PER_BIT = SAMPLE_RATE // BIT_RATE  # 2 samples per bit at 2Msps

def ppm_modulate(bits: list) -> np.ndarray:
    """
    ADS-B uses PPM: each bit period is 1µs.
    '1' = pulse in first half, '0' = pulse in second half.
    """
    signal = []
    for bit in bits:
        if bit == 1:
            signal.extend([1.0] * (SAMPLES_PER_BIT // 2) + [0.0] * (SAMPLES_PER_BIT // 2))
        else:
            signal.extend([0.0] * (SAMPLES_PER_BIT // 2) + [1.0] * (SAMPLES_PER_BIT // 2))
    return np.array(signal, dtype=np.float32)

def ppm_demodulate(signal: np.ndarray) -> list:
    """Slice each bit period to recover bits"""
    bits = []
    for i in range(0, len(signal) - SAMPLES_PER_BIT + 1, SAMPLES_PER_BIT):
        chunk = signal[i:i + SAMPLES_PER_BIT]
        first_half = np.mean(chunk[:SAMPLES_PER_BIT // 2])
        second_half = np.mean(chunk[SAMPLES_PER_BIT // 2:])
        bits.append(1 if first_half > second_half else 0)
    return bits