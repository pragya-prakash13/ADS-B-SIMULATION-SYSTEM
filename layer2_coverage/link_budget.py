import numpy as np

# ADS-B system parameters
FREQ_MHZ        = 1090.0   # MHz
TX_POWER_DBW    = 18.5     # ~70W aircraft transponder
TX_GAIN_DB      = 3.0      # dipole antenna
RX_GAIN_DB      = 3.0      # ground station antenna
NOISE_FIGURE_DB = 5.0      # receiver noise figure
BANDWIDTH_HZ    = 1e6      # 1 MHz ADS-B channel
TEMP_K          = 290      # system temperature (K)
BOLTZMANN       = 1.38e-23 # J/K

def noise_power_dbw(bandwidth_hz: float = BANDWIDTH_HZ,
                     noise_figure_db: float = NOISE_FIGURE_DB,
                     temp_k: float = TEMP_K) -> float:
    """Thermal noise floor: N = kTB + NF"""
    thermal_noise_dbw = 10 * np.log10(BOLTZMANN * temp_k * bandwidth_hz)
    return thermal_noise_dbw + noise_figure_db

def fspl_db(distance_km: float, freq_mhz: float = FREQ_MHZ) -> float:
    """
    Free-space path loss (ITU-R formula):
        FSPL(dB) = 20*log10(d_km) + 20*log10(f_MHz) + 32.44
    """
    distance_km = np.maximum(np.asarray(distance_km, dtype=float), 0.01)
    return 20 * np.log10(distance_km) + 20 * np.log10(freq_mhz) + 32.44

def link_snr_db(distance_km, tx_power_dbw: float = TX_POWER_DBW,
                tx_gain_db: float = TX_GAIN_DB,
                rx_gain_db: float = RX_GAIN_DB) -> float:
    """
    Full link budget:
        SNR = P_tx + G_tx + G_rx - FSPL - N
    Returns SNR in dB at given distance(s).
    """
    N   = noise_power_dbw()
    loss = fspl_db(distance_km)
    snr  = tx_power_dbw + tx_gain_db + rx_gain_db - loss - N
    return snr

def link_budget_table(distances_km: list) -> list:
    """Return full link budget breakdown for each distance"""
    rows = []
    N = noise_power_dbw()
    for d in distances_km:
        loss = fspl_db(d)
        snr  = TX_POWER_DBW + TX_GAIN_DB + RX_GAIN_DB - loss - N
        rows.append({
            "distance_km"  : d,
            "fspl_db"      : round(loss, 1),
            "noise_floor_dbw": round(N, 1),
            "rx_power_dbw" : round(TX_POWER_DBW + TX_GAIN_DB + RX_GAIN_DB - loss, 1),
            "snr_db"       : round(snr, 1),
            "decodable"    : snr > 6.0   # ADS-B min SNR threshold
        })
    return rows