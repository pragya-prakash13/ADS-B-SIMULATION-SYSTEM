import numpy as np

def radio_horizon_km(altitude_ft: float, receiver_height_m: float = 10.0) -> float:
    """
    d = 3.57 * (sqrt(h_tx_m) + sqrt(h_rx_m))  [km]
    Accounts for 4/3 Earth effective radius
    """
    altitude_m = altitude_ft * 0.3048
    d = 3.57 * (np.sqrt(altitude_m) + np.sqrt(receiver_height_m))
    return d

def coverage_by_altitude(altitudes_ft: list, rx_height_m: float = 10.0) -> dict:
    return {alt: radio_horizon_km(alt, rx_height_m) for alt in altitudes_ft}