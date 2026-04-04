import numpy as np
import pandas as pd
from layer1_rf.message_generator import generate_adsb_message

def simulate_airspace(num_aircraft: int = 100, duration_seconds: int = 60,
                       msg_rate_per_ac: float = 2.0) -> pd.DataFrame:
    records = []
    for i in range(num_aircraft):
        icao = f"{(0xA00000 + i):06X}"
        lat = np.random.uniform(35, 45)
        lon = np.random.uniform(-80, -70)
        alt = np.random.randint(10000, 45000)
        vel = np.random.randint(250, 550)

        # Per-aircraft jitter — defined BEFORE the message loop
        base_rate = msg_rate_per_ac + np.random.uniform(-0.5, 0.5)
        base_rate = max(base_rate, 0.5)
        time_offset = np.random.uniform(0, 1.0)

        num_messages = int(duration_seconds * base_rate)

        for t in range(num_messages):
            lat += np.random.normal(0, 0.001)
            lon += np.random.normal(0, 0.001)
            msg = generate_adsb_message(icao, alt, lat, lon, vel)
            records.append({
                "time_s": round(time_offset + t / base_rate, 2),
                "icao": icao,
                "lat": lat,
                "lon": lon,
                "altitude_ft": alt,
                "velocity_kts": vel,
                "bits": msg["bits"]
            })

    return pd.DataFrame(records)