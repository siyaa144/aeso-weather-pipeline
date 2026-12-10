# AESO Grid Load + Weather Data Pipeline

A Python pipeline that joins hourly electricity demand from the **Alberta Electric System
Operator (AESO)** with hourly temperature data, cleans and validates it, and flags periods of
high demand during extreme cold.

## What it does

1. **Ingests** an AESO load file (CSV or Excel) and a weather file, and converts their
   different time formats into one hourly timestamp. AESO uses a date plus an "hour ending"
   column (1–24); the weather data uses a 12-hour AM/PM clock.
2. **Cleans** the data: missing temperatures are interpolated over time, and missing load
   values are forward/back-filled.
3. **Adds a feature**: total system load across all planning areas, and a *Thermal Stress*
   flag: `Critical` when it's below −25 °C **and** load is over 11,000 MW.
4. **Validates** every row: load must be between 0 and 20,000 MW. A report shows the share of
   rows that passed.
5. **Outputs** a cleaned CSV (ready for Power BI), a validation report and a load vs.
   temperature chart.

## Files

| File | Purpose |
|---|---|
| `main.py` | Command-line entry point: runs each step and writes the outputs |
| `pipeline.py` | The ingestion, cleaning, feature and validation functions |
| `aeso_load_sample.csv` | 48 hours of AESO load by planning area (Jan 2011) |
| `synthetic_weather.csv` | 48 hours of **synthetic** temperature data for testing |
| `requirements.txt` | Python dependencies |

## Run it

`main.py` is written as part of a package, so clone the repo into a folder name Python can
import (underscores, not hyphens) and run it as a module from the folder above it:

```bash
git clone https://github.com/siyaa144/aeso-weather-pipeline.git aeso_weather_pipeline
python3 -m venv .venv && source .venv/bin/activate
pip install pandas numpy matplotlib

python -m aeso_weather_pipeline.main \
    --load-file aeso_weather_pipeline/aeso_load_sample.csv \
    --weather-file aeso_weather_pipeline/synthetic_weather.csv \
    --output-dir output
```

Output in `output/`:

- `cleaned_data.csv`: merged hourly data with `total_load`, `thermal_stress` and `valid` columns
- `validation_report.txt`: pass/fail percentages
- `correlation_plot.png`: total load and temperature over time on two axes

To use real data, download historical hourly load from AESO and hourly temperatures from
Environment and Climate Change Canada, then pass those files instead. The load file needs
`DATE` and `HOUR ENDING` columns; the weather file needs `timestamp` and a temperature column.

## Next steps

- Load `cleaned_data.csv` into Power BI and use the Key Influencers visual to see what drives
  `Critical` periods (hour of day, day of week, temperature)
- Add unit tests for the timestamp conversion and validation rules
