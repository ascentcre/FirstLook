from typing import List, Dict
from datetime import datetime
import logging

from config.database import db
from config.naics_taxonomy import get_property_type
from services.lead_scorer import LeadScorer
from services.data_validator import DataValidator

logger = logging.getLogger(__name__)


class LeadDetector:
    def __init__(self):
        self.scorer = LeadScorer()

    def process_sales_tax_permits(self, permits: List[Dict]) -> int:
        """
        Process sales tax permits and insert into database
        Args:
            permits: List of permit dictionaries from Texas ODP
        Returns:
            Number of permits inserted/updated
        """
        if not permits:
            return 0
        print(f"Processing {len(permits)} permits...")

        # Validate permits before processing
        valid_permits, invalid_permits = DataValidator.validate_batch(
            permits,
            DataValidator.validate_sales_tax_permit
        )

        if invalid_permits:
            print(f"⚠ Skipped {len(invalid_permits)} invalid permits")
            logger.warning(f"Invalid permits: {len(invalid_permits)}")

        if not valid_permits:
            print("No valid permits to process")
            return 0

        # Pre-fetch economic signals for batch performance
        permit_keys = [
            (permit.get("taxpayer_number"), permit.get("outlet_number"))
            for permit in valid_permits
            if permit.get("taxpayer_number") and permit.get("outlet_number")
        ]

        economic_signals = {}
        if permit_keys:
            # Build query to fetch economic signals for all permits in batch
            placeholders = ", ".join([f"(%s, %s)"] * len(permit_keys))
            economic_query = f"""
            SELECT
                taxpayer_number,
                outlet_number,
                market_heat_score
            FROM core.economic_signals
            WHERE (taxpayer_number, outlet_number) IN ({placeholders})
            """
            # Flatten the list of tuples for query parameters
            params = [item for pair in permit_keys for item in pair]

            try:
                results = db.execute_query(economic_query, params, fetch=True)
                # Build lookup dictionary
                for row in results:
                    key = (row[0], row[1])  # (taxpayer_number, outlet_number)
                    economic_signals[key] = row[2]  # market_heat_score
                if economic_signals:
                    print(f"  Found economic signals for {len(economic_signals)} permits")
            except Exception as e:
                logger.warning(f"Error fetching economic signals: {e}")
                # Continue without economic signals if lookup fails

        insert_query = """
        INSERT INTO sales_tax_permits (
            taxpayer_number, outlet_number, taxpayer_name, outlet_address,
            outlet_city, outlet_zip, outlet_county, inside_city_limits,
            outlet_first_sales_date, permit_issue_date, naics_code,
            naics_description, taxpayer_mail_address, property_type,
            status, is_new_entrant, is_golden_window, lead_score, extracted_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (taxpayer_number, outlet_number) DO UPDATE SET
            outlet_address = EXCLUDED.outlet_address,
            outlet_first_sales_date = EXCLUDED.outlet_first_sales_date,
            status = EXCLUDED.status,
            lead_score = EXCLUDED.lead_score,
            updated_at = NOW()
        """

        params_list = []
        insert_count = 0
        for permit in valid_permits:
            property_type = get_property_type(permit.get("naics_code"))
            if not property_type:
                continue

            # Parse dates
            outlet_first_sales_date = None
            if permit.get("outlet_first_sales_date"):
                try:
                    outlet_first_sales_date = datetime.fromisoformat(
                        permit["outlet_first_sales_date"].replace("Z", "+00:00")
                    )
                except (ValueError, AttributeError) as e:
                    logger.warning(
                        f"Invalid outlet_first_sales_date for permit "
                        f"{permit.get('taxpayer_number')}: {e}"
                    )

            permit_issue_date = None
            if permit.get("permit_issue_date"):
                try:
                    permit_issue_date = datetime.fromisoformat(
                        permit["permit_issue_date"].replace("Z", "+00:00")
                    )
                except (ValueError, AttributeError) as e:
                    logger.warning(
                        f"Invalid permit_issue_date for permit "
                        f"{permit.get('taxpayer_number')}: {e}"
                    )

            # Prepare permit dict for scoring
            permit_data = {
                "outlet_first_sales_date": permit.get("outlet_first_sales_date"),
                "naics_code": permit.get("naics_code"),
                "property_type": property_type,
                "outlet_number": permit.get("outlet_number"),
                "outlet_address": permit.get("outlet_address"),
                "is_expansion": False,
                "is_tenant": None,
                "is_home_based": False,
            }

            # Look up economic signals for this permit
            permit_key = (permit.get("taxpayer_number"), permit.get("outlet_number"))
            market_heat = economic_signals.get(permit_key)

            lead_score = self.scorer.calculate_score(permit_data, market_heat=market_heat)
            status = self.scorer.determine_status(permit_data)
            is_golden_window = (status == "Golden Window")
            is_new_entrant = (permit.get("outlet_number") == "00001")

            params_list.append((
                permit.get("taxpayer_number"),
                permit.get("outlet_number"),
                permit.get("taxpayer_name"),
                permit.get("outlet_address"),
                permit.get("outlet_city"),
                permit.get("outlet_zip"),
                permit.get("outlet_county"),
                permit.get("inside_city_limits") == "Y",
                outlet_first_sales_date,
                permit_issue_date,
                permit.get("naics_code"),
                permit.get("naics_description"),
                permit.get("taxpayer_mailing_address"),
                property_type,
                status,
                is_new_entrant,
                is_golden_window,
                lead_score,
            ))
            insert_count += 1

        # Execute batch insert
        db.execute_many(insert_query, params_list)
        print(f"OK Processed {insert_count} CRE-relevant permits")
        return insert_count

    def detect_expansions(self) -> int:
        """
        Detect multi-unit operators (expansions)
        Returns:
            Number of expansions detected
        """
        print("Detecting expansions...")
        query = """
        WITH multi_unit_taxpayers AS (
            SELECT
                taxpayer_number,
                COUNT(DISTINCT outlet_number) AS distinct_outlet_count
            FROM sales_tax_permits
            WHERE permit_issue_date >= NOW() - INTERVAL '60 days'
            GROUP BY taxpayer_number
            HAVING COUNT(DISTINCT outlet_number) > 1
        ),
        latest_permits AS (
            SELECT
                id,
                taxpayer_number,
                ROW_NUMBER() OVER (PARTITION BY taxpayer_number ORDER BY permit_issue_date DESC) as rn
            FROM sales_tax_permits
            WHERE taxpayer_number IN (SELECT taxpayer_number FROM multi_unit_taxpayers)
            AND permit_issue_date >= NOW() - INTERVAL '60 days'
        )
        UPDATE sales_tax_permits stp
        SET
            is_expansion = TRUE,
            status = 'Expansion',
            lead_score = stp.lead_score + 30,
            updated_at = NOW()
        FROM latest_permits lp
        WHERE stp.id = lp.id
        AND lp.rn = 1
        AND NOT stp.is_expansion
        RETURNING stp.id;
        """
        results = db.execute_query(query, fetch=True)
        count = len(results) if results else 0
        print(f"OK Detected {count} expansion opportunities")
        return count

    def process_beverage_receipts(self, receipts: List[Dict]) -> int:
        """
        Process mixed beverage receipts
        Args:
            receipts: List of receipt dictionaries
        Returns:
            Number of receipts inserted
        """
        if not receipts:
            return 0
        print(f"Processing {len(receipts)} beverage receipts...")

        # Validate receipts before processing
        valid_receipts, invalid_receipts = DataValidator.validate_batch(
            receipts,
            DataValidator.validate_beverage_receipt
        )

        if invalid_receipts:
            print(f"⚠ Skipped {len(invalid_receipts)} invalid receipts")
            logger.warning(f"Invalid receipts: {len(invalid_receipts)}")

        if not valid_receipts:
            print("No valid receipts to process")
            return 0

        insert_query = """
        INSERT INTO mixed_beverage_receipts (
            taxpayer_number, location_name, location_address, location_city,
            location_zip, obligation_end_date, total_receipts, liquor_receipts,
            wine_receipts, beer_receipts, tabc_permit_number, concept_type, extracted_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (taxpayer_number, location_address, obligation_end_date) DO UPDATE SET
            total_receipts = EXCLUDED.total_receipts,
            liquor_receipts = EXCLUDED.liquor_receipts,
            wine_receipts = EXCLUDED.wine_receipts,
            beer_receipts = EXCLUDED.beer_receipts,
            concept_type = EXCLUDED.concept_type
        """

        params_list = []
        for receipt in valid_receipts:
            try:
                obligation_end_date = datetime.fromisoformat(
                    receipt["obligation_end_date"].replace("Z", "+00:00")
                ).date()
            except (ValueError, AttributeError, KeyError) as e:
                logger.warning(
                    f"Invalid obligation_end_date for receipt "
                    f"{receipt.get('taxpayer_number')}: {e}"
                )
                continue

            total_receipts = float(receipt.get("total_receipts", 0))
            liquor = float(receipt.get("liquor_receipts", 0))
            wine = float(receipt.get("wine_receipts", 0))
            beer = float(receipt.get("beer_receipts", 0))

            # Determine concept type
            concept_type = "Unknown"
            if total_receipts > 0:
                liquor_ratio = liquor / total_receipts
                if liquor_ratio > 0.6:
                    concept_type = "Bar/Nightclub"
                elif liquor_ratio < 0.2:
                    concept_type = "Casual Dining/Brewery"
                else:
                    concept_type = "Full-Service Restaurant"

            params_list.append((
                receipt.get("taxpayer_number"),
                receipt.get("location_name"),
                receipt.get("location_address"),
                receipt.get("location_city"),
                receipt.get("location_zip"),
                obligation_end_date,
                total_receipts,
                liquor,
                wine,
                beer,
                receipt.get("tabc_permit_number"),
                concept_type,
            ))
        db.execute_many(insert_query, params_list)
        print(f"OK Processed {len(params_list)} receipts")
        return len(params_list)

    def calculate_revenue_analytics(self, months_back: int = 18) -> Dict[str, int]:
        """
        Calculate revenue analytics (MoM growth, Rocket Ships, Distressed)

        Args:
            months_back: Number of months to analyze (default 18 for trend detection)

        Returns:
            Dict with counts of rocket_ships and distressed
        """
        print(f"Calculating revenue analytics for last {months_back} months...")

        # Calculate MoM growth rate (only for recent data)
        # This prevents full table scans on millions of historical records
        db.execute_query("""
            WITH monthly_data AS (
                SELECT
                    taxpayer_number,
                    location_address,
                    obligation_end_date,
                    total_receipts,
                    LAG(total_receipts) OVER (
                        PARTITION BY taxpayer_number, location_address
                        ORDER BY obligation_end_date
                    ) as prev_month_receipts
                FROM mixed_beverage_receipts
                WHERE obligation_end_date >= CURRENT_DATE - INTERVAL '%s months'
            )
            UPDATE mixed_beverage_receipts mbr
            SET mom_growth_rate = (
                CASE
                    WHEN md.prev_month_receipts IS NOT NULL AND md.prev_month_receipts > 0
                    THEN ((md.total_receipts - md.prev_month_receipts) / md.prev_month_receipts) * 100
                    ELSE NULL
                END
            )
            FROM monthly_data md
            WHERE mbr.taxpayer_number = md.taxpayer_number
            AND mbr.location_address = md.location_address
            AND mbr.obligation_end_date = md.obligation_end_date
            AND mbr.obligation_end_date >= CURRENT_DATE - INTERVAL '%s months';
        """ % (months_back, months_back))

        # Flag Rocket Ships (15%+ growth for 3 consecutive months)
        # Only analyze recent data to avoid full table scans
        rocket_query = """
            WITH ranked_receipts AS (
                SELECT
                    id,
                    taxpayer_number,
                    location_address,
                    obligation_end_date,
                    mom_growth_rate,
                    LAG(mom_growth_rate, 1) OVER (PARTITION BY taxpayer_number, location_address ORDER BY obligation_end_date) as prev_growth_1,
                    LAG(mom_growth_rate, 2) OVER (PARTITION BY taxpayer_number, location_address ORDER BY obligation_end_date) as prev_growth_2
                FROM mixed_beverage_receipts
                WHERE mom_growth_rate IS NOT NULL
                AND obligation_end_date >= CURRENT_DATE - INTERVAL '%s months'
            )
            UPDATE mixed_beverage_receipts mbr
            SET is_rocket_ship = TRUE
            FROM ranked_receipts rr
            WHERE mbr.id = rr.id
            AND rr.mom_growth_rate > 15
            AND rr.prev_growth_1 > 15
            AND rr.prev_growth_2 > 15
            AND NOT mbr.is_rocket_ship
            RETURNING mbr.id;
        """ % months_back
        rocket_results = db.execute_query(rocket_query, fetch=True)
        rocket_count = len(rocket_results) if rocket_results else 0

        # Flag Distressed using comprehensive criteria
        # Revenue Collapse: Month-over-month decline > 20% for 2+ consecutive months
        # OR 12-month revenue decline > 40%
        # OR Revenue dropping below median for concept/zip by > 30%
        # Only analyze recent data to optimize performance
        distressed_query = """
            WITH ranked_receipts AS (
                SELECT
                    id,
                    taxpayer_number,
                    location_address,
                    location_zip,
                    concept_type,
                    obligation_end_date,
                    total_receipts,
                    mom_growth_rate,
                    LAG(mom_growth_rate, 1) OVER (
                        PARTITION BY taxpayer_number, location_address
                        ORDER BY obligation_end_date
                    ) as prev_growth_1
                FROM mixed_beverage_receipts
                WHERE mom_growth_rate IS NOT NULL
                AND obligation_end_date >= CURRENT_DATE - INTERVAL '%s months'
            ),
            yearly_decline AS (
                SELECT
                    mbr.id,
                    mbr.taxpayer_number,
                    mbr.location_address,
                    mbr.obligation_end_date,
                    mbr.total_receipts,
                    LAG(mbr.total_receipts, 12) OVER (
                        PARTITION BY mbr.taxpayer_number, mbr.location_address
                        ORDER BY mbr.obligation_end_date
                    ) as receipts_12mo_ago
                FROM mixed_beverage_receipts mbr
                WHERE mbr.obligation_end_date >= CURRENT_DATE - INTERVAL '%s months'
            ),
            median_revenue AS (
                SELECT
                    concept_type,
                    location_zip,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY total_receipts) as median_receipts
                FROM mixed_beverage_receipts
                WHERE total_receipts > 0
                AND obligation_end_date >= CURRENT_DATE - INTERVAL '%s months'
                GROUP BY concept_type, location_zip
            )
            UPDATE mixed_beverage_receipts mbr
            SET is_distressed = TRUE
            FROM ranked_receipts rr
            LEFT JOIN yearly_decline yd ON mbr.id = yd.id
            LEFT JOIN median_revenue mr ON mbr.concept_type = mr.concept_type
                AND mbr.location_zip = mr.location_zip
            WHERE mbr.id = rr.id
            AND NOT mbr.is_distressed
            AND (
                -- Revenue Collapse: MoM decline > 20% for 2+ consecutive months
                (rr.mom_growth_rate < -20 AND rr.prev_growth_1 < -20)
                OR
                -- 12-month revenue decline > 40%
                (yd.receipts_12mo_ago IS NOT NULL AND yd.receipts_12mo_ago > 0
                 AND ((yd.total_receipts - yd.receipts_12mo_ago) / yd.receipts_12mo_ago) < -0.40)
                OR
                -- Revenue below median by > 30% (if median data available)
                (mr.median_receipts IS NOT NULL AND mr.median_receipts > 0
                 AND mbr.total_receipts < (mr.median_receipts * 0.7))
                OR
                -- Extended period with zero or near-zero receipts (operational pause)
                (mbr.total_receipts < 1000)
            )
            RETURNING mbr.id;
        """ % (months_back, months_back, months_back)
        distressed_results = db.execute_query(distressed_query, fetch=True)
        distressed_count = len(distressed_results) if distressed_results else 0

        # Update sales_tax_permits status for distressed businesses
        self._update_distressed_status()

        print(f"OK Identified {rocket_count} Rocket Ships, {distressed_count} Distressed")
        return {
            "rocket_ships": rocket_count,
            "distressed": distressed_count
        }

    def _update_distressed_status(self) -> int:
        """
        Update sales_tax_permits status to 'Distressed' for businesses with distressed beverage receipts.
        Links through taxpayer_number and recent distressed flags.
        Returns:
            Number of permits updated
        """
        update_query = """
            WITH distressed_locations AS (
                SELECT DISTINCT
                    taxpayer_number,
                    location_address,
                    location_zip
                FROM mixed_beverage_receipts
                WHERE is_distressed = TRUE
                AND obligation_end_date >= CURRENT_DATE - INTERVAL '90 days'
            ),
            matched_permits AS (
                SELECT DISTINCT stp.id
                FROM sales_tax_permits stp
                INNER JOIN distressed_locations dl 
                    ON stp.taxpayer_number = dl.taxpayer_number
                WHERE (
                    -- Match by address (fuzzy match for same zip)
                    (stp.outlet_zip = dl.location_zip 
                     AND (stp.outlet_address ILIKE '%' || SPLIT_PART(dl.location_address, ',', 1) || '%'
                          OR dl.location_address ILIKE '%' || SPLIT_PART(stp.outlet_address, ',', 1) || '%'))
                    OR
                    -- Match by taxpayer number alone if no good address match
                    (stp.outlet_address IS NULL OR stp.outlet_address = '' OR stp.outlet_address = 'TBD')
                )
                AND stp.status != 'Distressed'
            )
            UPDATE sales_tax_permits stp
            SET 
                status = 'Distressed',
                lead_score = GREATEST(0, lead_score - 10),
                updated_at = NOW()
            FROM matched_permits mp
            WHERE stp.id = mp.id
            RETURNING stp.id;
        """
        results = db.execute_query(update_query, fetch=True)
        return len(results) if results else 0

    def detect_rocket_ships(self) -> int:
        """
        Detect Rocket Ship businesses and update their status in sales_tax_permits.
        Returns:
            Number of permits updated
        """
        update_query = """
            WITH rocket_ship_locations AS (
                SELECT DISTINCT
                    taxpayer_number,
                    location_address,
                    location_zip
                FROM mixed_beverage_receipts
                WHERE is_rocket_ship = TRUE
                AND obligation_end_date >= CURRENT_DATE - INTERVAL '90 days'
            ),
            matched_permits AS (
                SELECT DISTINCT stp.id
                FROM sales_tax_permits stp
                INNER JOIN rocket_ship_locations rsl 
                    ON stp.taxpayer_number = rsl.taxpayer_number
                WHERE (
                    stp.outlet_zip = rsl.location_zip 
                    AND (stp.outlet_address ILIKE '%' || SPLIT_PART(rsl.location_address, ',', 1) || '%'
                         OR rsl.location_address ILIKE '%' || SPLIT_PART(stp.outlet_address, ',', 1) || '%')
                    OR
                    (stp.outlet_address IS NULL OR stp.outlet_address = '' OR stp.outlet_address = 'TBD')
                )
                AND stp.status != 'Rocket Ship'
            )
            UPDATE sales_tax_permits stp
            SET 
                status = 'Rocket Ship',
                lead_score = LEAST(100, lead_score + 20),
                updated_at = NOW()
            FROM matched_permits mp
            WHERE stp.id = mp.id
            RETURNING stp.id;
        """
        results = db.execute_query(update_query, fetch=True)
        count = len(results) if results else 0
        print(f"OK Updated {count} permits with Rocket Ship status")
        return count
