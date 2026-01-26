#!/usr/bin/env python3
"""
Load Economic Data for Commercial Lag Index

Fetches and loads:
1. Census Building Permits (residential + commercial)
2. FRED Economic Indicators (GDP, unemployment, housing)
3. BLS Employment Data (employment, unemployment)
4. Calculates Commercial Lag Index (CLI)
5. Links economic signals to recent leads

Usage:
    python scripts/load_economic_data.py --months-back 12
    python scripts/load_economic_data.py --start-date 2024-01-01 --end-date 2024-12-31
"""

import sys
import io
import argparse
from pathlib import Path
from datetime import datetime, timedelta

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


def main():
    parser = argparse.ArgumentParser(
        description="Load economic data for Commercial Lag Index calculation"
    )
    parser.add_argument(
        "--months-back",
        type=int,
        help="Load data for the past N months (default: 12)"
    )
    parser.add_argument(
        "--start-date",
        type=str,
        help="Start date in YYYY-MM-DD format"
    )
    parser.add_argument(
        "--end-date",
        type=str,
        help="End date in YYYY-MM-DD format (defaults to today)"
    )
    parser.add_argument(
        "--skip-census",
        action="store_true",
        help="Skip Census building permits loading"
    )
    parser.add_argument(
        "--skip-fred",
        action="store_true",
        help="Skip FRED indicators loading"
    )
    parser.add_argument(
        "--skip-bls",
        action="store_true",
        help="Skip BLS employment loading"
    )
    parser.add_argument(
        "--skip-calculation",
        action="store_true",
        help="Skip CLI calculation (only load raw data)"
    )

    args = parser.parse_args()

    # Calculate date range
    if args.start_date and args.end_date:
        start_date = args.start_date
        end_date = args.end_date
    elif args.months_back:
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=args.months_back * 30)).strftime("%Y-%m-%d")
    else:
        # Default: last 12 months
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")

    print("=" * 70)
    print("FirstLook: Economic Data Loading")
    print("=" * 70)
    print(f"\nDate range: {start_date} to {end_date}")
    print(f"Target counties: {', '.join(settings.TARGET_COUNTIES)}")
    print()

    # Initialize clients and loaders
    census_client = CensusBuildingPermitsClient()
    fred_client = FREDClient()
    bls_client = BLSClient()
    loader = EconomicDataLoader()
    calculator = EconomicCalculator()

    total_inserted = 0

    # ========================================================================
    # 1. Load Census Building Permits
    # ========================================================================
    if not args.skip_census:
        print("\n" + "=" * 70)
        print("1. Loading Census Building Permits")
        print("=" * 70)

        # Get county FIPS codes from settings
        county_fips_list = [
            settings.COUNTY_FIPS_MAP.get(county)
            for county in settings.TARGET_COUNTIES
            if county in settings.COUNTY_FIPS_MAP
        ]

        print(f"\nFetching permits for {len(county_fips_list)} counties...")
        print("NOTE: Census county-level data has limited availability.")
        print("      Consider supplementing with local data sources.\n")

        # For now, Census API returns empty data (placeholder implementation)
        # In production, you would fetch real data here
        permits = []

        if permits:
            inserted = loader.load_building_permits(
                permits,
                source_file=f"census_bps_{start_date}_{end_date}"
            )
            total_inserted += inserted
            print(f"\n[SUCCESS] Loaded {inserted} building permits")
        else:
            print("\n[INFO] No Census data loaded (API client is placeholder)")
            print("       To use real data, implement Census BPS API integration")
            print("       or load from local CSV files")

    # ========================================================================
    # 2. Load FRED Economic Indicators
    # ========================================================================
    if not args.skip_fred:
        print("\n" + "=" * 70)
        print("2. Loading FRED Economic Indicators")
        print("=" * 70)

        # Fetch Austin economic indicators
        print("\nFetching Austin metro indicators...")
        austin_data = fred_client.fetch_austin_economic_indicators(
            start_date=start_date,
            end_date=end_date
        )

        all_observations = []
        for indicator_name, observations in austin_data.items():
            print(f"  - {indicator_name}: {len(observations)} observations")
            all_observations.extend(observations)

        # Fetch Texas housing indicators
        print("\nFetching Texas housing indicators...")
        housing_data = fred_client.fetch_texas_housing_indicators(
            start_date=start_date,
            end_date=end_date
        )

        for indicator_name, observations in housing_data.items():
            print(f"  - {indicator_name}: {len(observations)} observations")
            all_observations.extend(observations)

        if all_observations:
            inserted = loader.load_fred_indicators(
                all_observations,
                source_file=f"fred_{start_date}_{end_date}"
            )
            total_inserted += inserted
            print(f"\n[SUCCESS] Loaded {inserted} FRED observations")
        else:
            print("\n[INFO] No FRED data fetched")

    # ========================================================================
    # 3. Load BLS Employment Data
    # ========================================================================
    if not args.skip_bls:
        print("\n" + "=" * 70)
        print("3. Loading BLS Employment Data")
        print("=" * 70)

        # Get years from date range
        start_year = datetime.strptime(start_date, "%Y-%m-%d").year
        end_year = datetime.strptime(end_date, "%Y-%m-%d").year

        print(f"\nFetching employment data for {start_year}-{end_year}...")

        # Fetch Austin MSA employment
        print("  - Austin MSA employment...")
        austin_employment = bls_client.fetch_austin_metro_employment(
            start_year=start_year,
            end_year=end_year
        )
        print(f"    Fetched {len(austin_employment)} observations")

        # Fetch county employment for target counties
        county_fips_list = [
            settings.COUNTY_FIPS_MAP.get(county)
            for county in settings.TARGET_COUNTIES
            if county in settings.COUNTY_FIPS_MAP
        ]

        all_employment = austin_employment.copy()

        # Fetch in batches to avoid hitting rate limits
        print(f"  - County employment ({len(county_fips_list)} counties)...")
        for fips in county_fips_list[:5]:  # Limit to first 5 to avoid rate limits
            try:
                county_employment = bls_client.fetch_county_employment(
                    county_fips=fips,
                    start_year=start_year,
                    end_year=end_year
                )
                all_employment.extend(county_employment)
                print(f"    {fips}: {len(county_employment)} observations")
            except Exception as e:
                print(f"    {fips}: Error - {e}")

        if all_employment:
            inserted = loader.load_bls_employment(
                all_employment,
                source_file=f"bls_{start_year}_{end_year}"
            )
            total_inserted += inserted
            print(f"\n[SUCCESS] Loaded {inserted} BLS employment records")
        else:
            print("\n[INFO] No BLS data fetched")

    # ========================================================================
    # 4. Calculate Commercial Lag Index
    # ========================================================================
    if not args.skip_calculation:
        print("\n" + "=" * 70)
        print("4. Calculating Commercial Lag Index")
        print("=" * 70)

        total_months_processed = 0

        # Get county FIPS codes
        county_fips_list = [
            settings.COUNTY_FIPS_MAP.get(county)
            for county in settings.TARGET_COUNTIES
            if county in settings.COUNTY_FIPS_MAP
        ]

        print(f"\nCalculating CLI for {len(county_fips_list)} counties...")

        for fips in county_fips_list:
            try:
                county_name = next(
                    (k for k, v in settings.COUNTY_FIPS_MAP.items() if v == fips),
                    fips
                )
                print(f"\n  - {county_name} County (FIPS: {fips})")

                months = calculator.calculate_market_indicators(
                    county_fips=fips,
                    start_month=start_date,
                    end_month=end_date
                )

                total_months_processed += months
                print(f"    Processed {months} months")

            except Exception as e:
                print(f"    Error: {e}")

        print(f"\n[SUCCESS] Calculated CLI for {total_months_processed} county-months")

        # ====================================================================
        # 5. Link Economic Signals to Leads
        # ====================================================================
        print("\n" + "=" * 70)
        print("5. Linking Economic Signals to Leads")
        print("=" * 70)

        try:
            enriched_count = calculator.link_economic_signals_to_leads(days_back=90)
            print(f"\n[SUCCESS] Enriched {enriched_count} leads with economic signals")
        except Exception as e:
            print(f"\n[ERROR] Failed to link economic signals: {e}")

        # ====================================================================
        # 6. Refresh Market Dashboard
        # ====================================================================
        print("\n" + "=" * 70)
        print("6. Refreshing Market Dashboard")
        print("=" * 70)

        try:
            calculator.refresh_market_dashboard()
            print("\n[SUCCESS] Market dashboard refreshed")
        except Exception as e:
            print(f"\n[ERROR] Failed to refresh dashboard: {e}")

    # ========================================================================
    # Summary
    # ========================================================================
    print("\n" + "=" * 70)
    print("Economic Data Loading - Complete")
    print("=" * 70)
    print(f"\nTotal records inserted: {total_inserted:,}")

    # Get data summary
    summary = loader.get_loaded_data_summary()
    print("\nData Summary:")
    for source, stats in summary.items():
        print(f"\n  {source}:")
        for key, value in stats.items():
            print(f"    {key}: {value}")

    print("\nNext steps:")
    print("  1. View market dashboard:")
    print("     SELECT * FROM app.market_dashboard ORDER BY cli_3month_avg DESC LIMIT 10;")
    print("\n  2. Check high-opportunity markets:")
    print("     SELECT * FROM app.market_dashboard WHERE high_opportunity_flag = true;")
    print("\n  3. View leads with economic context:")
    print("     SELECT * FROM core.economic_signals ORDER BY market_heat_score DESC LIMIT 20;")
    print()


if __name__ == "__main__":
    main()
