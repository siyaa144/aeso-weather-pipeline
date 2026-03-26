# Grid Load and Weather Data Pipeline

This project implements a small but complete data‑processing pipeline that unifies
hourly electricity demand from the Alberta Electric System Operator (AESO) with
hourly temperature measurements from Environment and Climate Change Canada.  It
was built as a hands‑on demonstration of the skills required by a typical data
engineering role:

* **Data ingestion** – reading disparate CSV/Excel files and unifying their
  timestamp formats so they can be joined.
* **Data cleansing** – interpolating missing measurements and filtering out
  obviously bad values.
* **Feature engineering** – computing a derived “Thermal Stress Index” that
  characterises periods of high demand coupled with extreme cold.
* **Data validation and profiling** – performing range checks and summarising
  the proportion of records that pass or fail validation.
* **Reporting and visualisation** – saving a cleaned dataset, generating a
  simple correlation plot between demand and temperature, and outputting a
  textual validation report.  The final dataset can be loaded into Power BI
  or another BI tool for further exploration.

This repository is not meant to be a polished product; rather it is a
mini‑application designed to showcase your ability to build repeatable data
pipelines in Python.  The code is thoroughly commented to help interviewers
understand your approach and reasoning.

## Directory structure

```
data_pipeline_app/
├── main.py                # Entry point for the pipeline
├── pipeline.py            # Contains the core transformation functions
├── requirements.txt       # Python package dependencies
├── sample_data/
│   └── synthetic_weather.csv     # Example weather data used for testing
└── README.md             # This file
```

## Getting started

1. **Install dependencies**

   Create and activate a virtual environment (optional), then install the
   required packages:

   ```sh
   pip install -r requirements.txt
   ```

2. **Prepare your data**

   The pipeline expects two inputs:

   * An AESO load file in CSV or Excel format containing columns named
     `DATE` (date string) and `HOUR ENDING` (integer 1–24) together with one
     or more numeric columns representing demand by planning area.  You
     should supply this file yourself.  The AESO publishes historical load
     datasets on its website (see the “Hourly load by area and region” data
     request【980565423371391†L252-L273】), or you can adapt the script to work with
     your own internal data.
   * A weather file containing two columns – `timestamp` and `temperature`.  The
     timestamp should be a string that can be parsed by Pandas.  If your
     source data uses a 12‑hour clock with “AM/PM”, it will be converted to
     24‑hour time automatically.  A small synthetic example file is provided
     under `sample_data/`.

   Place your files anywhere on disk and supply their paths when running the
   script.

3. **Run the pipeline**

   Execute the main script from the repository root, specifying the paths to
   your load and weather data.  For example:

   ```sh
   python data_pipeline_app/main.py \
       --load-file path/to/your/aeso_load_file.xlsx \
       --weather-file data_pipeline_app/sample_data/synthetic_weather.csv \
       --output-dir output
   ```

   The script will read the input data, perform cleaning, feature
   engineering and validation, and then write the following into the
   specified output directory:

   * `cleaned_data.csv` – the merged, cleaned dataset with the thermal stress
     index and validation flags.
   * `validation_report.txt` – a human‑readable summary of how many rows
     passed validation checks.
   * `correlation_plot.png` – a simple line chart overlaying demand and
     temperature over time.

## How it works

The core logic lives in `pipeline.py`.  A high‑level overview of each phase is
outlined below:

1. **Ingestion and normalisation** – The load file may use a date column and
   a separate “hour ending” column (1–24) while the weather file may use a
   12‑hour clock with AM/PM.  These are converted into a unified 24‑hour
   `datetime` index so the two datasets can be merged.

2. **Null handling** – Missing temperature values are linearly interpolated
   between the nearest available observations.  Missing demand values (which
   are unusual but possible) are forward‑filled, then backward‑filled as a
   fallback.

3. **Feature engineering** – The total system demand is computed as the sum
   across all planning areas.  A new column, `thermal_stress`, classifies
   each row as “Critical” when the temperature is below –25 °C **and** the
   total demand exceeds 11 000 MW.  Otherwise, the status is “Normal”.

4. **Validation and profiling** – The script enforces simple domain rules:
   negative power values or values above 20 000 MW are flagged as invalid.
   A summary report shows what percentage of rows passed these checks.

5. **Visualisation** – A dual‑axis line chart is created to illustrate the
   relationship between temperature and load.  This can help identify
   correlations and inform further analysis.

## Next steps / Power BI integration

The cleaned CSV can be loaded directly into Power BI.  Once imported, you
could use the **Key Influencers** visual to build a simple machine learning
model that predicts whether the thermal stress status is critical based on
temperature and other factors (e.g. time of day or day of week).  The
provided data model lays the foundation for these explorations.

## License

This project is provided under the MIT License.  See the LICENSE file for
details.