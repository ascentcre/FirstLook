"""
Raw Data Loader Service

Loads raw data from Texas ODP into raw.* tables in Supabase.
Uses ON CONFLICT DO NOTHING to handle duplicates (idempotent loading).
"""
from datetime import datetime
from typing import List, Dict, Optional

from config.database import db


class RawDataLoader:
    """Service for loading raw Texas ODP data into raw.* tables"""
    
    def _has_socrata_id_pk(self) -> bool:
        """Check if socrata_id is the primary key on raw.sales_tax_permits"""
        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute("""
                        SELECT a.attname
                        FROM pg_index i
                        JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
                        WHERE i.indrelid = 'raw.sales_tax_permits'::regclass
                        AND i.indisprimary
                    """, prepare=False)
                    pk_cols = cursor.fetchall()
                    if pk_cols:
                        # Extract column names from results
                        col_names = [row[0] if hasattr(row, '__getitem__') else getattr(row, 'attname', str(row)) for row in pk_cols]
                        return 'socrata_id' in col_names
                    return False
                finally:
                    cursor.close()
        except Exception:
            # If check fails, assume PK doesn't exist
            return False
    
    def load_sales_tax_permits(
        self,
        permits: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load raw sales tax permits into raw.sales_tax_permits.
        
        Args:
            permits: List of raw permit dictionaries from Texas ODP
            source_file: Optional source file identifier for tracking
            
        Returns:
            Number of records inserted (excluding duplicates)
        """
        if not permits:
            return 0
        
        inserted_count = 0
        batch_size = 50  # Smaller batches - each batch gets its own connection
        
        # Convert date strings to DATE format (handle various formats)
        def parse_date(date_str):
            if not date_str:
                return None
            if isinstance(date_str, datetime):
                return date_str.date()
            # Try parsing YYYY-MM-DD format
            try:
                return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                return None
        
        # Check if socrata_id is the primary key - use ON CONFLICT only if PK exists
        has_pk = self._has_socrata_id_pk()
        
        # Build INSERT query - conditionally include ON CONFLICT
        if has_pk:
            insert_query = """
                INSERT INTO raw.sales_tax_permits (
                    socrata_id, taxpayer_number, outlet_number, responsibility_begin_date,
                    responsibility_end_date, outlet_permit_issue_date,
                    outlet_first_sales_date, outlet_inside_outside_city_limits_indicator,
                    taxpayer_name, taxpayer_address, taxpayer_city, taxpayer_state,
                    taxpayer_zip_code, taxpayer_zip,
                    outlet_address, outlet_city, outlet_zip_code, outlet_county_code,
                    outlet_state, outlet_naics_code,
                    loaded_at, source_file
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (socrata_id)
                DO NOTHING
            """
        else:
            # No PK yet - use simple INSERT (duplicates will cause errors, but that's OK for initial load)
            insert_query = """
                INSERT INTO raw.sales_tax_permits (
                    socrata_id, taxpayer_number, outlet_number, responsibility_begin_date,
                    responsibility_end_date, outlet_permit_issue_date,
                    outlet_first_sales_date, outlet_inside_outside_city_limits_indicator,
                    taxpayer_name, taxpayer_address, taxpayer_city, taxpayer_state,
                    taxpayer_zip_code, taxpayer_zip,
                    outlet_address, outlet_city, outlet_zip_code, outlet_county_code,
                    outlet_state, outlet_naics_code,
                    loaded_at, source_file
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
            """
            if not hasattr(self, '_warned_no_pk'):
                print("  ⚠ Note: socrata_id is not yet a primary key - duplicates may occur")
                print("  Run 'python scripts/migrate_add_socrata_id.py' after loading data")
                self._warned_no_pk = True
        
        # Process in batches to avoid connection timeouts
        total_batches = (len(permits) + batch_size - 1) // batch_size
        for batch_num, batch_start in enumerate(range(0, len(permits), batch_size), 1):
            batch_end = min(batch_start + batch_size, len(permits))
            batch = permits[batch_start:batch_end]
            
            # Prepare batch parameters
            batch_params = []
            for permit in batch:
                # Extract socrata_id from permit dict (may be keyed as socrata_id, :id, or id)
                socrata_id = permit.get("socrata_id") or permit.get(":id") or permit.get("id")
                taxpayer_number = permit.get("taxpayer_number")
                outlet_number = permit.get("outlet_number")
                responsibility_begin_date = permit.get("responsibility_begin_date")
                permit_issue_date = permit.get("outlet_permit_issue_date") or permit.get("permit_issue_date")
                
                batch_params.append((
                    socrata_id,  # Socrata's unique identifier
                    taxpayer_number,
                    outlet_number,
                    parse_date(responsibility_begin_date),
                    parse_date(permit.get("responsibility_end_date")),
                    parse_date(permit_issue_date),
                    parse_date(permit.get("outlet_first_sales_date")),
                    permit.get("outlet_inside_outside_city_limits_indicator"),
                    permit.get("taxpayer_name"),
                    permit.get("taxpayer_address"),
                    permit.get("taxpayer_city"),
                    permit.get("taxpayer_state"),
                    permit.get("taxpayer_zip_code"),
                    permit.get("taxpayer_zip"),
                    permit.get("outlet_address"),
                    permit.get("outlet_city"),
                    permit.get("outlet_zip_code"),
                    permit.get("outlet_county_code"),
                    permit.get("outlet_state"),
                    permit.get("outlet_naics_code"),
                    datetime.now(),
                    source_file,
                ))
            
            # Insert batch - each batch gets its own connection to avoid timeouts
            batch_inserted = 0
            max_retries = 3
            
            for attempt in range(max_retries):
                try:
                    with db.get_connection() as conn:
                        cursor = conn.cursor()
                        try:
                            for params in batch_params:
                                cursor.execute(insert_query, params, prepare=False)
                                if cursor.rowcount > 0:
                                    batch_inserted += 1
                            # Context manager commits automatically
                            inserted_count += batch_inserted
                            break  # Success - exit retry loop
                        finally:
                            cursor.close()
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"    Warning: Batch {batch_num} failed (attempt {attempt + 1}/{max_retries}), retrying...")
                        continue  # Retry with fresh connection
                    else:
                        # Last attempt failed - log and continue to next batch
                        print(f"    Error: Batch {batch_num} failed after {max_retries} attempts: {e}")
                        break  # Move to next batch
            
            # Progress logging for large datasets
            if total_batches > 1 and batch_num % 10 == 0:
                print(f"    Progress: {batch_end}/{len(permits)} records processed ({batch_num}/{total_batches} batches)")
        
        return inserted_count
    
    def load_beverage_receipts(
        self,
        receipts: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load raw beverage receipts into raw.beverage_receipts.
        
        Args:
            receipts: List of raw receipt dictionaries from Texas ODP
            source_file: Optional source file identifier for tracking
            
        Returns:
            Number of records inserted (excluding duplicates)
        """
        if not receipts:
            return 0
        
        inserted_count = 0
        batch_size = 50  # Smaller batches - each batch gets its own connection
        
        insert_query = """
            INSERT INTO raw.beverage_receipts (
                taxpayer_number, obligation_end_date_yyyymmdd, report_month,
                location_name, location_address, location_city, location_zip,
                location_county, location_state,
                total_receipts, liquor_receipts, wine_receipts, beer_receipts,
                tabc_permit_number,
                loaded_at, source_file
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (taxpayer_number, report_month)
            DO NOTHING
        """
        
        # Process in batches to avoid connection timeouts
        total_batches = (len(receipts) + batch_size - 1) // batch_size
        for batch_num, batch_start in enumerate(range(0, len(receipts), batch_size), 1):
            batch_end = min(batch_start + batch_size, len(receipts))
            batch = receipts[batch_start:batch_end]
            
            # Prepare batch parameters
            batch_params = []
            for receipt in batch:
                taxpayer_number = receipt.get("taxpayer_number")
                obligation_yyyymmdd = receipt.get("obligation_end_date_yyyymmdd")
                
                # Truncate to 8 characters for VARCHAR(8) constraint
                if obligation_yyyymmdd:
                    obligation_yyyymmdd_str = str(obligation_yyyymmdd)[:8]
                else:
                    obligation_yyyymmdd_str = None
                
                # Convert YYYYMMDD to DATE for report_month
                report_month = None
                if obligation_yyyymmdd_str and len(obligation_yyyymmdd_str) == 8:
                    try:
                        report_month = datetime.strptime(obligation_yyyymmdd_str, "%Y%m%d").date()
                    except (ValueError, TypeError):
                        pass
                
                batch_params.append((
                    taxpayer_number,
                    obligation_yyyymmdd_str,  # Use truncated value
                    report_month,
                    receipt.get("location_name"),
                    receipt.get("location_address"),
                    receipt.get("location_city"),
                    receipt.get("location_zip"),
                    receipt.get("location_county"),
                    receipt.get("location_state"),
                    receipt.get("total_receipts"),
                    receipt.get("liquor_receipts"),
                    receipt.get("wine_receipts"),
                    receipt.get("beer_receipts"),
                    receipt.get("tabc_permit_number"),
                    datetime.now(),
                    source_file,
                ))
            
            # Insert batch - each batch gets its own connection to avoid timeouts
            batch_inserted = 0
            max_retries = 3
            
            for attempt in range(max_retries):
                try:
                    with db.get_connection() as conn:
                        cursor = conn.cursor()
                        try:
                            for params in batch_params:
                                cursor.execute(insert_query, params, prepare=False)
                                if cursor.rowcount > 0:
                                    batch_inserted += 1
                            # Context manager commits automatically
                            inserted_count += batch_inserted
                            break  # Success - exit retry loop
                        finally:
                            cursor.close()
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"    Warning: Batch {batch_num}/{total_batches} failed (attempt {attempt + 1}/{max_retries}), retrying...")
                        continue  # Retry with fresh connection
                    else:
                        # Last attempt failed - log and continue to next batch
                        print(f"    Error: Batch {batch_num}/{total_batches} failed after {max_retries} attempts: {e}")
                        break  # Move to next batch
            
            # Progress logging for large datasets
            if total_batches > 1 and batch_num % 10 == 0:
                print(f"    Progress: {batch_end}/{len(receipts)} records processed ({batch_num}/{total_batches} batches)")
        
        return inserted_count
    
    def load_franchise_tax_status(
        self,
        status_records: List[Dict],
        source_file: Optional[str] = None,
        snapshot_date: Optional[str] = None
    ) -> int:
        """
        Load raw franchise tax status records into raw.franchise_tax_status.
        
        Args:
            status_records: List of raw franchise tax dictionaries from Texas ODP
            source_file: Optional source file identifier for tracking
            snapshot_date: Date for snapshot (defaults to today if not provided)
            
        Returns:
            Number of records inserted (excluding duplicates)
        """
        if not status_records:
            return 0
        
        if snapshot_date:
            snapshot = datetime.strptime(snapshot_date, "%Y-%m-%d").date()
        else:
            snapshot = datetime.now().date()
        
        inserted_count = 0
        batch_size = 50  # Smaller batches - each batch gets its own connection
        
        def parse_date(date_str):
            if not date_str:
                return None
            if isinstance(date_str, datetime):
                return date_str.date()
            try:
                return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                return None
        
        insert_query = """
            INSERT INTO raw.franchise_tax_status (
                taxpayer_number, snapshot_date, responsibility_beginning_date,
                taxpayer_name, taxpayer_address, taxpayer_city, taxpayer_state,
                taxpayer_zip, taxpayer_zip_code, taxpayer_county_code,
                taxpayer_organizational_type,
                right_to_transact_business_code, right_to_transact_status,
                loaded_at, source_file
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (taxpayer_number, snapshot_date)
            DO NOTHING
        """
        
        # Process in batches to avoid connection timeouts
        total_batches = (len(status_records) + batch_size - 1) // batch_size
        for batch_num, batch_start in enumerate(range(0, len(status_records), batch_size), 1):
            batch_end = min(batch_start + batch_size, len(status_records))
            batch = status_records[batch_start:batch_end]
            
            # Prepare batch parameters
            batch_params = []
            for record in batch:
                taxpayer_number = record.get("taxpayer_number")
                right_to_transact_code = record.get("right_to_transact_business_code")
                right_to_transact_status = record.get("right_to_transact_status") or right_to_transact_code
                
                batch_params.append((
                    taxpayer_number,
                    snapshot,
                    parse_date(record.get("responsibility_beginning_date")),
                    record.get("taxpayer_name"),
                    record.get("taxpayer_address"),
                    record.get("taxpayer_city"),
                    record.get("taxpayer_state"),
                    record.get("taxpayer_zip"),
                    record.get("taxpayer_zip_code"),
                    record.get("taxpayer_county_code"),
                    record.get("taxpayer_organizational_type"),
                    right_to_transact_code,
                    right_to_transact_status,
                    datetime.now(),
                    source_file,
                ))
            
            # Insert batch - each batch gets its own connection to avoid timeouts
            batch_inserted = 0
            max_retries = 3
            
            for attempt in range(max_retries):
                try:
                    with db.get_connection() as conn:
                        cursor = conn.cursor()
                        try:
                            for params in batch_params:
                                cursor.execute(insert_query, params, prepare=False)
                                if cursor.rowcount > 0:
                                    batch_inserted += 1
                            # Context manager commits automatically
                            inserted_count += batch_inserted
                            break  # Success - exit retry loop
                        finally:
                            cursor.close()
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"    Warning: Batch {batch_num}/{total_batches} failed (attempt {attempt + 1}/{max_retries}), retrying...")
                        continue  # Retry with fresh connection
                    else:
                        # Last attempt failed - log and continue to next batch
                        print(f"    Error: Batch {batch_num}/{total_batches} failed after {max_retries} attempts: {e}")
                        break  # Move to next batch
            
            # Progress logging for large datasets
            if total_batches > 1 and batch_num % 10 == 0:
                print(f"    Progress: {batch_end}/{len(status_records)} records processed ({batch_num}/{total_batches} batches)")

        return inserted_count

    def load_veteran_businesses(
        self,
        records: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load veteran business records into raw.veteran_businesses.

        Args:
            records: List of veteran business dicts from Texas ODP
            source_file: Optional source file identifier

        Returns:
            Number of records inserted (excluding duplicates)
        """
        if not records:
            return 0

        inserted_count = 0
        batch_size = 50  # Smaller batches - each batch gets its own connection

        # Date parsing helper
        def parse_date(date_str):
            if not date_str:
                return None
            if isinstance(date_str, datetime):
                return date_str.date()
            # Try parsing YYYY-MM-DD format
            try:
                return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                return None

        # Build INSERT query with ON CONFLICT for idempotent loading
        insert_query = """
            INSERT INTO raw.veteran_businesses (
                socrata_id, filing_number, taxid, name,
                status_description, corp_type, creation_date, inactive_date,
                entity_address1, entity_address2, entity_city, entity_state,
                entity_zip_code, entity_zip_extension, entity_country,
                agent_business_name, agent_first_name, agent_middle_name,
                agent_last_name, agent_suffix, agent_address1, agent_address2,
                agent_city, agent_state, agent_zip_code, agent_zip_extension,
                agent_country, loaded_at, source_file
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (filing_number)
            DO NOTHING
        """

        # Process in batches
        total_batches = (len(records) + batch_size - 1) // batch_size
        print(f"  Processing {len(records)} records in {total_batches} batches of {batch_size}...")

        for batch_num, batch_start in enumerate(range(0, len(records), batch_size), 1):
            batch_end = min(batch_start + batch_size, len(records))
            batch = records[batch_start:batch_end]

            # Prepare batch parameters
            batch_params = []
            for record in batch:
                batch_params.append((
                    record.get("socrata_id"),
                    record.get("filing_number"),
                    record.get("taxid"),
                    record.get("name"),
                    record.get("status_description"),
                    record.get("corp_type"),
                    parse_date(record.get("creation_date")),
                    parse_date(record.get("inactive_date")),
                    record.get("entity_address1"),
                    record.get("entity_address2"),
                    record.get("entity_city"),
                    record.get("entity_state"),
                    record.get("entity_zip_code"),
                    record.get("entity_zip_extension"),
                    record.get("entity_country"),
                    record.get("agent_business_name"),
                    record.get("agent_first_name"),
                    record.get("agent_middle_name"),
                    record.get("agent_last_name"),
                    record.get("agent_suffix"),
                    record.get("agent_address1"),
                    record.get("agent_address2"),
                    record.get("agent_city"),
                    record.get("agent_state"),
                    record.get("agent_zip_code"),
                    record.get("agent_zip_extension"),
                    record.get("agent_country"),
                    datetime.now(),
                    source_file
                ))

            # Insert batch with separate connection
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    batch_inserted = 0
                    with db.get_connection() as conn:
                        cursor = conn.cursor()
                        try:
                            for params in batch_params:
                                cursor.execute(insert_query, params, prepare=False)
                                if cursor.rowcount > 0:
                                    batch_inserted += 1
                            # Context manager commits automatically
                            inserted_count += batch_inserted
                            break  # Success - exit retry loop
                        finally:
                            cursor.close()
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"    Warning: Batch {batch_num}/{total_batches} failed (attempt {attempt + 1}/{max_retries}), retrying...")
                        continue  # Retry with fresh connection
                    else:
                        # Last attempt failed - log and continue to next batch
                        print(f"    Error: Batch {batch_num}/{total_batches} failed after {max_retries} attempts: {e}")
                        break  # Move to next batch

            # Progress logging for large datasets
            if total_batches > 1 and batch_num % 10 == 0:
                print(f"    Progress: {batch_end}/{len(records)} records processed ({batch_num}/{total_batches} batches)")

        return inserted_count

    def load_tdlr_licenses(
        self,
        records: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load TDLR license records into raw.tdlr_licenses.

        Args:
            records: List of TDLR license dicts from Texas ODP
            source_file: Optional source file identifier

        Returns:
            Number of records inserted (excluding duplicates)
        """
        if not records:
            return 0

        inserted_count = 0
        batch_size = 50  # Smaller batches - each batch gets its own connection

        # Date parsing helper
        def parse_date(date_str):
            if not date_str:
                return None
            if isinstance(date_str, datetime):
                return date_str.date()
            # Try parsing ISO format from Socrata
            try:
                return datetime.fromisoformat(str(date_str).replace("Z", "+00:00")).date()
            except (ValueError, TypeError):
                # Try YYYY-MM-DD format
                try:
                    return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").date()
                except (ValueError, TypeError):
                    return None

        # Build INSERT query with ON CONFLICT for idempotent loading
        insert_query = """
            INSERT INTO raw.tdlr_licenses (
                socrata_id, license_number, license_type, license_expiration_date,
                business_name, business_address, business_city, business_zip,
                business_county, taxpayer_number, license_status, loaded_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (socrata_id)
            DO UPDATE SET
                license_status = EXCLUDED.license_status,
                license_expiration_date = EXCLUDED.license_expiration_date,
                loaded_at = EXCLUDED.loaded_at
        """

        # Process in batches
        total_batches = (len(records) + batch_size - 1) // batch_size
        print(f"  Processing {len(records)} records in {total_batches} batches of {batch_size}...")

        for batch_num, batch_start in enumerate(range(0, len(records), batch_size), 1):
            batch_end = min(batch_start + batch_size, len(records))
            batch = records[batch_start:batch_end]

            # Prepare batch parameters
            batch_params = []
            for record in batch:
                batch_params.append((
                    record.get("socrata_id"),
                    record.get("license_number"),
                    record.get("license_type"),
                    parse_date(record.get("license_expiration_date")),
                    record.get("business_name"),
                    record.get("business_address"),
                    record.get("business_city"),
                    record.get("business_zip"),
                    record.get("business_county"),
                    record.get("taxpayer_number"),
                    record.get("license_status"),
                    datetime.now()
                ))

            # Insert batch with separate connection
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    batch_inserted = 0
                    with db.get_connection() as conn:
                        cursor = conn.cursor()
                        try:
                            for params in batch_params:
                                cursor.execute(insert_query, params, prepare=False)
                                if cursor.rowcount > 0:
                                    batch_inserted += 1
                            # Context manager commits automatically
                            inserted_count += batch_inserted
                            break  # Success - exit retry loop
                        finally:
                            cursor.close()
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"    Warning: Batch {batch_num}/{total_batches} failed (attempt {attempt + 1}/{max_retries}), retrying...")
                        continue  # Retry with fresh connection
                    else:
                        # Last attempt failed - log and continue to next batch
                        print(f"    Error: Batch {batch_num}/{total_batches} failed after {max_retries} attempts: {e}")
                        break  # Move to next batch

            # Progress logging for large datasets
            if total_batches > 1 and batch_num % 10 == 0:
                print(f"    Progress: {batch_end}/{len(records)} records processed ({batch_num}/{total_batches} batches)")

        return inserted_count

    def load_tabc_pending_applications(
        self,
        applications: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load TABC pending license applications into raw.tabc_pending_applications.

        Args:
            applications: List of raw application dictionaries from Texas ODP
            source_file: Optional source file identifier for tracking

        Returns:
            Number of records inserted (excluding duplicates)
        """
        if not applications:
            return 0

        inserted_count = 0
        batch_size = 50  # Smaller batches - each batch gets its own connection

        # Convert date strings to DATE format
        def parse_date(date_str):
            if not date_str:
                return None
            if isinstance(date_str, datetime):
                return date_str.date()
            try:
                return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                return None

        # Build INSERT query with ON CONFLICT
        insert_query = """
            INSERT INTO raw.tabc_pending_applications (
                socrata_id, application_id, master_file_id,
                license_type, application_status,
                trade_name, owner,
                address, city, county, zip,
                submission_date,
                loaded_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (socrata_id)
            DO NOTHING
        """

        # Process in batches to avoid connection timeouts
        total_batches = (len(applications) + batch_size - 1) // batch_size
        for batch_num, batch_start in enumerate(range(0, len(applications), batch_size), 1):
            batch_end = min(batch_start + batch_size, len(applications))
            batch = applications[batch_start:batch_end]

            # Prepare batch parameters
            batch_params = []
            for app in batch:
                # Extract socrata_id from application dict
                # TABC API doesn't always return :id, so use applicationid as fallback
                socrata_id = app.get("socrata_id") or app.get(":id") or app.get("id") or app.get("applicationid")

                batch_params.append((
                    socrata_id,
                    app.get("application_id") or app.get("applicationid"),
                    app.get("master_file_id"),
                    app.get("license_type"),
                    app.get("application_status") or app.get("applicationstatus"),
                    app.get("trade_name"),
                    app.get("owner"),
                    app.get("address"),
                    app.get("city"),
                    app.get("county"),
                    app.get("zip"),
                    parse_date(app.get("submission_date")),
                    datetime.now(),
                ))

            # Insert batch - each batch gets its own connection
            batch_inserted = 0
            max_retries = 3

            for attempt in range(max_retries):
                try:
                    with db.get_connection() as conn:
                        cursor = conn.cursor()
                        try:
                            for params in batch_params:
                                cursor.execute(insert_query, params, prepare=False)
                                if cursor.rowcount > 0:
                                    batch_inserted += 1
                            # Context manager commits automatically
                            inserted_count += batch_inserted
                            break  # Success - exit retry loop
                        finally:
                            cursor.close()
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"    Warning: Batch {batch_num} failed (attempt {attempt + 1}/{max_retries}), retrying...")
                        continue  # Retry with fresh connection
                    else:
                        # Last attempt failed - log and continue to next batch
                        print(f"    Error: Batch {batch_num} failed after {max_retries} attempts: {e}")
                        break  # Move to next batch

            # Progress logging for large datasets
            if total_batches > 1 and batch_num % 10 == 0:
                print(f"    Progress: {batch_end}/{len(applications)} records processed ({batch_num}/{total_batches} batches)")

        return inserted_count

    def load_warn_notices(
        self,
        notices: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load WARN Act layoff notices into raw.warn_notices.

        Args:
            notices: List of raw notice dictionaries from Texas ODP
            source_file: Optional source file identifier for tracking

        Returns:
            Number of records inserted (excluding duplicates)
        """
        if not notices:
            return 0

        inserted_count = 0
        batch_size = 50  # Smaller batches - each batch gets its own connection

        # Convert date strings to DATE format
        def parse_date(date_str):
            if not date_str:
                return None
            if isinstance(date_str, datetime):
                return date_str.date()
            try:
                return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                return None

        # Build INSERT query with ON CONFLICT (composite PK)
        insert_query = """
            INSERT INTO raw.warn_notices (
                notice_date, job_site_name, county_name,
                city_name, wda_name,
                total_layoff_number, layoff_date,
                loaded_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (notice_date, job_site_name, county_name)
            DO NOTHING
        """

        # Process in batches to avoid connection timeouts
        total_batches = (len(notices) + batch_size - 1) // batch_size
        for batch_num, batch_start in enumerate(range(0, len(notices), batch_size), 1):
            batch_end = min(batch_start + batch_size, len(notices))
            batch = notices[batch_start:batch_end]

            # Prepare batch parameters
            batch_params = []
            for notice in batch:
                # Extract fields (handle field name variations)
                total_layoff = notice.get("total_layoff_number")
                if total_layoff:
                    try:
                        total_layoff = int(total_layoff)
                    except (ValueError, TypeError):
                        total_layoff = None

                batch_params.append((
                    parse_date(notice.get("notice_date")),
                    notice.get("job_site_name"),
                    notice.get("county_name"),
                    notice.get("city_name"),
                    notice.get("wda_name"),
                    total_layoff,
                    parse_date(notice.get("layoff_date")),
                    datetime.now(),
                ))

            # Insert batch - each batch gets its own connection
            batch_inserted = 0
            max_retries = 3

            for attempt in range(max_retries):
                try:
                    with db.get_connection() as conn:
                        cursor = conn.cursor()
                        try:
                            for params in batch_params:
                                cursor.execute(insert_query, params, prepare=False)
                                if cursor.rowcount > 0:
                                    batch_inserted += 1
                            # Context manager commits automatically
                            inserted_count += batch_inserted
                            break  # Success - exit retry loop
                        finally:
                            cursor.close()
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"    Warning: Batch {batch_num} failed (attempt {attempt + 1}/{max_retries}), retrying...")
                        continue  # Retry with fresh connection
                    else:
                        # Last attempt failed - log and continue to next batch
                        print(f"    Error: Batch {batch_num} failed after {max_retries} attempts: {e}")
                        break  # Move to next batch

            # Progress logging for large datasets
            if total_batches > 1 and batch_num % 10 == 0:
                print(f"    Progress: {batch_end}/{len(notices)} records processed ({batch_num}/{total_batches} batches)")

        return inserted_count
