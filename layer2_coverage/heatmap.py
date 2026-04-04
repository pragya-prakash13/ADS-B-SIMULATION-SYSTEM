import numpy as np
from .link_budget import link_snr_db
from .radio_horizon import radio_horizon_km

def generate_coverage_heatmap(aircraft_positions: list, grid_size: int = 200,
                               area_km: float = 1200, min_snr_db: float = 6.0):
    """
    Coverage = 1 where link SNR > min_snr_db AND within radio horizon.
    Now driven by real physics (link budget) not just sensitivity threshold.
    """
    lats = [p[0] for p in aircraft_positions]
    lons = [p[1] for p in aircraft_positions]
    center_lat = np.mean(lats)
    center_lon = np.mean(lons)

    km_per_lat = 111.0
    km_per_lon = 111.0 * np.cos(np.radians(center_lat))

    x = np.linspace(-area_km / 2, area_km / 2, grid_size)
    y = np.linspace(-area_km / 2, area_km / 2, grid_size)
    X, Y = np.meshgrid(x, y)

    # Store SNR field (not just binary) for richer heatmap
    snr_field = np.full((grid_size, grid_size), -999.0)

    for lat, lon, alt_ft in aircraft_positions:
        ac_x = (lon - center_lon) * km_per_lon
        ac_y = (lat - center_lat) * km_per_lat

        dist = np.sqrt((X - ac_x) ** 2 + (Y - ac_y) ** 2)
        dist = np.maximum(dist, 0.1)

        max_range_km = radio_horizon_km(alt_ft)
        snr = link_snr_db(dist)

        # Only within radio horizon
        snr[dist > max_range_km] = -999.0
        snr_field = np.maximum(snr_field, snr)

    # Binary coverage mask
    coverage = (snr_field >= min_snr_db).astype(float)
    return X, Y, coverage, snr_field  # return snr_field too for gradient plot