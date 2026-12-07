#!/usr/bin/env python3
import argparse
import calendar
import sqlite3
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
project_directory = Path(__file__).resolve().parents[1]
raw_directory = project_directory / "data" / "raw"
processed_directory = project_directory / "data" / "processed"
db_path = processed_directory / "routes.sqlite"
CHUNK_SIZE = 250000
season_by_month = {
    12: "Winter",
    1: "Winter",
    2: "Winter",
    3: "Spring",
    4: "Spring",
    5: "Spring",
    6: "Summer",
    7: "Summer",
    8: "Summer",
    9: "Fall",
    10: "Fall",
    11: "Fall"
}
coordinate_columns = [
    "start_lat",
    "start_lng",
    "end_lat",
    "end_lng"
]
station_columns = [
    "start_station_id",
    "end_station_id"
]
def load_nyc_boundary():
    boundary_file = Path(
        project_directory / "nyc_borough_boundaries.geojson"
    )
    boroughs = gpd.read_file(boundary_file)
    if boroughs.crs is None:
        boroughs = boroughs.set_crs("EPSG:4326")
    else:
        boroughs = boroughs.to_crs("EPSG:4326")
    nyc_boundary = shapely.union_all(
        boroughs.geometry.values
    )
    return nyc_boundary
def endpoint_keys(station_ids, latitudes, longitudes):
    keys = []
    for station_id, lat, lng in zip(
        station_ids, latitudes, longitudes
    ):
        if pd.notna(station_id):
            station_id = str(station_id).strip()
            if station_id.lower() not in ("", "nan", "<na>", "none"):
                keys.append("station:" + station_id)
                continue
        keys.append(f"coord:{lat:.4f}:{lng:.4f}")
    return np.array(keys, dtype=object)
