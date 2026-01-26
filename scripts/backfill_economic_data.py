#!/usr/bin/env python3
"""
Backfill Historical Economic Data (2015-present)

Loads historical data in yearly chunks to avoid API rate limits.
Processes one year at a time with progress tracking.

Usage:
    python scripts/backfill_economic_data.py --start-year 2015
    python scripts/backfill_economic_data.py --start-year 2020 --end-year 2024
    python scripts/backfill_economic_data.py --start-year 2020 --data-type fred
"""

import sys
import io
import argparse
from pathlib import Path
from datetime import datetime
import time

# Windows console encoding fix
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, str(Path(__file__).parent.parent))

from data.census_api import CensusBuildingPermitsClient
from data.fred_api import FREDClient
from data.bls_api import BLSClient
from services.economic_data_loader import EconomicDataLoader
from services.economic_calculator import EconomicCalculator
from config.settings import settings


def backfill_year(
    year: int,
    data_type: str,
    census_client,
    fred_client,
    bls_client,
    loader,
    calculator
):
    """
    Backfill data for a specific year

    Args:
        year: Year to backfill
        data_type: Type of data ('all', 'census', 'fred', 'bls')
        census_client: Census API client
        fred_client: FRED API client
        bls_client: BLS API client
        loader: Data loader service
        calculator: Calculator service

    Returns:
        Dict with counts of records loaded
    """
    results = {
        "census": 0,
        "fred": 0,
        "bls": 0,
        "cli_months": 0
    }

    start_date = f"{year}-01-01"
    end_date = f"{year}-12-31"

    print(f"\nBackfilling {year} ({data_type} data)...")

    # ========================================================================
    # Census Building Permits
    # ========================================================================
    if data_type in ["all", "census"]:
        print(f"\n  Census Building Permits for {year}...")
        try:
            # Placeholder - Census API implementation needed
            permits = []

            if permits:
                inserted = loader.load_building_permits(
                    permits,
                    source_file=f"census_backfill_{year}"
                )
                results["census"] = inserted
                print(f"    Loaded {inserted} permits")
            else:
                print("    No Census data (placeholder API)")

        except Exception as e:
            print(f"    Error: {e}")

    # ========================================================================
    # FRED Economic Indicators
    # ========================================================================
    if data_type in ["all", "fred"]:
        print(f"\n  FRED Economic Indicators for {year}...")
        try:
            # Fetch Austin indicators
            austin_data = fred_client.fetch_austin_economic_indicators(
                start_date=start_date,
                end_date=end_date
            )

            all_observations = []
            for indicator_name, observations in austin_data.items():
                all_observations.extend(observations)

            # Fetch Texas housing indicators
            housing_data = fred_client.fetch_texas_housing_indicators(
                start_date=start_date,
                end_date=end_date
            )

            for indicator_name, observations in housing_data.items():
                all_observations.extend(observations)

            if all_observations:
                inserted = loader.load_fred_indicators(
                    all_observations,
                    source_file=f"fred_backfill_{year}"
                )
                results["fred"] = inserted
                print(f"    Loaded {inserted} observations")
            else:
                print("    No FRED data fetched")

            # Rate limit pause between years
            time.sleep(1.0)

        except Exception as e:
            print(f"    Error: {e}")

    # ========================================================================
    # BLS Employment Data
    # ========================================================================
    if data_type in ["all", "bls"]:
        print(f"\n  BLS Employment Data for {year}...")
        try:
            # Fetch Austin MSA employment
            austin_employment = bls_client.fetch_austin_metro_employment(
                start_year=year,
                end_year=year
            )

            all_employment = austin_employment.copy()

            # Fetch county employment (limited to avoid rate limits)
            county_fips_list = [
                settings.COUNTY_FIPS_MAP.get(county)
                for county in settings.TARGET_COUNTIES[:3]  # First 3 counties
                if county in settings.COUNTY_FIPS_MAP
            ]

            for fips in county_fips_list:
                try:
                    county_employment = bls_client.fetch_county_employment(
                        county_fips=fips,
                        start_year=year,
                        end_year=year
                    )
                    all_employment.extend(county_employment)
                except Exception as e:
                    print(f"    County {fips} error: {e}")

            if all_employment:
                inserted = loader.load_bls_employment(
                    all_employment,
                    source_file=f"bls_backfill_{year}"
                )
                results["bls"] = inserted
                print(f"    Loaded {inserted} records")
            else:
                print("    No BLS data fetched")

            # Rate limit pause between years (BLS has strict daily limits)
            time.sleep(2.0)

        except Exception as e:
            print(f"    Error: {e}")

    # ========================================================================
    # Calculate CLI for this year
    # ========================================================================
    if data_type == "all":
        print(f"\n  Calculating CLI for {year}...")
        try:
            county_fips_list = [
                settings.COUNTY_FIPS_MAP.get(county)
                for county in settings.TARGET_COUNTIES
                if county in settings.COUNTY_FIPS_MAP
            ]

            total_months = 0
            for fips in county_fips_list:
                months = calculator.calculate_market_indicators(
                    county_fips=fips,
                    start_month=start_date,
                    end_month=end_date
                )
                total_months += months

            results["cli_months"] = total_months
            print(f"    Calculated CLI for {total_months} county-months")

        except Exception as e:
            print(f"    Error: {e}")

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Backfill historical economic data"
    )
    parser.add_argument(
        "--start-year",
        type=int,
        required=True,
        help="Start year for backfill (e.g., 2015)"
    )
    parser.add_argument(
        "--end-year",
        type=int,
        help="End year for backfill (defaults to current year)"
    )
    parser.add_argument(
        "--data-type",
        choices=["all", "census", "fred", "bls"],
        default="all",
        help="Type of data to backfill (default: all)"
    )

    args = parser.parse_args()

    start_year = args.start_year
    end_year = args.end_year or datetime.now().year

    if end_year < start_year:
        print("[ERROR] End year must be >= start year")
        sys.exit(1)

    print("=" * 70)
    print("FirstLook: Economic Data Historical Backfill")
    print("=" * 70)
    print(f"\nBackfilling: {start_year} to {end_year}")
    print(f"Data type: {args.data_type}")
    print(f"Target counties: {', '.join(settings.TARGET_COUNTIES)}")
    print()

    # Initialize clients and services
    census_client = CensusBuildingPermitsClient()
    fred_client = FREDClient()
    bls_client = BLSClient()
    loader = EconomicDataLoader()
    calculator = EconomicCalculator()

    # Track totals
    total_results = {
        "census": 0,
        "fred": 0,
        "bls": 0,
        "cli_months": 0
    }

    # Process each year
    years = list(range(start_year, end_year + 1))
    for i, year in enumerate(years, 1):
        print("\n" + "=" * 70)
        print(f"Processing Year {year} ({i}/{len(years)})")
        print("=" * 70)

        try:
            results = backfill_year(
                year=year,
                data_type=args.data_type,
                census_client=census_client,
                fred_client=fred_client,
                bls_client=bls_client,
                loader=loader,
                calculator=calculator
            )

            # Update totals
            for key in total_results:
                total_results[key] += results.get(key, 0)

            print(f"\n[SUCCESS] Year {year} complete")
            print(f"  Census: {results['census']} records")
            print(f"  FRED: {results['fred']} records")
            print(f"  BLS: {results['bls']} records")
            print(f"  CLI: {results['cli_months']} county-months")

        except Exception as e:
            print(f"\n[ERROR] Year {year} failed: {e}")
            # Continue with next year

        # Pause between years to respect rate limits
        if i < len(years):
            print("\nPausing 3 seconds before next year...")
            time.sleep(3.0)

    # ========================================================================
    # Final Summary
    # ========================================================================
    print("\n" + "=" * 70)
    print("Historical Backfill - Complete")
    print("=" * 70)
    print(f"\nProcessed: {start_year} to {end_year} ({len(years)} years)")
    print("\nTotal Records Loaded:")
    print(f"  Census Building Permits: {total_results['census']:,}")
    print(f"  FRED Economic Indicators: {total_results['fred']:,}")
    print(f"  BLS Employment Data: {total_results['bls']:,}")
    print(f"  CLI Calculations: {total_results['cli_months']:,} county-months")

    # Get final data summary
    print("\n" + "=" * 70)
    print("Final Data Summary")
    print("=" * 70)
    summary = loader.get_loaded_data_summary()
    for source, stats in summary.items():
        print(f"\n{source}:")
        for key, value in stats.items():
            print(f"  {key}: {value}")

    print("\nNext steps:")
    print("  1. Link economic signals to leads:")
    print("     python scripts/calculate_commercial_lag_index.py --months-back 24")
    print("\n  2. Refresh market dashboard:")
    print("     psql -d firstlook -c \"SELECT app.refresh_market_dashboard();\"")
    print("\n  3. View high-opportunity markets:")
    print("     SELECT * FROM app.market_dashboard WHERE high_opportunity_flag = true;")
    print()


if __name__ == "__main__":
    main()
