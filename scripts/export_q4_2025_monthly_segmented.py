"""
Export Q4 2025 business openings data segmented by month for Google Looker Studio.

Fetches sales tax permit data from Texas Open Data Portal for October-December 2025
and exports monthly segmented data for visualization.
"""

import csv
from datetime import datetime
from collections import defaultdict
from pathlib import Path

from data.texas_odp import TexasOpenDataClient
from config.texas_counties_complete import get_county_name


def fetch_monthly_data(year: int, month: int, month_name: str):
    """
    Fetch business openings for a specific month.

    Args:
        year: Year (e.g., 2025)
        month: Month number (1-12)
        month_name: Month name for display (e.g., "October")

    Returns:
        List of permits for the month
    """
    client = TexasOpenDataClient()

    # Calculate date range for the month
    if month == 12:
        start_date = f"{year}-{month:02d}-01"
        end_date = f"{year}-{month:02d}-31"
    elif month in [1, 3, 5, 7, 8, 10]:
        start_date = f"{year}-{month:02d}-01"
        end_date = f"{year}-{month:02d}-31"
    elif month in [4, 6, 9, 11]:
        start_date = f"{year}-{month:02d}-01"
        end_date = f"{year}-{month:02d}-30"
    else:  # February
        start_date = f"{year}-{month:02d}-01"
        end_date = f"{year}-{month:02d}-28"

    print(f"\n{'='*70}")
    print(f"Fetching {month_name} {year} Data")
    print(f"Date Range: {start_date} to {end_date}")
    print(f"{'='*70}")

    permits = client.fetch_sales_tax_permits_by_date_range(
        start_date=start_date,
        end_date=end_date,
        counties=None,  # All counties
        apply_naics_filter=False  # All business types
    )

    print(f"Total permits fetched: {len(permits):,}")
    return permits


def analyze_permits(permits, month_name):
    """
    Analyze permits and aggregate by zipcode and county.

    Args:
        permits: List of permit records
        month_name: Month name for labeling

    Returns:
        Tuple of (zipcode_stats, county_stats)
    """
    zipcode_stats = defaultdict(lambda: {
        'count': 0,
        'county': None,
        'city': None,
        'month': month_name,
        'sample_businesses': []
    })

    county_stats = defaultdict(int)

    for permit in permits:
        zipcode = permit.get('outlet_zip_code')
        county_code = permit.get('outlet_county_code')
        city = permit.get('outlet_city')
        business_name = permit.get('taxpayer_name')

        # Get county name from code
        county_name = get_county_name(county_code) if county_code else "UNKNOWN"

        # Aggregate by zipcode
        if zipcode:
            zipcode_stats[zipcode]['count'] += 1
            zipcode_stats[zipcode]['county'] = county_name
            zipcode_stats[zipcode]['city'] = city

            # Keep sample businesses (first 3)
            if len(zipcode_stats[zipcode]['sample_businesses']) < 3:
                zipcode_stats[zipcode]['sample_businesses'].append(business_name or 'Unknown')

        # Aggregate by county
        if county_name:
            county_stats[county_name] += 1

    return zipcode_stats, county_stats


