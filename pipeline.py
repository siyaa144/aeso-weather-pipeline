"""
Core data‑processing functions for the AESO load and weather integration
pipeline.  Functions defined here perform ingestion, cleaning, feature
engineering, validation and visualisation.  Each function is designed to be
composable and easy to test.

The pipeline makes minimal assumptions about the structure of the input files.
The load data must contain `DATE` and `HOUR ENDING` columns (any case) and
one or more numeric columns representing demand for individual planning
areas.  The weather data must contain a `timestamp` column and a
`temperature` column.  Timestamps are parsed into timezone‑naïve pandas
datetimes.  Missing temperature values are linearly interpolated.

The functions use Pandas extensively and should handle reasonably large
datasets (hundreds of thousands of rows) without special tuning.  For
datasets spanning multiple years, be mindful of memory consumption when
loading into a single DataFrame.
"""

from __future__ import annotations

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from typing import Tuple, Iterable


def read_load_data(path: str) -> pd.DataFrame:
    """Read AESO load data from a CSV or Excel file and normalise timestamps.

    The AESO data uses a separate date column and an hour‑ending column.  The
    hour ending runs from 1 to 24, representing the hour that ends at that
    time.  For example, hour ending = 1 corresponds to the 00:00–01:00
    period.  This function converts the date and hour into a proper
    timestamp and sets it as the index.

    Parameters
    ----------
    path : str
        File system path to a CSV or Excel file.  Files with `.xls` or
        `.xlsx` extensions are read using `pd.read_excel`; all other
        extensions are assumed to be CSV.

    Returns
    -------
    pd.DataFrame
        DataFrame with a `timestamp` index and one column per planning area.
    """
    # Detect file type based on extension
    if path.lower().endswith(('.xls', '.xlsx')):
        # Try to locate a sheet containing the load data.  Some AESO workbooks
        # include a "Notes" sheet before the actual data sheet.  If a sheet
        # called "Load by AESO Planning Area" exists, use it; otherwise
        # default to the first sheet.
        xl = pd.ExcelFile(path)
        sheet_name = None
        for name in xl.sheet_names:
            if 'load' in name.lower():
                sheet_name = name
                break
        if sheet_name is None:
            sheet_name = xl.sheet_names[0]
        # Skip the first row in case it contains notes, as observed in the
        # sample data.  If the sheet does not contain notes, this will
        # correctly treat the first row as the header because Pandas will
        # infer the header row.
        df = pd.read_excel(path, sheet_name=sheet_name, skiprows=1)
    else:
        df = pd.read_csv(path, skiprows=0)

    # Normalise column names
    df.columns = [str(col).strip().upper() for col in df.columns]

    # Ensure DATE and HOUR ENDING exist
    if 'DATE' not in df.columns or 'HOUR ENDING' not in df.columns:
        raise ValueError(
            'Load data must include DATE and HOUR ENDING columns. Found: '
            f"{df.columns[:5].tolist()}…"
        )

    # Convert DATE to datetime (date only)
    df['DATE'] = pd.to_datetime(df['DATE'])

    # Convert HOUR ENDING (1–24) into 0–23 hour.  Hour ending 24 wraps to
    # midnight of the next day.
    # Some AESO files include footnote flags (e.g. "02X") in the hour column.
    # Convert to numeric and drop any rows where conversion fails.
    hour = pd.to_numeric(df['HOUR ENDING'], errors='coerce') % 24
    # Remove rows with missing hour values
    mask_valid_hour = hour.notna()
    df = df.loc[mask_valid_hour].copy()
    hour = hour[mask_valid_hour].astype(int)

    # Build timestamp: date + hour
    df['timestamp'] = df['DATE'] + pd.to_timedelta(hour, unit='h')

    # Drop original date and hour columns
    df = df.drop(columns=['DATE', 'HOUR ENDING'])

    # Set timestamp as index
    df = df.set_index('timestamp')

    # Convert all remaining columns to numeric, coercing errors to NaN
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    return df


