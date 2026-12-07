Files
- scripts/download_data.sh: Downloads monthly Citi Bike datasets
- scripts/process_data.py: Cleans, filters, and aggregates trip data by season and origin-destination connection
- scripts/create_heatmaps.py: Creates four seasonal heat maps
- submit_process.sh: Submits data processing job through SLURM
- submit_maps.sh: Submits heat map creating job through SLURM
- requirements.txt: Lists Python package dependencies
- nyc_borough_boundaries.geojson: Contains boundaries of New York City's boroughs
- maps/: Contains four final seasonal heat maps

How to Build the Heat Maps
1. cd heatmaps
2. /usr/bin/python3.10 -m venv --copies .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p logs
3. bash scripts/download_data.sh
4. sbatch submit_process.sh
5. sbatch submit_maps.sh
(The heat maps are accessible in maps/filtered/.)
