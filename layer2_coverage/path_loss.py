import numpy as np

def free_space_path_loss_db(distance_km, frequency_hz: float = 1_090_000_000):
    """Friis free-space path loss — works for scalars AND numpy arrays"""
    distance_km = np.asarray(distance_km, dtype=float)
    # Clamp to minimum 0.1 km to avoid log(0)
    distance_km = np.maximum(distance_km, 0.1)
    d_m = distance_km * 1000
    c = 3e8
    fspl = 20 * np.log10(d_m) + 20 * np.log10(frequency_hz) + 20 * np.log10(4 * np.pi / c)
    return fspl

def received_power_dbw(distance_km, tx_power_dbw: float = 18.5,
                        tx_gain_db: float = 3.0, rx_gain_db: float = 3.0):
    fspl = free_space_path_loss_db(distance_km)
    return tx_power_dbw + tx_gain_db + rx_gain_db - fspl