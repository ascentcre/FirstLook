#!/usr/bin/env python3
"""
Economic Data Pipeline Validation Script

Tests the complete economic data pipeline end-to-end:
1. Verify raw data tables exist and contain data
2. Verify core tables (market_indicators, economic_signals) exist
3. Verify app views (market_dashboard) exist
4. Test CLI calculation
5. Test economic signals linking
6. Verify lead score integration
7. Test market dashboard queries

Usage:
    python scripts/validate_economic_pipeline.py
    python scripts/validate_economic_pipeline.py --verbose
"""

import sys
import io
from pathlib import Path
from datetime import datetime

# Windows console encoding fix
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db


def print_section(title):
    """Print formatted section header"""
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def check_table_exists(table_name: str) -> bool:
    """Check if a table or materialized view exists"""
    # Split schema and table name
    parts = table_name.split('.')
    if len(parts) != 2:
        return False

    schema, name = parts

    # Check regular tables and views
    query1 = """
        SELECT EXISTS (
            SELECT FROM information_schema.tables
            WHERE table_schema = %s AND table_name = %s
        )
    """

    # Check materialized views
    query2 = """
        SELECT EXISTS (
            SELECT FROM pg_matviews
            WHERE schemaname = %s AND matviewname = %s
        )
    """

    try:
        # Check regular tables first
        result = db.execute_query(query1, (schema, name), fetch=True)
        if result and len(result) > 0:
            row = result[0]
            exists = row[0] if isinstance(row, tuple) else row.get('exists', False)
            if exists:
                return True

        # Check materialized views
        result = db.execute_query(query2, (schema, name), fetch=True)
        if result and len(result) > 0:
            row = result[0]
            return row[0] if isinstance(row, tuple) else row.get('exists', False)

        return False
    except Exception as e:
        print(f"  [WARNING] Error checking table {table_name}: {e}")
        return False


def count_records(table_name: str) -> int:
    """Count records in a table"""
    try:
        query = f"SELECT COUNT(*) FROM {table_name}"
        result = db.execute_query(query, fetch=True)
        return result[0][0] if result else 0
    except Exception as e:
        print(f"  [WARNING] Error counting {table_name}: {e}")
        return 0


def validate_raw_tables():
    """Validate raw economic data tables"""
    print_section("1. Validating Raw Data Tables")

    tables = [
        "raw.census_building_permits",
        "raw.fred_economic_indicators",
        "raw.bls_employment_data"
    ]

    all_valid = True
    for table in tables:
        exists = check_table_exists(table)
        if exists:
            count = count_records(table)
            print(f"  [OK] {table}: {count:,} records")
            if count == 0:
                print(f"       [WARNING] Table exists but is empty")
        else:
            print(f"  [ERROR] {table}: Table does not exist")
            all_valid = False

    return all_valid


def validate_core_tables():
    """Validate core enrichment tables"""
    print_section("2. Validating Core Tables")

    tables = [
        "core.market_indicators",
        "core.economic_signals"
    ]

    all_valid = True
    for table in tables:
        exists = check_table_exists(table)
        if exists:
            count = count_records(table)
            print(f"  [OK] {table}: {count:,} records")
            if count == 0:
                print(f"       [INFO] Table exists but is empty (run CLI calculation)")
        else:
            print(f"  [ERROR] {table}: Table does not exist")
            all_valid = False

    return all_valid


def validate_app_views():
    """Validate app layer views"""
    print_section("3. Validating App Views")

    views = [
        "app.market_dashboard"
    ]

    all_valid = True
    for view in views:
        exists = check_table_exists(view)
        if exists:
            count = count_records(view)
            print(f"  [OK] {view}: {count:,} records")
            if count == 0:
                print(f"       [INFO] View exists but is empty (refresh materialized view)")
        else:
            print(f"  [ERROR] {view}: View does not exist")
            all_valid = False

    return all_valid


