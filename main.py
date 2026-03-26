"""
Command‑line entry point for the AESO/Environment Canada data pipeline.

This script ties together ingestion, cleaning, feature engineering, validation
and visualisation.  It accepts the paths to your load and weather data
files as arguments and writes a cleaned CSV, a validation report, and a
correlation plot into an output directory.

Example usage:

    python main.py \
        --load-file sample_data/aeso_load_2011_2017.xlsx \
        --weather-file sample_data/synthetic_weather.csv \
        --output-dir output

The script prints a brief summary of the data quality checks to the
console and saves a more detailed report to `validation_report.txt` in
the output directory.
"""

import argparse
import os
from pathlib import Path
import sys
import textwrap

import pandas as pd

from . import pipeline


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Run the AESO/Environment Canada data pipeline.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent('''\
        This script reads two files: a load data file and a weather data
        file.  It cleans and merges them, computes a simple Thermal Stress
        Index, validates the data and outputs the results.  For details see
        the README in the repository root.
        ''')
    )
    parser.add_argument('--load-file', required=True, help='Path to AESO load file (CSV or Excel)')
    parser.add_argument('--weather-file', required=True, help='Path to weather data file (CSV or Excel)')
    parser.add_argument('--output-dir', default='output', help='Directory to write results to')
    return parser.parse_args(argv)


def write_validation_report(pass_frac: float, fail_frac: float, path: Path) -> None:
    """Write a simple textual validation summary to file.

    Parameters
    ----------
    pass_frac : float
        Fraction of rows passing validation.
    fail_frac : float
        Fraction of rows failing validation.
    path : Path
        Location to write the report.
    """
    with open(path, 'w') as f:
        f.write('Data validation report\n')
        f.write('----------------------\n')
        f.write(f'Total rows: 100%\n')
        f.write(f'Passed: {pass_frac*100:.2f}%\n')
        f.write(f'Failed: {fail_frac*100:.2f}%\n')


def main(argv: list[str]) -> int:
    args = parse_args(argv)

    # Ensure output directory exists
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Read input data
    print('Reading load data…')
    load_raw = pipeline.read_load_data(args.load_file)
    print(f'Loaded {len(load_raw)} load records.')

    print('Reading weather data…')
    weather_raw = pipeline.read_weather_data(args.weather_file)
    print(f'Loaded {len(weather_raw)} weather records.')

    # Handle missing values
    load_clean, weather_clean = pipeline.handle_missing_values(load_raw, weather_raw)
    print('Filled missing values.')

    # Merge and compute features
    merged = pipeline.merge_datasets(load_clean, weather_clean)
    print(f'Merged into {len(merged)} records.')

    # Profile validation
    pass_frac, fail_frac = pipeline.profile_validation(merged['valid'])
    print(f'Validation: {pass_frac*100:.2f}% passed, {fail_frac*100:.2f}% failed.')

    # Write cleaned data
    cleaned_path = out_dir / 'cleaned_data.csv'
    merged.to_csv(cleaned_path, index=True)
    print(f'Cleaned data saved to {cleaned_path}')

    # Write validation report
    report_path = out_dir / 'validation_report.txt'
    write_validation_report(pass_frac, fail_frac, report_path)
    print(f'Validation report saved to {report_path}')

    # Create plot
    plot_path = out_dir / 'correlation_plot.png'
    pipeline.create_correlation_plot(merged, plot_path)
    print(f'Correlation plot saved to {plot_path}')

    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
