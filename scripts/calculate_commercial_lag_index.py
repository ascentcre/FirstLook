#!/usr/bin/env python3
"""
Calculate Commercial Lag Index for All Counties

Recalculates CLI and market indicators from existing raw data.
Useful for refreshing calculations after raw data loads or schema changes.

Usage:
    python scripts/calculate_commercial_lag_index.py --months-back 24
    python scripts/calculate_commercial_lag_index.py --start-date 2020-01-01 --end-date 2024-12-31
    python scripts/calculate_commercial_lag_index.py --county TRAVIS --months-back 12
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

from services.economic_calculator import EconomicCalculator
from config.settings import settings


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Commercial Lag Index from existing raw data"
    )
    parser.add_argument(
        "--months-back",
        type=int,
        help="Calculate CLI for the past N months (default: 24)"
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
        "--county",
        type=str,
        help="Calculate CLI for specific county only (e.g., TRAVIS)"
    )
    parser.add_argument(
        "--link-leads",
        action="store_true",
        help="Link economic signals to leads after calculation"
    )
    parser.add_argument(
        "--refresh-dashboard",
        action="store_true",
        help="Refresh market dashboard materialized view after calculation"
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
        # Default: last 24 months
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=730)).strftime("%Y-%m-%d")

    print("=" * 70)
    print("FirstLook: Commercial Lag Index Calculation")
    print("=" * 70)
    print(f"\nDate range: {start_date} to {end_date}")

    # Determine counties to process
    if args.county:
        if args.county.upper() not in settings.COUNTY_FIPS_MAP:
            print(f"\n[ERROR] County '{args.county}' not found in COUNTY_FIPS_MAP")
            print(f"Available counties: {', '.join(settings.COUNTY_FIPS_MAP.keys())}")
            sys.exit(1)
        counties = [args.county.upper()]
    else:
        counties = settings.TARGET_COUNTIES

    print(f"Target counties: {', '.join(counties)}")
    print()

    # Initialize calculator
    calculator = EconomicCalculator()

    # ========================================================================
    # Calculate CLI for Each County
    # ========================================================================
    total_months_processed = 0
    county_results = {}

    for county in counties:
        fips = settings.COUNTY_FIPS_MAP.get(county)
        if not fips:
            print(f"[WARNING] FIPS code not found for {county}, skipping...")
            continue

        print(f"\n{county} County (FIPS: {fips})")
        print("-" * 70)

        try:
            months = calculator.calculate_market_indicators(
                county_fips=fips,
                start_month=start_date,
                end_month=end_date
            )

            total_months_processed += months
            county_results[county] = {
                "months": months,
                "fips": fips,
                "status": "success"
            }

            print(f"  [SUCCESS] Calculated CLI for {months} months")

        except Exception as e:
            print(f"  [ERROR] {e}")
            county_results[county] = {
                "months": 0,
                "fips": fips,
                "status": "failed",
                "error": str(e)
            }

    # ========================================================================
    # Summary of CLI Calculations
    # ========================================================================
    print("\n" + "=" * 70)
    print("CLI Calculation Summary")
    print("=" * 70)

    print(f"\nTotal county-months processed: {total_months_processed}")
    print("\nBy County:")
    for county, result in county_results.items():
        status = result['status']
        months = result['months']
        if status == "success":
            print(f"  {county}: {months} months [SUCCESS]")
        else:
            print(f"  {county}: {status} - {result.get('error', 'Unknown error')}")

    # ========================================================================
    # Show High-Opportunity Markets
    # ========================================================================
    print("\n" + "=" * 70)
    print("High-Opportunity Markets (CLI >= 5.0)")
    print("=" * 70)

    try:
        high_opportunity = calculator.get_high_opportunity_markets(min_cli=5.0)

        if high_opportunity:
            print(f"\nFound {len(high_opportunity)} high-opportunity markets:")
            print("\n{:<15} {:<12} {:<10} {:<10} {:<10}".format(
                "County", "Latest Month", "CLI", "3mo Avg", "Trend"
            ))
            print("-" * 70)

            for market in high_opportunity:
                county_name = market.get("county_name") or market.get("county_fips", "Unknown")
                latest_month = market.get("latest_month", "N/A")[:10]
                cli = market.get("cli", 0)
                cli_avg = market.get("cli_3month_avg", 0)
                trend = market.get("trend", "N/A")

                print("{:<15} {:<12} {:<10.2f} {:<10.2f} {:<10}".format(
                    county_name, latest_month, cli or 0, cli_avg or 0, trend
                ))
        else:
            print("\nNo markets with CLI >= 5.0 found")

    except Exception as e:
        print(f"\n[ERROR] Failed to get high-opportunity markets: {e}")

    # ========================================================================
    # Link Economic Signals to Leads
    # ========================================================================
    if args.link_leads:
        print("\n" + "=" * 70)
        print("Linking Economic Signals to Leads")
        print("=" * 70)

        try:
            enriched_count = calculator.link_economic_signals_to_leads(days_back=90)
            print(f"\n[SUCCESS] Enriched {enriched_count} leads with economic signals")

            # Show sample of enriched leads
            print("\nSample of Enriched Leads:")
            print("(Run SQL query to see full details)")
            print("  SELECT * FROM core.economic_signals ORDER BY market_heat_score DESC LIMIT 10;")

        except Exception as e:
            print(f"\n[ERROR] Failed to link economic signals: {e}")

    # ========================================================================
    # Refresh Market Dashboard
    # ========================================================================
    if args.refresh_dashboard:
        print("\n" + "=" * 70)
        print("Refreshing Market Dashboard")
        print("=" * 70)

        try:
            calculator.refresh_market_dashboard()
            print("\n[SUCCESS] Market dashboard refreshed")

        except Exception as e:
            print(f"\n[ERROR] Failed to refresh dashboard: {e}")

    # ========================================================================
    # Next Steps
    # ========================================================================
    print("\n" + "=" * 70)
    print("Next Steps")
    print("=" * 70)

    print("\nQuery the results:")
    print("\n  1. View market indicators:")
    print("     SELECT * FROM core.market_indicators")
    print("     WHERE report_month >= CURRENT_DATE - INTERVAL '12 months'")
    print("     ORDER BY commercial_lag_index DESC;")

    print("\n  2. View market dashboard:")
    print("     SELECT * FROM app.market_dashboard")
    print("     WHERE high_opportunity_flag = true")
    print("     ORDER BY cli_3month_avg DESC;")

    print("\n  3. View economic signals linked to leads:")
    print("     SELECT")
    print("       es.taxpayer_number,")
    print("       es.commercial_lag_index,")
    print("       es.market_heat_score,")
    print("       stp.taxpayer_name")
    print("     FROM core.economic_signals es")
    print("     JOIN raw.sales_tax_permits stp")
    print("       ON es.taxpayer_number = stp.taxpayer_number")
    print("       AND es.outlet_number = stp.outlet_number")
    print("     ORDER BY es.market_heat_score DESC")
    print("     LIMIT 20;")

    if not args.link_leads:
        print("\n  4. Link economic signals to leads:")
        print("     python scripts/calculate_commercial_lag_index.py --link-leads")

    if not args.refresh_dashboard:
        print("\n  5. Refresh market dashboard:")
        print("     python scripts/calculate_commercial_lag_index.py --refresh-dashboard")

    print()


if __name__ == "__main__":
    main()
