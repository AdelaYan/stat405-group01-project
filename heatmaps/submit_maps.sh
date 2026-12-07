#!/bin/bash
#SBATCH --job-name=citibike-maps
#SBATCH --partition=short
#SBATCH --time=1-00:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --output=logs/maps-%j.out
#SBATCH --error=logs/maps-%j.err
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
echo "Starting seasonal heat map generation..."
date
hostname
source .venv/bin/activate
export MPLCONFIGDIR="$PWD/.matplotlib"
mkdir -p "$MPLCONFIGDIR"
python --version
python -c 'import pandas, numpy, geopandas, shapely, matplotlib; print("All packages loaded!")'
python -u scripts/create_heatmaps.py
echo "All seasonal heat maps generated!"
date
