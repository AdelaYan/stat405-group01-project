#!/usr/bin/env python3
import os
from pathlib import Path
project_directory = Path(__file__).resolve().parents[1]
processed_directory = project_directory / "data" / "processed"
map_directory = project_directory / "maps" / "filtered"
boundary_file = project_directory / "nyc_borough_boundaries.geojson"
cache_directory = project_directory / ".matplotlib"
cache_directory.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(cache_directory)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as colors
import numpy as np
import pandas as pd
import geopandas as gpd
from matplotlib.collections import LineCollection
from pyproj import Transformer
seasons = [
    "winter",
    "spring",
    "summer",
    "fall"
]
top_n = 50000
minimum_rides_per_day = 0.5
min_alpha = 0.06
max_alpha = 0.80
min_width = 0.08
max_width = 0.75
color_map = "YlOrRd"
source_crs = "EPSG:4326"
target_crs = "EPSG:32618"
transformer = Transformer.from_crs(
    source_crs,
    target_crs,
    always_xy=True
)
def load_routes(season):
    input_file = processed_directory / f"{season}.csv"
    df = pd.read_csv(
        input_file,
        usecols=[
            "route_key_1",
            "route_key_2",
            "start_lat",
            "start_lng",
            "end_lat",
            "end_lng",
            "rides_per_day"
        ]
    )
    original_count = len(df)
    df = df.replace(
        [np.inf, -np.inf],
        np.nan
    ).dropna()
    df = df[df["rides_per_day"] > 0]
    df = df[
        df["route_key_1"] != df["route_key_2"]
    ]
    if minimum_rides_per_day is not None:
        df = df[
            df["rides_per_day"] >= minimum_rides_per_day
        ]
    elif len(df) > top_n:
        df = df.nlargest(
            top_n,
            "rides_per_day"
        )
    df = df.sort_values(
        "rides_per_day",
        ascending=True
    ).reset_index(drop=True)
    print(
        f"{season.title()}: "
        f"{len(df):,} of {original_count:,} routes selected",
        flush=True
    )
    return df
def get_global_scale():
    global_min = float("inf")
    global_max = 0
    for season in seasons:
        df = load_routes(season)
        if df.empty:
            continue
        global_min = min(
            global_min,
            df["rides_per_day"].min()
        )
        global_max = max(
            global_max,
            df["rides_per_day"].max()
        )
    if not np.isfinite(global_min) or global_max <= 0:
        raise ValueError(
            "No valid ride frequencies found."
        )
    if global_min == global_max:
        global_max = global_min * 1.01
    return global_min, global_max
def create_heatmap(
    season, boroughs, global_min, global_max
):
    print(
        f"\nCreating {season} heat map...",
        flush=True
    )
    df = load_routes(season)
    if df.empty:
        raise ValueError(
            f"No routes available for {season}."
        )
    start_x, start_y = transformer.transform(
        df["start_lng"].to_numpy(),
        df["start_lat"].to_numpy()
    )
    end_x, end_y = transformer.transform(
        df["end_lng"].to_numpy(),
        df["end_lat"].to_numpy()
    )
    segments = np.empty(
        (len(df), 2, 2),
        dtype=np.float64
    )
    segments[:, 0, 0] = start_x
    segments[:, 0, 1] = start_y
    segments[:, 1, 0] = end_x
    segments[:, 1, 1] = end_y
    rates = df["rides_per_day"].to_numpy()
    norm = colors.LogNorm(
        vmin=global_min,
        vmax=global_max,
        clip=True
    )
    intensity = np.asarray(norm(rates))
    intensity = np.clip(
        intensity, 0, 1
    )
    linewidths = (
        min_width
        + (max_width - min_width) * intensity
    )
    cmap = plt.get_cmap(color_map)
    line_colors = cmap(intensity)
    line_colors[:, 3] = (
        min_alpha
        + (max_alpha - min_alpha) * intensity**1.5
    )
    fig, ax = plt.subplots(
        figsize=(12, 12)
    )
    fig.patch.set_facecolor("white")
    boroughs.plot(
        ax=ax,
        facecolor="#f0f0f0",
        edgecolor="#999999",
        linewidth=0.5,
        zorder=1
    )
    line_collection = LineCollection(
        segments,
        colors=line_colors,
        linewidths=linewidths,
        zorder=2,
        rasterized=True
    )
    ax.add_collection(line_collection)
    boroughs.boundary.plot(
        ax=ax,
        color="#777777",
        linewidth=0.4,
        alpha=0.6,
        zorder=3
    )
    xmin, ymin, xmax, ymax = boroughs.total_bounds
    x_padding = (xmax - xmin) * 0.03
    y_padding = (ymax - ymin) * 0.03
    ax.set_xlim(
        xmin - x_padding,
        xmax + x_padding
    )
    ax.set_ylim(
        ymin - y_padding,
        ymax + y_padding
    )
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title(
        f"Citi Bike {season.title()} Trip Flows\n"
        "New York City | 2024–2025",
        fontsize=17,
        pad=18
    )
    sm = plt.cm.ScalarMappable(
        cmap=cmap,
        norm=norm
    )
    sm.set_array([])
    colorbar = fig.colorbar(
        sm,
        ax=ax,
        fraction=0.035,
        pad=0.025
    )
    colorbar.set_label(
        "Average rides per day per route (log scale)",
        fontsize=10
    )
    ticks = [
        value for value in [0.5, 1, 2, 5, 10, 20, 50]
        if global_min <= value <= global_max
    ]
    colorbar.set_ticks(ticks)
    colorbar.set_ticklabels([str(value) for value in ticks])
    colorbar.minorticks_off()
    if minimum_rides_per_day is None:
        subtitle = (
            f"Top {len(df):,} origin-destination corridors"
        )
    else:
        subtitle = (
            f"Routes averaging at least "
            f"{minimum_rides_per_day} rides per day"
        )
    fig.text(
        0.5,
        0.045,
        subtitle,
        ha="center",
        fontsize=10,
        color="#555555"
    )
    fig.text(
        0.5,
        0.025,
        "Source: Citi Bike System Data | Straight-line trip connections",
        ha="center",
        fontsize=9,
        color="#777777"
    )
    output_file = map_directory / f"{season}.png"
    fig.savefig(
        output_file,
        dpi=250,
        facecolor="white"
    )
    plt.close(fig)
    print(
        f"Saved {output_file}",
        flush=True
    )
def main():
    map_directory.mkdir(
        parents=True,
        exist_ok=True
    )
    print(
        "Loading NYC borough boundaries...",
        flush=True
    )
    boroughs = gpd.read_file(boundary_file)
    if boroughs.crs is None:
        boroughs = boroughs.set_crs(
            source_crs
        )
    boroughs = boroughs.to_crs(
        target_crs
    )
    print(
        "\nCalculating shared color scale...",
        flush=True
    )
    global_min, global_max = get_global_scale()
    print(
        f"Minimum: {global_min:.4f} rides/day",
        flush=True
    )
    print(
        f"Maximum: {global_max:.2f} rides/day",
        flush=True
    )
    for season in seasons:
        create_heatmap(
            season,
            boroughs,
            global_min,
            global_max
        )
    print(
        "\nAll four seasonal heat maps completed!",
        flush=True
    )
if __name__ == "__main__":
    main()
