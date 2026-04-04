import numpy as np
import time
import copy
from layer1_rf.message_generator import generate_adsb_message, encode_crc
from layer3_security.ghost_injection import inject_ghost_aircraft
from layer3_security.crc_bypass import tamper_and_recompute_crc, validate_crc

def simulate_ghost_injection(num_real: int = 30, num_ghosts: int = 10,
                              region: dict = None) -> dict:
    """
    Generate real + ghost aircraft.
    Returns positions labeled real vs ghost for plotting.
    """
    if region is None:
        region = {"lat": (35, 45), "lon": (-80, -70), "alt": (10000, 40000)}

    real_aircraft = []
    for i in range(num_real):
        real_aircraft.append({
            "icao"    : f"{(0xA00000 + i):06X}",
            "lat"     : np.random.uniform(*region["lat"]),
            "lon"     : np.random.uniform(*region["lon"]),
            "alt"     : np.random.randint(*region["alt"]),
            "vel"     : np.random.randint(250, 550),
            "is_ghost": False
        })

    ghost_aircraft = inject_ghost_aircraft(num_ghosts, region)
    for g in ghost_aircraft:
        g["lat"] = np.random.uniform(*region["lat"])
        g["lon"] = np.random.uniform(*region["lon"])
        g["alt"] = np.random.randint(*region["alt"])

    return {"real": real_aircraft, "ghosts": ghost_aircraft}

def simulate_replay_attack(num_messages: int = 20,
                            replay_delay_s: float = 5.0) -> list:
    """
    Simulate capture → replay attack timeline.
    Each entry: original timestamp, replay timestamp, ICAO, detected?
    """
    events = []
    message_history = []
    base_time = 0.0

    for i in range(num_messages):
        msg = generate_adsb_message()
        capture_time = base_time + np.random.exponential(1.5)
        base_time = capture_time
        msg["capture_time"] = capture_time

        # Replay 70% of messages after delay
        is_replayed = np.random.rand() < 0.7
        replay_time = capture_time + replay_delay_s + np.random.uniform(-1, 1)

        # Detection: check if same bits seen within 10s window
        detected = any(
            abs(capture_time - m["capture_time"]) < 10.0
            and m["bits"] == msg["bits"]
            for m in message_history
        )

        events.append({
            "icao"        : msg["icao"],
            "capture_time": capture_time,
            "replay_time" : replay_time if is_replayed else None,
            "is_replayed" : is_replayed,
            "detected"    : detected and is_replayed
        })
        message_history.append(msg)

    return events

def simulate_crc_attack(num_attempts: int = 100) -> dict:
    """
    For each message: tamper a random bit, recompute CRC.
    Measure: how many pass CRC (attacker success)?
    How many are caught (detection rate)?
    """
    results = {
        "original_valid"  : 0,
        "tampered_valid"  : 0,   # attacker recomputed CRC correctly
        "tampered_caught" : 0,   # tampered but CRC mismatch (accidental tamper)
        "positions"       : [],  # which bit positions were tampered
        "snr_vs_crc_fail" : []   # SNR degradation effect on CRC
    }

    for _ in range(num_attempts):
        msg  = generate_adsb_message()
        bits = msg["bits"]

        # Validate original
        if validate_crc(bits):
            results["original_valid"] += 1

        # Adversarial tamper — attacker knows CRC and recomputes
        tamper_pos = np.random.randint(0, 88)
        new_val    = 1 - bits[tamper_pos]
        tampered   = tamper_and_recompute_crc(bits, tamper_pos, new_val)
        results["positions"].append(tamper_pos)

        if validate_crc(tampered):
            results["tampered_valid"] += 1   # attacker succeeded
        else:
            results["tampered_caught"] += 1  # caught

        # Accidental bit flip (noise) — no CRC recompute
        accidental = bits[:tamper_pos] + [new_val] + bits[tamper_pos+1:]
        if not validate_crc(accidental):
            results["snr_vs_crc_fail"].append(1)
        else:
            results["snr_vs_crc_fail"].append(0)

    return results

def simulate_identity_spoofing(num_real: int = 20) -> dict:
    """
    Attacker clones a real ICAO address and transmits fake position.
    Returns: real positions + spoofed positions for the same ICAO.
    """
    # Pick one ICAO to spoof
    victim_icao = f"{(0xA00000 + 5):06X}"
    
    real_track = []
    spoof_track = []
    
    lat, lon = 40.0, -75.0
    spoof_lat, spoof_lon = 42.0, -72.0   # Far from real position
    
    for t in range(num_real):
        lat += np.random.normal(0, 0.05)
        lon += np.random.normal(0, 0.05)
        real_track.append({"t": t, "lat": lat, "lon": lon, "icao": victim_icao})

        spoof_lat += np.random.normal(0, 0.08)
        spoof_lon += np.random.normal(0, 0.08)
        spoof_track.append({"t": t, "lat": spoof_lat, "lon": spoof_lon,
                            "icao": victim_icao, "spoofed": True})

    return {"victim_icao": victim_icao,
            "real_track" : real_track,
            "spoof_track": spoof_track}