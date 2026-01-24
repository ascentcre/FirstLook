#!/usr/bin/env python3
"""
Seed NAICS taxonomy reference data
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db
from config.naics_taxonomy import NAICS_TAXONOMY


def seed_naics_taxonomy():
    """Insert NAICS taxonomy into database"""
    print("=" * 60)
    print("FirstLook: Seed NAICS Taxonomy")
    print("=" * 60)

    query = """
    INSERT INTO naics_taxonomy (
        naics_code, title, property_type, typical_sqft_min, typical_sqft_max,
        avg_sales_psf, avg_occupancy_cost_pct
    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (naics_code) DO UPDATE SET
        title = EXCLUDED.title,
        property_type = EXCLUDED.property_type,
        typical_sqft_min = EXCLUDED.typical_sqft_min,
        typical_sqft_max = EXCLUDED.typical_sqft_max,
        avg_sales_psf = EXCLUDED.avg_sales_psf,
        avg_occupancy_cost_pct = EXCLUDED.avg_occupancy_cost_pct
    """

    params_list = []
    for naics_code, data in NAICS_TAXONOMY.items():
        params_list.append(
            (
                naics_code,
                data["title"],
                data["property_type"],
                data.get("typical_sqft_min"),
                data.get("typical_sqft_max"),
                data.get("avg_sales_psf"),
                data.get("avg_occupancy_cost_pct"),
            )
        )

    db.execute_many(query, params_list)

    print(f"OK Seeded {len(params_list)} NAICS codes")
    print("=" * 60)


if __name__ == "__main__":
    seed_naics_taxonomy()
