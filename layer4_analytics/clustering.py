import numpy as np
import pandas as pd
from sklearn.cluster import KMeans

def cluster_aircraft_density(df: pd.DataFrame, n_clusters: int = 8) -> pd.DataFrame:
    """K-Means clustering on lat/lon to find traffic density hotspots"""
    coords = df[["lat", "lon"]].values
    km = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    df = df.copy()
    df["cluster"] = km.fit_predict(coords)
    df["cluster_center_lat"] = km.cluster_centers_[df["cluster"], 0]
    df["cluster_center_lon"] = km.cluster_centers_[df["cluster"], 1]
    return df, km.cluster_centers_