def export_monthly_segmented_data(monthly_data, output_dir: str = "exports"):
    """
    Export monthly segmented data to CSV files.

    Args:
        monthly_data: Dict with keys 'October', 'November', 'December'
                     Each value is tuple of (permits, zipcode_stats, county_stats)
        output_dir: Directory to save CSV files
    """
    output_path = Path(output_dir)
    output_path.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Export 1: Combined county-level data with monthly breakdown
    county_file = output_path / f"q4_2025_by_county_monthly_{timestamp}.csv"
    print(f"\nExporting county-level monthly data to {county_file}")

    with open(county_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['county', 'month', 'business_count'])

        for month_name in ['October', 'November', 'December']:
            _, _, county_stats = monthly_data[month_name]
            sorted_counties = sorted(county_stats.items(), key=lambda x: x[1], reverse=True)
            for county, count in sorted_counties:
                writer.writerow([county, month_name, count])

    print(f"  -> County-level data exported")

    # Export 2: Combined zipcode-level data with monthly breakdown
    zipcode_file = output_path / f"q4_2025_by_zipcode_monthly_{timestamp}.csv"
    print(f"\nExporting zipcode-level monthly data to {zipcode_file}")

    with open(zipcode_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['zipcode', 'county', 'city', 'month', 'business_count', 'sample_businesses'])

        for month_name in ['October', 'November', 'December']:
            _, zipcode_stats, _ = monthly_data[month_name]
            sorted_zipcodes = sorted(zipcode_stats.items(), key=lambda x: x[1]['count'], reverse=True)
            for zipcode, stats in sorted_zipcodes:
                sample_names = '; '.join(stats['sample_businesses'][:3])
                writer.writerow([
                    zipcode,
                    stats['county'],
                    stats['city'],
                    month_name,
                    stats['count'],
                    sample_names
                ])

    print(f"  -> Zipcode-level data exported")

    # Export 3: Aggregated quarterly summary by county
    quarterly_county_file = output_path / f"q4_2025_by_county_total_{timestamp}.csv"
    print(f"\nExporting quarterly county summary to {quarterly_county_file}")

    # Aggregate across all months
    quarterly_county_totals = defaultdict(int)
    for month_name in ['October', 'November', 'December']:
        _, _, county_stats = monthly_data[month_name]
        for county, count in county_stats.items():
            quarterly_county_totals[county] += count

    with open(quarterly_county_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['county', 'q4_2025_total'])

        sorted_counties = sorted(quarterly_county_totals.items(), key=lambda x: x[1], reverse=True)
        for county, total in sorted_counties:
            writer.writerow([county, total])

    print(f"  -> Quarterly county summary exported")

    # Export 4: Aggregated quarterly summary by zipcode
    quarterly_zipcode_file = output_path / f"q4_2025_by_zipcode_total_{timestamp}.csv"
    print(f"\nExporting quarterly zipcode summary to {quarterly_zipcode_file}")

    # Aggregate across all months
    quarterly_zipcode_totals = defaultdict(lambda: {'count': 0, 'county': None, 'city': None})
    for month_name in ['October', 'November', 'December']:
        _, zipcode_stats, _ = monthly_data[month_name]
        for zipcode, stats in zipcode_stats.items():
            quarterly_zipcode_totals[zipcode]['count'] += stats['count']
            quarterly_zipcode_totals[zipcode]['county'] = stats['county']
            quarterly_zipcode_totals[zipcode]['city'] = stats['city']

    with open(quarterly_zipcode_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['zipcode', 'county', 'city', 'q4_2025_total'])

        sorted_zipcodes = sorted(
            quarterly_zipcode_totals.items(),
            key=lambda x: x[1]['count'],
            reverse=True
        )
        for zipcode, stats in sorted_zipcodes:
            writer.writerow([zipcode, stats['county'], stats['city'], stats['count']])

    print(f"  -> Quarterly zipcode summary exported")

    # Print summary statistics
    print(f"\n{'='*70}")
    print("Q4 2025 SUMMARY BY MONTH")
    print(f"{'='*70}")

    for month_name in ['October', 'November', 'December']:
        permits, _, _ = monthly_data[month_name]
        print(f"{month_name:12s}: {len(permits):6,} business openings")

    total_permits = sum(len(monthly_data[m][0]) for m in ['October', 'November', 'December'])
    print(f"{'Q4 2025 Total':12s}: {total_permits:6,} business openings")

    print(f"\n{'='*70}")
    print("TOP 10 COUNTIES - Q4 2025 TOTAL")
    print(f"{'='*70}")

    for i, (county, total) in enumerate(sorted_counties[:10], 1):
        print(f"{i:2d}. {county:20s} {total:6,} openings")

    print(f"\n{'='*70}")
    print("TOP 10 ZIPCODES - Q4 2025 TOTAL")
    print(f"{'='*70}")

    for i, (zipcode, stats) in enumerate(sorted_zipcodes[:10], 1):
        print(f"{i:2d}. {zipcode:10s} {stats['county']:15s} {stats['city']:20s} {stats['count']:6,} openings")

    return county_file, zipcode_file, quarterly_county_file, quarterly_zipcode_file


def main():
    """Main execution function."""
    print("""
======================================================================
  Q4 2025 Business Openings - Monthly Segmented Export
  Data Source: Texas Open Data Portal (Sales Tax Permits)
  Period: October 1, 2025 - December 31, 2025
======================================================================
    """)

    # Step 1: Fetch data for each month
    monthly_data = {}

    for month_num, month_name in [(10, 'October'), (11, 'November'), (12, 'December')]:
        permits = fetch_monthly_data(2025, month_num, month_name)
        zipcode_stats, county_stats = analyze_permits(permits, month_name)
        monthly_data[month_name] = (permits, zipcode_stats, county_stats)

    # Step 2: Export to CSV files
    county_file, zipcode_file, quarterly_county_file, quarterly_zipcode_file = \
        export_monthly_segmented_data(monthly_data)

    # Step 3: Provide Looker Studio instructions
    print(f"\n{'='*70}")
    print("NEXT STEPS: Import to Google Looker Studio")
    print(f"{'='*70}")
    print(f"""
1. Go to https://lookerstudio.google.com/

2. Click "Create" -> "Data Source"

3. Choose "File Upload" connector

4. Upload one of these CSV files:

   For Monthly Trend Analysis (County):
   -> {county_file.name}

   For Monthly Trend Analysis (Zipcode):
   -> {zipcode_file.name}

   For Q4 2025 Quarterly Summary (County):
   -> {quarterly_county_file.name}

   For Q4 2025 Quarterly Summary (Zipcode):
   -> {quarterly_zipcode_file.name}

5. Create visualizations:

   MONTHLY TREND DASHBOARD:
   - Line Chart: month (X-axis) + business_count (Y-axis) + county (dimension)
   - Stacked Bar Chart: month (X-axis) + business_count (Y-axis) + county breakdown
   - Table: county, October, November, December (pivot table)
   - Filter Controls: county, month

   QUARTERLY SUMMARY DASHBOARD:
   - Geo Chart: county/zipcode (location) + q4_2025_total (color intensity)
   - Table: county/zipcode, q4_2025_total (sorted descending)
   - Scorecard: SUM(q4_2025_total) for Q4 total

6. Share the dashboard:
   - Click "Share" button
   - Set permissions to "Anyone with link can view"
   - Copy and share the URL with your team

7. The dashboard will auto-refresh when you re-run this script and
   re-upload the CSV to the same data source in Looker Studio.
    """)

    print(f"\nExport complete! Files saved to: {Path('exports').absolute()}\n")


if __name__ == "__main__":
    main()
