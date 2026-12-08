"""Интерполяция методом обратных взвешенных расстояний (IDW) для тепловой карты."""
from __future__ import annotations

import numpy as np


def idw_grid(points: list[tuple[float, float, float]], bbox: tuple[float, float, float, float],
             nx: int = 40, ny: int = 40, power: float = 2.0) -> dict:
    """points: [(lat, lon, value)]; bbox: (lat_min, lon_min, lat_max, lon_max).

    Расстояния считаются в километрах (с поправкой долготы на широту), чтобы сетка не искажалась.
    """
    if not points:
        return {"bbox": bbox, "nx": nx, "ny": ny, "values": []}
    lat_min, lon_min, lat_max, lon_max = bbox
    lats = np.linspace(lat_min, lat_max, ny)
    lons = np.linspace(lon_min, lon_max, nx)
    glon, glat = np.meshgrid(lons, lats)
    k_lon = np.cos(np.radians((lat_min + lat_max) / 2))
    p = np.array(points, dtype=float)
    dy = (glat[..., None] - p[:, 0]) * 111.0
    dx = (glon[..., None] - p[:, 1]) * 111.0 * k_lon
    dist = np.sqrt(dx**2 + dy**2)
    dist = np.maximum(dist, 1e-6)
    w = 1.0 / dist**power
    vals = (w * p[:, 2]).sum(axis=-1) / w.sum(axis=-1)
    return {"bbox": list(bbox), "nx": nx, "ny": ny,
            "values": np.round(vals, 1).tolist()}
