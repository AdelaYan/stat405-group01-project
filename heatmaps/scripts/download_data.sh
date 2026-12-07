#!/bin/bash
set -euo pipefail
script_directory="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_directory="$(dirname "$script_directory")"
base_url="https://s3.amazonaws.com/tripdata"
output_directory="$project_directory/data/raw"
mkdir -p "$output_directory"
for year in 2024 2025; do
    for month in {01..12}; do
        filename="${year}${month}-citibike-tripdata.zip"
        url="${base_url}/${filename}"
        destination="${output_directory}/${filename}"
        temporary="${destination}.part"
        if [[ -s "$destination" ]] &&
           python -m zipfile -t "$destination" >/dev/null 2>&1; then
            echo "Already downloaded: $filename"
            continue
        fi
        echo "Downloading: $filename"
        if ! curl --fail --location \
                  --retry 5 \
                  --retry-delay 3 \
                  --connect-timeout 30 \
                  --continue-at - \
                  --output "$temporary" \
                  "$url"; then
            echo "Download failed: $filename"
            exit 1
        fi
        if ! python -m zipfile -t "$temporary" >/dev/null; then
            echo "Invalid ZIP file: $filename"
            rm -f "$temporary"
            exit 1
        fi
        mv "$temporary" "$destination"
        echo "Finished: $filename"
    done
done
echo "All 24 monthly downloads completed!"