def process_csv(
    archive, member, season, connection, chunk_size, nyc_boundary
):
    with archive.open(member) as source:
        columns = pd.read_csv(source, nrows=0).columns.tolist()
    missing = [
        col for col in coordinate_columns
        if col not in columns
    ]
    if missing:
        raise ValueError(
            f"Missing columns in {member}: {missing}"
        )
    use_columns = coordinate_columns + [
        col for col in station_columns if col in columns
    ]
    dtype = {
        col: object
        for col in station_columns
        if col in columns
    }
    update_sql = """
        UPDATE routes
        SET
            start_lat_sum = start_lat_sum + ?,
            start_lng_sum = start_lng_sum + ?,
            end_lat_sum = end_lat_sum + ?,
            end_lng_sum = end_lng_sum + ?,
            ride_count = ride_count + ?
        WHERE
            season = ?
            AND route_key_1 = ?
            AND route_key_2 = ?
    """
    insert_sql = """
        INSERT OR IGNORE INTO routes
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    with archive.open(member) as source:
        chunks = pd.read_csv(
            source,
            usecols=use_columns,
            dtype=dtype,
            chunksize=chunk_size
        )
        for chunk_number, chunk in enumerate(chunks, start=1):
            for col in station_columns:
                if col not in chunk:
                    chunk[col] = np.nan
            for col in coordinate_columns:
                chunk[col] = pd.to_numeric(
                    chunk[col], errors="coerce"
                )
            chunk = chunk.dropna(
                subset=coordinate_columns
            )
            if chunk.empty:
                continue
            valid = (
                chunk["start_lat"].between(-90, 90)
                & chunk["end_lat"].between(-90, 90)
                & chunk["start_lng"].between(-180, 180)
                & chunk["end_lng"].between(-180, 180)
            )
            chunk = chunk.loc[valid].copy()
            if chunk.empty:
                continue
            inside_start = shapely.intersects_xy(
                nyc_boundary,
                chunk["start_lng"].to_numpy(),
                chunk["start_lat"].to_numpy()
            )
            inside_end = shapely.intersects_xy(
                nyc_boundary,
                chunk["end_lng"].to_numpy(),
                chunk["end_lat"].to_numpy()
            )
            chunk = chunk.loc[
                inside_start & inside_end
            ].copy()
            if chunk.empty:
                continue
            start_keys = endpoint_keys(
                chunk["start_station_id"],
                chunk["start_lat"],
                chunk["start_lng"]
            )
            end_keys = endpoint_keys(
                chunk["end_station_id"],
                chunk["end_lat"],
                chunk["end_lng"]
            )
            reverse = start_keys > end_keys
            route_rows = pd.DataFrame({
                "route_key_1": np.where(
                    reverse, end_keys, start_keys
                ),
                "route_key_2": np.where(
                    reverse, start_keys, end_keys
                ),
                "route_start_lat": np.where(
                    reverse,
                    chunk["end_lat"],
                    chunk["start_lat"]
                ),
                "route_start_lng": np.where(
                    reverse,
                    chunk["end_lng"],
                    chunk["start_lng"]
                ),
                "route_end_lat": np.where(
                    reverse,
                    chunk["start_lat"],
                    chunk["end_lat"]
                ),
                "route_end_lng": np.where(
                    reverse,
                    chunk["start_lng"],
                    chunk["end_lng"]
                )
            })
            route_rows["ride_count"] = 1
            grouped = (
                route_rows
                .groupby(
                    ["route_key_1", "route_key_2"],
                    sort=False
                )
                .agg({
                    "route_start_lat": "sum",
                    "route_start_lng": "sum",
                    "route_end_lat": "sum",
                    "route_end_lng": "sum",
                    "ride_count": "sum"
                })
                .reset_index()
                .rename(columns={
                    "route_start_lat": "start_lat_sum",
                    "route_start_lng": "start_lng_sum",
                    "route_end_lat": "end_lat_sum",
                    "route_end_lng": "end_lng_sum"
                })
            )
            records = [
                (
                    season,
                    str(row.route_key_1),
                    str(row.route_key_2),
                    float(row.start_lat_sum),
                    float(row.start_lng_sum),
                    float(row.end_lat_sum),
                    float(row.end_lng_sum),
                    int(row.ride_count)
                )
                for row in grouped.itertuples(index=False)
            ]
            update_records = [
                (
                    row[3],
                    row[4],
                    row[5],
                    row[6],
                    row[7],
                    row[0],
                    row[1],
                    row[2]
                )
                for row in records
            ]
            connection.executemany(update_sql, update_records)
            connection.executemany(insert_sql, records)
            connection.commit()
            print(
                f"    Processed chunk {chunk_number}",
                flush=True
            )
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--months",
        nargs="+",
        help="Optional months to process, e.g. 202401 202501"
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=CHUNK_SIZE
    )
    args = parser.parse_args()
    if args.chunk_size <= 0:
        parser.error("--chunk-size must be positive")
    if args.months:
        months = args.months
    else:
        months = [
            f"{year}{month:02d}"
            for year in (2024, 2025)
            for month in range(1, 13)
        ]
    for month_code in months:
        if (
            len(month_code) != 6
            or not month_code.isdigit()
            or month_code[:4] not in ("2024", "2025")
            or not 1 <= int(month_code[4:]) <= 12
        ):
            parser.error(f"Invalid month: {month_code}")
    processed_directory.mkdir(
        parents=True,
        exist_ok=True
    )
    if db_path.exists():
        db_path.unlink()
    for season in season_by_month.values():
        output_file = (
            processed_directory / f"{season.lower()}.csv"
        )
        if output_file.exists():
            output_file.unlink()
    connection = sqlite3.connect(str(db_path))
    try:
        connection.execute("""

            CREATE TABLE routes (

                season TEXT,
                route_key_1 TEXT,
                route_key_2 TEXT,

                start_lat_sum REAL,
                start_lng_sum REAL,

                end_lat_sum REAL,
                end_lng_sum REAL,

                ride_count INTEGER,

                PRIMARY KEY (
                    season,
                    route_key_1,
                    route_key_2
                )

            )

        """)
        season_days = {
            season: 0
            for season in set(season_by_month.values())
        }
        nyc_boundary = load_nyc_boundary()
        for month_code in months:
            year = int(month_code[:4])
            month = int(month_code[4:])
            season = season_by_month[month]
            archive_path = (
                raw_directory /
                f"{month_code}-citibike-tripdata.zip"
            )
            if not archive_path.exists():
                raise FileNotFoundError(archive_path)
            season_days[season] += calendar.monthrange(
                year, month
            )[1]
            print(
                f"\nProcessing {month_code}: {season}",
                flush=True
            )
            with zipfile.ZipFile(archive_path) as archive:
                csv_members = [
                    name for name in archive.namelist()
                    if name.lower().endswith(".csv")
                ]
                if not csv_members:
                    raise ValueError(
                        f"No CSV files found in {archive_path.name}"
                    )
                for member in csv_members:
                    print(
                        f"  Reading {member}",
                        flush=True
                    )
                    process_csv(
                        archive,
                        member,
                        season,
                        connection,
                        args.chunk_size,
                        nyc_boundary
                    )
        seasons = [
            "Winter",
            "Spring",
            "Summer",
            "Fall"
        ]
        for season in seasons:
            days = season_days[season]
            result = pd.read_sql_query(
                """
                SELECT

                    route_key_1,
                    route_key_2,

                    start_lat_sum / ride_count AS start_lat,
                    start_lng_sum / ride_count AS start_lng,

                    end_lat_sum / ride_count AS end_lat,
                    end_lng_sum / ride_count AS end_lng,

                    ride_count

                FROM routes

                WHERE season = ?

                ORDER BY ride_count DESC
                """,
                connection,
                params=(season,)
            )
            if result.empty:
                continue
            result["season_days"] = days
            result["rides_per_day"] = (
                result["ride_count"] / days
            )
            output_file = (
                processed_directory / f"{season.lower()}.csv"
            )
            result.to_csv(
                output_file,
                index=False
            )
            print(
                f"\nSaved {output_file.name}: "
                f"{len(result)} unique routes",
                flush=True
            )
    finally:
        connection.close()
    print("\nProcessing completed!")
if __name__ == "__main__":
    main()
