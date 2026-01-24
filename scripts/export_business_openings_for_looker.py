"""
Export business openings data by zipcode and county for Google Looker Studio visualization.

Fetches sales tax permit data from Texas Open Data Portal since January 1, 2024
and exports to CSV format for easy import into Looker Studio.
"""

import csv
from datetime import datetime
from collections import defaultdict
from pathlib import Path

from data.texas_odp import TexasOpenDataClient
from config.texas_counties_complete import get_county_name


def analyze_business_openings(start_date: str = "2024-01-01"):
    """
    Fetch and analyze business openings by zipcode and county.

    Args:
        start_date: Start date in YYYY-MM-DD format
    """
    client = TexasOpenDataClient()
    today = datetime.now().strftime("%Y-%m-%d")

    print(f"\n{'='*70}")
    print(f"Fetching Business Openings Data")
    print(f"Date Range: {start_date} to {today}")
    print(f"{'='*70}\n")

    # Fetch ALL permits from Texas (no county filter, no NAICS filter)
    # Note: This may return large datasets, so we use pagination
    print("Note: Fetching ALL Texas businesses (no filters). This may take several minutes...")
    permits = client.fetch_sales_tax_permits_by_date_range(
        start_date=start_date,
        end_date=today,
        counties=None,  # All counties
        apply_naics_filter=False  # All business types
    )

    print(f"\nTotal permits fetched: {len(permits):,}")

    # Aggregate by zipcode and county
    zipcode_stats = defaultdict(lambda: {
        'count': 0,
        'county': None,
        'city': None,
        'sample_businesses': []
    })

    county_stats = defaultdict(int)

    for permit in permits:
        # Extract fields
        zipcode = permit.get('outlet_zip_code')
        county_code = permit.get('outlet_county_code')
        city = permit.get('outlet_city')
        business_name = permit.get('taxpayer_name')
        issue_date = permit.get('outlet_permit_issue_date')
        naics = permit.get('outlet_naics_code')

        # Get county name from code using complete mapping
        county_name = get_county_name(county_code) if county_code else "UNKNOWN"

        # Aggregate by zipcode
        if zipcode:
            zipcode_stats[zipcode]['count'] += 1
            zipcode_stats[zipcode]['county'] = county_name
            zipcode_stats[zipcode]['city'] = city

            # Keep sample businesses (first 5)
            if len(zipcode_stats[zipcode]['sample_businesses']) < 5:
                zipcode_stats[zipcode]['sample_businesses'].append({
                    'name': business_name,
                    'issue_date': issue_date,
                    'naics': naics
                })

        # Aggregate by county
        if county_name:
            county_stats[county_name] += 1

    return permits, zipcode_stats, county_stats


