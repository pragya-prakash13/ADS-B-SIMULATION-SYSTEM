# ADS-B operates at 1090 MHz
ADSB_FREQUENCY_HZ = 1_090_000_000
SPEED_OF_LIGHT = 3e8
WAVELENGTH = SPEED_OF_LIGHT / ADSB_FREQUENCY_HZ  # ~0.275 m

# Transmitter specs (typical aircraft transponder)
TX_POWER_DBW = 18.5        # ~70W
TX_ANTENNA_GAIN_DB = 3.0
RX_ANTENNA_GAIN_DB = 3.0
NOISE_FIGURE_DB = 5.0
SYSTEM_TEMP_K = 290

# Signal
SAMPLE_RATE = 2_000_000    # 2 Msps (typical SDR rate)
BIT_RATE = 1_000_000       # 1 Mbps
PREAMBLE = [1, 0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0]  # 16 chips

# Simulation bounds
MAX_ALTITUDE_FT = 45_000
EARTH_RADIUS_KM = 6371