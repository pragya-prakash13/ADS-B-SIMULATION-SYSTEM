import random
from layer1_rf.message_generator import generate_adsb_message

def inject_ghost_aircraft(num_ghosts: int = 5, region: dict = None) -> list:
    """Generate fake ADS-B messages that look legitimate"""
    if region is None:
        region = {"lat": (39, 41), "lon": (-75, -73), "alt": (10000, 40000)}
    
    ghosts = []
    for _ in range(num_ghosts):
        msg = generate_adsb_message(
            icao=f"{random.randint(0, 0xFFFFFF):06X}",
            altitude_ft=random.randint(*region["alt"]),
            lat=random.uniform(*region["lat"]),
            lon=random.uniform(*region["lon"]),
            velocity_kts=random.randint(200, 600)
        )
        msg["is_ghost"] = True
        ghosts.append(msg)
    return ghosts