def export_to_csv(permits, zipcode_stats, county_stats, output_dir: str = "exports"):
    """
    Export data to CSV files for Looker Studio import.

    Args:
        permits: Raw permit data
        zipcode_stats: Aggregated zipcode statistics
        county_stats: Aggregated county statistics
        output_dir: Directory to save CSV files
    """
    # Create output directory
    output_path = Path(output_dir)
    output_path.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Export 1: Detailed permits (all fields)
    detailed_file = output_path / f"business_openings_detailed_{timestamp}.csv"
    print(f"\nExporting detailed permits to {detailed_file}")

    with open(detailed_file, 'w', newline='', encoding='utf-8') as f:
        if permits:
            # Get all unique field names
            fieldnames = sorted(set().union(*(permit.keys() for permit in permits)))
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(permits)

    print(f"  -> {len(permits):,} records exported")

    # Export 2: Aggregated by zipcode
    zipcode_file = output_path / f"business_openings_by_zipcode_{timestamp}.csv"
    print(f"\nExporting zipcode aggregation to {zipcode_file}")

    with open(zipcode_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['zipcode', 'county', 'city', 'business_count', 'sample_businesses'])

        # Sort by count descending
        sorted_zipcodes = sorted(
            zipcode_stats.items(),
            key=lambda x: x[1]['count'],
            reverse=True
        )

        for zipcode, stats in sorted_zipcodes:
            sample_names = '; '.join([b['name'] or 'Unknown' for b in stats['sample_businesses'][:3]])
            writer.writerow([
                zipcode,
                stats['county'],
                stats['city'],
                stats['count'],
                sample_names
            ])

    print(f"  -> {len(zipcode_stats):,} zipcodes exported")

    # Export 3: Aggregated by county
    county_file = output_path / f"business_openings_by_county_{timestamp}.csv"
    print(f"\nExporting county aggregation to {county_file}")

    with open(county_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['county', 'business_count'])

        # Sort by count descending
        sorted_counties = sorted(county_stats.items(), key=lambda x: x[1], reverse=True)

        for county, count in sorted_counties:
            writer.writerow([county, count])

    print(f"  -> {len(county_stats):,} counties exported")

    # Print top 10 summary
    print(f"\n{'='*70}")
    print("TOP 10 COUNTIES BY BUSINESS OPENINGS")
    print(f"{'='*70}")
    for i, (county, count) in enumerate(sorted_counties[:10], 1):
        print(f"{i:2d}. {county:20s} {count:6,} openings")

    print(f"\n{'='*70}")
    print("TOP 10 ZIPCODES BY BUSINESS OPENINGS")
    print(f"{'='*70}")
    for i, (zipcode, stats) in enumerate(sorted_zipcodes[:10], 1):
        print(f"{i:2d}. {zipcode:10s} {stats['county']:15s} {stats['city']:20s} {stats['count']:6,} openings")

    return detailed_file, zipcode_file, county_file


def main():
    """Main execution function."""
    print("""
======================================================================
  Texas Business Openings Data Export for Google Looker Studio
  Data Source: Texas Open Data Portal (Sales Tax Permits)
======================================================================
    """)

    # Step 1: Fetch and analyze data
    permits, zipcode_stats, county_stats = analyze_business_openings(start_date="2024-01-01")

    # Step 2: Export to CSV
    detailed_file, zipcode_file, county_file = export_to_csv(permits, zipcode_stats, county_stats)

    # Step 3: Provide Looker Studio instructions
    print(f"\n{'='*70}")
    print("NEXT STEPS: Import to Google Looker Studio")
    print(f"{'='*70}")
    print("""
1. Go to https://lookerstudio.google.com/

2. Click "Create" -> "Data Source"

3. Choose "File Upload" connector

4. Upload one of these CSV files:

   For County-Level Dashboard:
   -> {county_file}

   For Zipcode-Level Dashboard:
   -> {zipcode_file}

   For Detailed Analysis:
   -> {detailed_file}

5. Create visualizations:

   COUNTY DASHBOARD:
   - Geo Chart: county (location) + business_count (color intensity)
   - Table: county, business_count (sorted descending)
   - Scorecard: SUM(business_count) for total openings

   ZIPCODE DASHBOARD:
   - Geo Chart: zipcode (location) + business_count (color intensity)
   - Table: zipcode, county, city, business_count
   - Bar Chart: Top 20 zipcodes by business_count

   DETAILED DASHBOARD:
   - Time Series: outlet_permit_issue_date (X-axis) + COUNT(records)
   - Table: taxpayer_name, outlet_city, outlet_county_code, naics_code
   - Filter Controls: outlet_county_code, outlet_city, naics_code

6. Share the dashboard:
   - Click "Share" button
   - Set permissions to "Anyone with link can view"
   - Copy and share the URL with your team

7. The dashboard will auto-refresh when you re-run this script and
   re-upload the CSV to the same data source in Looker Studio.
    """.format(
        county_file=county_file.name,
        zipcode_file=zipcode_file.name,
        detailed_file=detailed_file.name
    ))

    print(f"\nExport complete! Files saved to: {Path('exports').absolute()}\n")


if __name__ == "__main__":
    main()
