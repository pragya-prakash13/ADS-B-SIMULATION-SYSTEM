import numpy as np
from layer1_rf.ppm_modulator import ppm_demodulate

PREAMBLE = [1, 0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0]

def detect_preamble(signal: np.ndarray, samples_per_bit: int = 2) -> int:
    """Scan signal for preamble pattern, return start index"""
    preamble_len = len(PREAMBLE) * samples_per_bit
    best_score = 0
    best_pos = 0
    for i in range(len(signal) - preamble_len):
        chunk = signal[i:i + preamble_len]
        bits = ppm_demodulate(chunk)
        score = sum(b1 == b2 for b1, b2 in zip(bits, PREAMBLE))
        if score > best_score:
            best_score = score
            best_pos = i
    return best_pos

def receive_and_decode(signal: np.ndarray) -> dict:
    from layer3_security.crc_bypass import validate_crc
    start = detect_preamble(signal)
    bits = ppm_demodulate(signal[start:])
    bits = bits[:112]
    crc_ok = validate_crc(bits) if len(bits) == 112 else False
    return {"bits": bits, "crc_valid": crc_ok, "length": len(bits)}