def read_weather_data(path: str) -> pd.DataFrame:
    """Read weather data from CSV/Excel and normalise timestamp column.

    The weather file must contain a `timestamp` column.  The timestamp may
    include 12‑hour AM/PM format; this function uses Pandas to parse it
    regardless.  The file must also include a `temperature` column (case
    insensitive).

    Parameters
    ----------
    path : str
        Path to the weather data file.

    Returns
    -------
    pd.DataFrame
        A DataFrame indexed by timestamp with a single column `temperature`.
    """
    # Determine file type
    if path.lower().endswith(('.xls', '.xlsx')):
        df = pd.read_excel(path, sheet_name=0)
    else:
        df = pd.read_csv(path)

    # Normalise columns
    df.columns = [str(c).strip().lower() for c in df.columns]
    if 'timestamp' not in df.columns:
        raise ValueError('Weather data must contain a timestamp column')

    # Find the temperature column; accept several variants
    temp_col_candidates = [c for c in df.columns if 'temp' in c]
    if not temp_col_candidates:
        raise ValueError(
            'Weather data must contain a temperature column (e.g. "temperature").'
        )
    temperature_column = temp_col_candidates[0]

    # Parse timestamps.  Pandas can handle most common formats including
    # 12‑hour clocks with AM/PM.
    df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')

    # Keep only timestamp and temperature
    weather = df[['timestamp', temperature_column]].rename(
        columns={temperature_column: 'temperature'}
    )

    # Drop rows with invalid timestamps
    weather = weather.dropna(subset=['timestamp'])
    weather = weather.set_index('timestamp').sort_index()

    # Convert temperature to numeric
    weather['temperature'] = pd.to_numeric(weather['temperature'], errors='coerce')

    return weather


