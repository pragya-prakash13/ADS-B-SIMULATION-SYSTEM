import numpy as np

def channel_collision_probability(num_aircraft: int,
                                   msg_rate: float = 8.0,
                                   slot_duration_us: float = 120.0) -> float:
    """
    Real ADS-B: aircraft transmit ~8 msg/sec (position + velocity + status)
    1090 MHz channel: ~8333 slots/sec
    P(collision) = 1 - e^(-λ) × (1 + λ) using Poisson approximation
    """
    slots_per_second = 1_000_000 / slot_duration_us
    total_msg_per_sec = num_aircraft * msg_rate
    occupancy = total_msg_per_sec / slots_per_second

    p_collision = 1 - (1 + occupancy) * np.exp(-occupancy)
    return float(np.clip(p_collision, 0, 1))

def congestion_analysis(aircraft_counts: list) -> dict:
    """Run collision probability for a list of aircraft counts"""
    return {n: channel_collision_probability(n) for n in aircraft_counts}