def validate_cli_calculation():
    """Validate CLI calculation logic"""
    print_section("4. Validating CLI Calculation")

    # Check if market_indicators has CLI values
    query = """
        SELECT
            COUNT(*) as total_months,
            COUNT(commercial_lag_index) as months_with_cli,
            AVG(commercial_lag_index) as avg_cli,
            MIN(commercial_lag_index) as min_cli,
            MAX(commercial_lag_index) as max_cli
        FROM core.market_indicators
    """

    try:
        result = db.execute_query(query, fetch=True)
        if result:
            row = result[0]
            total = row[0]
            with_cli = row[1]
            avg_cli = row[2]
            min_cli = row[3]
            max_cli = row[4]

            if total == 0:
                print("  [INFO] No market indicators found")
                print("         Run: python scripts/calculate_commercial_lag_index.py")
                return False

            print(f"  Total county-months: {total:,}")
            print(f"  Months with CLI: {with_cli:,} ({with_cli/total*100:.1f}%)")

            if with_cli > 0:
                print(f"  Average CLI: {avg_cli:.2f}")
                print(f"  CLI range: {min_cli:.2f} - {max_cli:.2f}")

                # Validate CLI is reasonable
                if max_cli > 50:
                    print(f"  [WARNING] Extremely high CLI ({max_cli:.2f}) - verify data quality")

                if avg_cli < 1.0:
                    print(f"  [WARNING] Very low average CLI ({avg_cli:.2f}) - check permit data")

                print("  [OK] CLI calculation appears valid")
                return True
            else:
                print("  [INFO] No CLI values calculated")
                return False

    except Exception as e:
        print(f"  [ERROR] Failed to validate CLI: {e}")
        return False


def validate_economic_signals():
    """Validate economic signals linking"""
    print_section("5. Validating Economic Signals Linking")

    # Check if economic_signals are linked to permits
    query = """
        SELECT
            COUNT(*) as total_signals,
            COUNT(market_heat_score) as signals_with_score,
            AVG(market_heat_score) as avg_heat_score,
            MIN(market_heat_score) as min_heat,
            MAX(market_heat_score) as max_heat
        FROM core.economic_signals
    """

    try:
        result = db.execute_query(query, fetch=True)
        if result:
            row = result[0]
            total = row[0]
            with_score = row[1]
            avg_score = row[2]
            min_score = row[3]
            max_score = row[4]

            if total == 0:
                print("  [INFO] No economic signals found")
                print("         Run: python scripts/calculate_commercial_lag_index.py --link-leads")
                return False

            print(f"  Total signals: {total:,}")
            print(f"  Signals with market heat score: {with_score:,} ({with_score/total*100:.1f}%)")

            if with_score > 0:
                print(f"  Average market heat score: {avg_score:.1f}")
                print(f"  Market heat range: {min_score} - {max_score}")

                # Validate scores are in valid range
                if min_score < 0 or max_score > 100:
                    print(f"  [ERROR] Market heat scores out of range (0-100)")
                    return False

                print("  [OK] Economic signals linking appears valid")
                return True
            else:
                print("  [INFO] No market heat scores calculated")
                return False

    except Exception as e:
        print(f"  [ERROR] Failed to validate economic signals: {e}")
        return False


def validate_lead_scoring_integration():
    """Validate that lead scoring integrates economic signals"""
    print_section("6. Validating Lead Score Integration")

    # Check if leads have been processed with economic signals
    query = """
        SELECT
            COUNT(DISTINCT stp.taxpayer_number) as total_leads,
            COUNT(DISTINCT es.taxpayer_number) as leads_with_signals,
            AVG(stp.lead_score) as avg_lead_score
        FROM sales_tax_permits stp
        LEFT JOIN core.economic_signals es
            ON stp.taxpayer_number = es.taxpayer_number
            AND stp.outlet_number = es.outlet_number
        WHERE stp.extracted_at >= CURRENT_DATE - INTERVAL '90 days'
    """

    try:
        result = db.execute_query(query, fetch=True)
        if result:
            row = result[0]
            total_leads = row[0]
            leads_with_signals = row[1]
            avg_score = row[2]

            if total_leads == 0:
                print("  [INFO] No recent leads found (last 90 days)")
                return True  # Not an error, just no recent data

            print(f"  Total leads (last 90 days): {total_leads:,}")
            print(f"  Leads with economic signals: {leads_with_signals:,} ({leads_with_signals/total_leads*100:.1f}%)")
            print(f"  Average lead score: {avg_score:.1f}")

            if leads_with_signals == 0:
                print("  [WARNING] No leads linked to economic signals")
                print("            Run: python scripts/calculate_commercial_lag_index.py --link-leads")
                return False

            print("  [OK] Lead scoring integration appears valid")
            return True

    except Exception as e:
        print(f"  [ERROR] Failed to validate lead scoring: {e}")
        return False


