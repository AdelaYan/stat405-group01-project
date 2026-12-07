#!/bin/bash
#SBATCH --job-name=citibike-process
#SBATCH --partition=short
#SBATCH --time=1-00:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --output=logs/process-%j.out
#SBATCH --error=logs/process-%j.err
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
echo "Starting Citi Bike processing..."
date
hostname
source .venv/bin/activate
echo "Python location:"
which python
echo "Python version:"
python --version
python -c 'import pandas, numpy, geopandas, shapely, matplotlib; print("All required packages loaded!")'
python -m py_compile scripts/process_data.py
python -u scripts/process_data.py
echo "Citi Bike processing completed!"
date