def handle_missing_values(load: pd.DataFrame, weather: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Fill missing values in load and weather datasets.

    * Load data: forward fill missing values within each column, then backward
      fill as a fallback.  This approach assumes that missing demand values
      are rare and can be approximated by neighbouring values.
    * Weather data: linearly interpolate missing temperature values based on
      time.  Boundary NaNs are forward/backward filled.

    Parameters
    ----------
    load : pd.DataFrame
        DataFrame of load values indexed by timestamp.
    weather : pd.DataFrame
        DataFrame of temperature values indexed by timestamp.

    Returns
    -------
    Tuple[pd.DataFrame, pd.DataFrame]
        A pair of DataFrames with missing values filled.
    """
    # Fill missing load values by forward fill then backward fill
    load_filled = load.ffill().bfill()

    # Interpolate weather temperature.  Use time interpolation to respect
    # irregular timestamp spacing (if present).
    temp = weather['temperature']
    interp = temp.interpolate(method='time')
    interp = interp.ffill().bfill()
    weather_filled = pd.DataFrame({'temperature': interp})

    return load_filled, weather_filled


def compute_total_load(load: pd.DataFrame) -> pd.Series:
    """Compute total system load across all planning areas.

    Parameters
    ----------
    load : pd.DataFrame
        DataFrame containing numeric columns for each planning area.

    Returns
    -------
    pd.Series
        Total load for each timestamp.
    """
    return load.sum(axis=1, skipna=True)


def compute_thermal_stress(temperature: pd.Series, total_load: pd.Series) -> pd.Series:
    """Compute a simple Thermal Stress Index.

    The index is labelled "Critical" when the temperature is below –25 °C
    **and** the total load exceeds 11 000 MW.  Otherwise, it is labelled
    "Normal".  This rule is arbitrary but mirrors how an operational
    threshold might be defined.

    Parameters
    ----------
    temperature : pd.Series
        Series of temperatures in degrees Celsius.
    total_load : pd.Series
        Series of total system load in MW.

    Returns
    -------
    pd.Series
        Categorical series containing "Critical" or "Normal".
    """
    status = np.where((temperature < -25) & (total_load > 11000), 'Critical', 'Normal')
    return pd.Series(status, index=temperature.index, name='thermal_stress')


def validate_data(total_load: pd.Series) -> pd.Series:
    """Validate load values and flag anomalies.

    A load value is considered valid if it is non‑negative and does not exceed
    20 000 MW.  Values outside this range are flagged as invalid.

    Parameters
    ----------
    total_load : pd.Series
        Total load per timestamp.

    Returns
    -------
    pd.Series
        Boolean series where True indicates a valid measurement.
    """
    valid = (total_load >= 0) & (total_load <= 20000)
    return valid


def merge_datasets(load: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """Merge load and weather data on the timestamp index.

    Performs an inner join to keep only timestamps present in both datasets.  If
    you want to preserve all timestamps from either dataset, change the join
    type accordingly.

    Parameters
    ----------
    load : pd.DataFrame
        DataFrame indexed by timestamp containing load per area.
    weather : pd.DataFrame
        DataFrame indexed by timestamp containing temperature.

    Returns
    -------
    pd.DataFrame
        Merged DataFrame with columns for temperature, total_load, thermal stress
        and validity flag.
    """
    # Compute total load before merging
    total_load = compute_total_load(load)

    # Merge on timestamp; intersection of indices
    merged = pd.concat(
        [weather['temperature'], total_load.rename('total_load')], axis=1, join='inner'
    )

    # Compute features
    merged['thermal_stress'] = compute_thermal_stress(merged['temperature'], merged['total_load'])

    # Validation flag
    merged['valid'] = validate_data(merged['total_load'])

    return merged


def profile_validation(valid_series: pd.Series) -> Tuple[float, float]:
    """Compute the fraction of records passing and failing validation.

    Parameters
    ----------
    valid_series : pd.Series
        Boolean series indicating valid records.

    Returns
    -------
    Tuple[float, float]
        Tuple of (pass_fraction, fail_fraction).
    """
    total = len(valid_series)
    passed = valid_series.sum()
    failed = total - passed
    pass_fraction = passed / total if total > 0 else 0.0
    fail_fraction = failed / total if total > 0 else 0.0
    return pass_fraction, fail_fraction


def create_correlation_plot(df: pd.DataFrame, output_path: str) -> None:
    """Create a dual‑axis line plot for temperature and total load.

    The plot uses the left y‑axis for load (MW) and the right y‑axis for
    temperature (°C).  Only a subset of the data is plotted if the time range
    is very large to maintain readability.

    Parameters
    ----------
    df : pd.DataFrame
        Merged DataFrame containing columns `temperature` and `total_load`.
    output_path : str
        File path where the PNG figure will be saved.
    """
    # Downsample if dataset is very long (>5000 points) for plotting
    plot_df = df.copy()
    if len(plot_df) > 5000:
        plot_df = plot_df.iloc[:: int(len(plot_df) / 5000)]

    fig, ax1 = plt.subplots(figsize=(10, 6))

    # Plot load on primary axis
    ax1.plot(plot_df.index, plot_df['total_load'], color='tab:blue', label='Total Load (MW)')
    ax1.set_xlabel('Timestamp')
    ax1.set_ylabel('Total Load (MW)', color='tab:blue')
    ax1.tick_params(axis='y', labelcolor='tab:blue')
    ax1.xaxis.set_major_locator(MaxNLocator(nbins=10, prune='both'))

    # Secondary axis for temperature
    ax2 = ax1.twinx()
    ax2.plot(plot_df.index, plot_df['temperature'], color='tab:red', label='Temperature (°C)')
    ax2.set_ylabel('Temperature (°C)', color='tab:red')
    ax2.tick_params(axis='y', labelcolor='tab:red')

    # Title and legend
    plt.title('Temperature vs. Total Load')
    fig.tight_layout()
    # Combined legend
    lines, labels = [], []
    for ax in [ax1, ax2]:
        line, label = ax.get_legend_handles_labels()
        lines += line
        labels += label
    ax1.legend(lines, labels, loc='upper right')

    plt.savefig(output_path)
    plt.close(fig)