def validate_market_dashboard():
    """Validate market dashboard queries"""
    print_section("7. Validating Market Dashboard")

    # Query high-opportunity markets
    query = """
        SELECT
            county_name,
            report_month,
            commercial_lag_index,
            cli_3month_avg,
            cli_trend,
            high_opportunity_flag
        FROM app.market_dashboard
        WHERE high_opportunity_flag = true
        ORDER BY cli_3month_avg DESC
        LIMIT 5
    """

    try:
        results = db.execute_query(query, fetch=True)

        if not results:
            print("  [INFO] No high-opportunity markets found (CLI >= 5.0)")
            print("         This may be normal if all markets have low CLI")
            return True  # Not an error

        print(f"  Found {len(results)} high-opportunity markets:")
        print("\n  {:<15} {:<12} {:<10} {:<10} {:<10}".format(
            "County", "Month", "CLI", "3mo Avg", "Trend"
        ))
        print("  " + "-" * 60)

        for row in results:
            county = row[0] or "Unknown"
            month = str(row[1])[:10] if row[1] else "N/A"
            cli = row[2] or 0
            cli_avg = row[3] or 0
            trend = row[4] or "N/A"

            print("  {:<15} {:<12} {:<10.2f} {:<10.2f} {:<10}".format(
                county, month, cli, cli_avg, trend
            ))

        print("\n  [OK] Market dashboard is functional")
        return True

    except Exception as e:
        print(f"  [ERROR] Failed to query market dashboard: {e}")
        return False


def print_summary(results: dict):
    """Print validation summary"""
    print_section("Validation Summary")

    total_checks = len(results)
    passed_checks = sum(1 for v in results.values() if v)

    for check, passed in results.items():
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {check}")

    print(f"\n  Total: {passed_checks}/{total_checks} checks passed")

    if passed_checks == total_checks:
        print("\n  [SUCCESS] All validation checks passed!")
        print("  Economic data pipeline is fully operational.")
    else:
        print(f"\n  [WARNING] {total_checks - passed_checks} checks failed")
        print("  Review errors above and run recommended commands.")


def print_next_steps():
    """Print recommended next steps"""
    print_section("Next Steps")

    print("\nTo populate economic data:")
    print("  1. Load economic data:")
    print("     python scripts/load_economic_data.py --months-back 12")
    print("\n  2. Calculate CLI:")
    print("     python scripts/calculate_commercial_lag_index.py --months-back 12")
    print("\n  3. Link to leads:")
    print("     python scripts/calculate_commercial_lag_index.py --link-leads --refresh-dashboard")

    print("\nTo query results:")
    print("  - View market dashboard:")
    print("    SELECT * FROM app.market_dashboard WHERE high_opportunity_flag = true;")
    print("\n  - View leads with economic context:")
    print("    SELECT * FROM core.economic_signals ORDER BY market_heat_score DESC LIMIT 20;")


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Validate economic data pipeline end-to-end"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose output"
    )

    args = parser.parse_args()

    print("=" * 70)
    print("FirstLook: Economic Data Pipeline Validation")
    print("=" * 70)
    print(f"\nStarted: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    results = {}

    # Run validation checks
    results["Raw Tables"] = validate_raw_tables()
    results["Core Tables"] = validate_core_tables()
    results["App Views"] = validate_app_views()
    results["CLI Calculation"] = validate_cli_calculation()
    results["Economic Signals"] = validate_economic_signals()
    results["Lead Scoring"] = validate_lead_scoring_integration()
    results["Market Dashboard"] = validate_market_dashboard()

    # Print summary
    print_summary(results)

    # Print next steps if any checks failed
    if not all(results.values()):
        print_next_steps()

    print(f"\nCompleted: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    # Exit with error code if any checks failed
    sys.exit(0 if all(results.values()) else 1)


if __name__ == "__main__":
    main()
