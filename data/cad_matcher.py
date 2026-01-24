from fuzzywuzzy import fuzz

from config.database import db
from config.settings import settings


class CADMatcher:
    @staticmethod
    def normalize_name(name: str) -> str:
        """Normalize business/owner name for comparison"""
        normalized = name.lower()
        # Remove common business suffixes
        suffixes = [
            "llc", "inc", "corp", "corporation", "company", "co", "ltd",
            "trust", "holdings", "properties", "lp", "lllp"
        ]
        for suffix in suffixes:
            normalized = normalized.replace(f" {suffix}", "")
            normalized = normalized.replace(f" {suffix}.", "")
        # Remove punctuation
        normalized = ''.join(c for c in normalized if c.isalnum() or c.isspace())
        return normalized.strip()

    @staticmethod
    def calculate_similarity(name1: str, name2: str) -> float:
        """Calculate string similarity (0.0-1.0)"""
        norm1 = CADMatcher.normalize_name(name1)
        norm2 = CADMatcher.normalize_name(name2)
        # Use fuzzy matching
        ratio = fuzz.ratio(norm1, norm2) / 100.0
        return ratio

    def match_permits_to_cad(self, limit: int = 100) -> int:
        """
        Match sales tax permits to CAD records
        Args:
            limit: Number of permits to process per run (batch size)
        Returns:
            Number of permits matched
        """
        print(f"Matching permits to CAD records (batch of {limit})...")

        counties = settings.TARGET_COUNTIES
        county_list = "', '".join(counties) if counties else ""

        # Get permits without CAD data that have an address and are in target counties
        query = f"""
            SELECT id, taxpayer_name, outlet_address, outlet_county
            FROM sales_tax_permits
            WHERE cad_owner_name IS NULL
            AND outlet_address IS NOT NULL
            {"AND outlet_county IN ('" + county_list + "')" if county_list else ""}
            LIMIT %s
        """
        permits = db.execute_query(query, (limit,), fetch=True)

        if not permits:
            print("OK No permits to match")
            return 0

        match_count = 0
        for permit in permits:
            # Search CAD for matching address
            cad_query = """
                SELECT owner_name, property_type
                FROM cad_property_records
                WHERE property_address ILIKE %s
                AND cad_district ILIKE %s
                LIMIT 1
            """
            cad_results = db.execute_query(
                cad_query, (f"%{permit['outlet_address']}%", f"%{permit['outlet_county']}%"),
                fetch=True
            )

            if not cad_results:
                continue

            cad_record = cad_results[0]

            # Calculate similarity between taxpayer name and CAD owner name
            similarity = self.calculate_similarity(
                permit['taxpayer_name'], cad_record['owner_name']
            )

            # Determine tenant status: if similarity is low, it's likely a tenant
            is_tenant = similarity < 0.7

            # Update permit with CAD match data and potentially update status/score
            update_query = """
                UPDATE sales_tax_permits
                SET
                    cad_owner_name = %s,
                    is_tenant = %s,
                    occupancy_confidence = %s,
                    status = CASE
                        WHEN %s >= 0.7 THEN 'Owner-Occupied'
                        ELSE status
                    END,
                    lead_score = CASE
                        WHEN %s >= 0.7 THEN lead_score + 5
                        ELSE lead_score
                    END,
                    updated_at = NOW()
                WHERE id = %s
            """
            db.execute_query(update_query, (
                cad_record['owner_name'],
                is_tenant,
                similarity,
                similarity,
                similarity,
                permit['id']
            ))
            match_count += 1
        print(f"OK Matched {match_count} permits to CAD records")
        return match_count
