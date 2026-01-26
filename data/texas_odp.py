import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Iterator
from urllib.parse import urlparse

from config.settings import settings
from config.naics_taxonomy import is_relevant_naics, RELEVANT_NAICS_PREFIXES

# SODA 3 defaults per Socrata docs
DEFAULT_QUERY_TIMEOUT = 600
DEFAULT_PAGE_SIZE = 1000

COUNTY_NAME_TO_CODE = {
    "TRAVIS": "227",
    "WILLIAMSON": "246",
    "BASTROP": "011",
    "BURNET": "027",
    "MILAM": "166",
    "BELL": "014",
    "CORYELL": "050",
    "MCLENNAN": "161",
    "LLANO": "150",
    "BLANCO": "016",
    "HAYS": "105",
    "CALDWELL": "028",
    "COMAL": "046",
    "GUADALUPE": "094",
    "LEE": "144",
    "BRAZOS": "021",
    "FALLS": "073",
    "LIMESTONE": "081",
    "ELLIS": "070",
    "JOHNSON": "126",
}
COUNTY_CODE_TO_NAME = {code: name for name, code in COUNTY_NAME_TO_CODE.items()}


class TexasOpenDataClient:
    def __init__(self):
        self.app_token = settings.TEXAS_OPEN_DATA_TOKEN
        self.sales_tax_endpoint = settings.SALES_TAX_ENDPOINT
        self.beverage_endpoint = settings.BEVERAGE_ENDPOINT
        self.franchise_tax_endpoint = settings.FRANCHISE_TAX_ENDPOINT
        self.veteran_business_endpoint = settings.VETERAN_BUSINESS_ENDPOINT
        self.tdlr_licenses_endpoint = settings.TDLR_LICENSES_ENDPOINT
        self.tabc_pending_endpoint = settings.TABC_PENDING_ENDPOINT
        self.warn_notices_endpoint = settings.WARN_NOTICES_ENDPOINT

    def _build_headers(self) -> dict:
        """Build request headers. X-App-Token preferred for production over user auth."""
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.app_token:
            headers["X-App-Token"] = self.app_token
        return headers

    @staticmethod
    def _resource_url_to_query_url(resource_url: str) -> str:
        """Build SODA 3 /query endpoint from SODA 2 resource URL.
        e.g. https://data.texas.gov/resource/jrea-zgmq.json
         -> https://data.texas.gov/api/v3/views/jrea-zgmq/query.json
        """
        parsed = urlparse(resource_url)
        path = parsed.path.rstrip("/")
        # .../resource/jrea-zgmq.json or .../jrea-zgmq.json
        segment = path.split("/")[-1]
        dataset_id = segment.removesuffix(".json") if segment.endswith(".json") else segment
        return f"{parsed.scheme}://{parsed.netloc}/api/v3/views/{dataset_id}/query.json"

    def _execute_soda3_page(
        self,
        query_url: str,
        soql: str,
        page_number: int,
        page_size: int = DEFAULT_PAGE_SIZE,
        timeout: int = DEFAULT_QUERY_TIMEOUT,
        include_system: bool = True,
        include_synthetic: bool = False,
        ordering_specifier: str = "discard",
        parameters: Optional[Dict] = None,
    ) -> List[Dict]:
        """Execute one page of a SODA 3 POST /query. Returns list of row dicts."""
        body = {
            "query": soql,
            "page": {"pageNumber": page_number, "pageSize": page_size},
            "includeSystem": include_system,
            "includeSynthetic": include_synthetic,
            "orderingSpecifier": ordering_specifier,
        }
        if parameters:
            body["parameters"] = parameters
        resp = requests.post(
            query_url,
            json=body,
            headers=self._build_headers(),
            timeout=min(timeout + 30, 660),
        )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("rows", data.get("resultSet", []))

    def _fetch_paginated_soda3(
        self,
        query_url: str,
        soql: str,
        page_size: int = DEFAULT_PAGE_SIZE,
        timeout: int = DEFAULT_QUERY_TIMEOUT,
        include_system: bool = True,
        include_synthetic: bool = False,
        ordering_specifier: str = "discard",
        parameters: Optional[Dict] = None,
    ) -> Iterator[Dict]:
        """Stream rows from SODA 3 /query using pagination (~1000 per batch)."""
        page_number = 1
        while True:
            rows = self._execute_soda3_page(
                query_url,
                soql,
                page_number,
                page_size=page_size,
                timeout=timeout,
                include_system=include_system,
                include_synthetic=include_synthetic,
                ordering_specifier=ordering_specifier,
                parameters=parameters,
            )
            for row in rows:
                yield row
            if len(rows) < page_size:
                break
            page_number += 1

    def _soda2_fallback(
        self, resource_url: str, params: Dict, timeout: int = 120, paginate: bool = False
    ) -> List[Dict]:
        """
        SODA 2 GET fallback when /query (SODA 3) is unavailable.

        Args:
            resource_url: SODA 2 resource endpoint
            params: Query parameters
            timeout: Request timeout
            paginate: If True, paginate through all records using $offset

        Returns:
            List of records
        """
        if not paginate:
            # Single request (original behavior)
            resp = requests.get(
                resource_url,
                params=params,
                headers=self._build_headers(),
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, list) else []

        # Paginated fetch using $offset
        all_data = []
        offset = 0
        page_size = 1000  # SODA 2 default limit

        # Set limit in params
        params = params.copy()  # Don't modify original
        params["$limit"] = page_size

        while True:
            params["$offset"] = offset
            resp = requests.get(
                resource_url,
                params=params,
                headers=self._build_headers(),
                timeout=timeout,
            )
            resp.raise_for_status()
            batch = resp.json()

            if not isinstance(batch, list):
                break

            if not batch:
                break

            all_data.extend(batch)
            print(f"  Fetched {len(all_data)} records so far... (offset={offset})")

            # If we got less than page_size, we're done
            if len(batch) < page_size:
                break

            offset += page_size

        return all_data

    @staticmethod
    def _map_counties_to_codes(counties: Optional[List[str]]) -> List[str]:
        if not counties:
            return []
        codes: List[str] = []
        for county in counties:
            if not county:
                continue
            normalized = county.strip()
            if normalized.isdigit():
                codes.append(normalized.zfill(3))
                continue
            mapped = COUNTY_NAME_TO_CODE.get(normalized.upper())
            if mapped:
                codes.append(mapped)
        return codes

    @staticmethod
    def _code_to_county_name(code: Optional[str]) -> Optional[str]:
        if not code:
            return None
        normalized = code.strip().zfill(3)
        return COUNTY_CODE_TO_NAME.get(normalized, normalized)

    @staticmethod
    def _format_mailing_address(record: Dict) -> Optional[str]:
        parts = [
            record.get("taxpayer_address"),
            record.get("taxpayer_city"),
            record.get("taxpayer_state"),
            record.get("taxpayer_zip_code") or record.get("taxpayer_zip"),
        ]
        cleaned = [part for part in parts if part]
        return ", ".join(cleaned) if cleaned else None

    def fetch_sales_tax_permits(
        self,
        days_back: int = 7,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch sales tax permits from Texas ODP. Uses SODA 3 /query (POST, SoQL,
        pagination) when available; falls back to SODA 2 GET when not.
        Args:
            days_back: Number of days to look back
            counties: List of counties to filter (default: from settings)
            timeout: Query timeout in seconds (default 600 for SODA 3).
            page_size: Rows per page for pagination (default 1000).
        Returns:
            List of permit dictionaries
        """
        if counties is None:
            counties = settings.TARGET_COUNTIES
        start_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
        county_codes = self._map_counties_to_codes(counties)

        # Build WHERE clause (SoQL-compatible; reused for SODA 2 $where)
        where_parts = [f"outlet_permit_issue_date >= '{start_date}'"]
        if county_codes:
            county_list = "', '".join(county_codes)
            where_parts.append(f"outlet_county_code IN ('{county_list}')")

        # Build NAICS filter
        naics_conditions: List[str] = []
        for prefix in RELEVANT_NAICS_PREFIXES:
            if not prefix.isdigit():
                continue
            factor = 10 ** (6 - len(prefix))
            start = int(prefix) * factor
            end = start + factor - 1
            naics_conditions.append(f"outlet_naics_code BETWEEN {start} AND {end}")
        if naics_conditions:
            where_parts.append(f"({' OR '.join(naics_conditions)})")
        where_clause = " AND ".join(where_parts)

        # Use SELECT * - :id will be included automatically with include_system=True
        # Note: SELECT :id, * syntax may not work in SoQL, but include_system=True adds system fields
        soql = f"SELECT * WHERE {where_clause} ORDER BY outlet_permit_issue_date DESC"
        query_url = self._resource_url_to_query_url(self.sales_tax_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching permits issued in last {days_back} days...")
        print(f"Counties: {', '.join(counties)}")
        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
            # Check if SODA 3 actually returned :id (may succeed but not include system fields)
            if data and (":id" not in data[0] and "id" not in data[0]):
                print("SODA 3 succeeded but missing :id field, falling back to SODA 2 GET")
                raise ValueError("SODA 3 response missing system fields")
        except (requests.HTTPError, requests.Timeout, requests.RequestException, ValueError) as e:
            if not isinstance(e, ValueError):
                print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            # SODA 2: Use $select=:*,* to include system fields like :id
            data = self._soda2_fallback(
                self.sales_tax_endpoint,
                {
                    "$select": ":*,*",  # Include all system fields (:id, :created_at, etc.)
                    "$where": where_clause,
                    "$limit": 10000,
                    "$order": "outlet_permit_issue_date DESC",
                },
                timeout=min(_timeout, 120),
            )

        normalized: List[Dict] = []
        for permit in data:
            naics_code = permit.get("outlet_naics_code")
            if not is_relevant_naics(str(naics_code) if naics_code is not None else None):
                continue
            inside_indicator = permit.get("outlet_inside_outside_city_limits_indicator", "")
            inside_city_limits = "Y" if inside_indicator in {"Y", "I"} else "N"
            # Extract :id from Socrata response (may be keyed as :id or id)
            socrata_id = permit.get(":id") or permit.get("id")
            normalized.append({
                "socrata_id": socrata_id,  # Socrata's unique identifier
                "taxpayer_number": permit.get("taxpayer_number"),
                "outlet_number": permit.get("outlet_number"),
                "taxpayer_name": permit.get("taxpayer_name"),
                "outlet_address": permit.get("outlet_address"),
                "outlet_city": permit.get("outlet_city"),
                "outlet_zip": permit.get("outlet_zip_code"),
                "outlet_county": self._code_to_county_name(permit.get("outlet_county_code")),
                "inside_city_limits": inside_city_limits,
                "outlet_first_sales_date": permit.get("outlet_first_sales_date"),
                "permit_issue_date": permit.get("outlet_permit_issue_date"),
                "naics_code": naics_code,
                "naics_description": None,
                "taxpayer_mailing_address": self._format_mailing_address(permit),
            })
        print(f"OK Found {len(normalized)} permits")
        return normalized

    def fetch_mixed_beverage_receipts(
        self,
        months_back: int = 12,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch mixed beverage receipts for revenue analytics. Uses SODA 3 /query
        (POST, SoQL, pagination) when available; falls back to SODA 2 GET.
        Args:
            months_back: Number of months of history
            counties: List of counties (optional filter)
            timeout: Query timeout in seconds (default 600 for SODA 3).
            page_size: Rows per page for pagination (default 1000).
        Returns:
            List of receipt dictionaries
        """
        start_date = (datetime.now() - timedelta(days=months_back * 30)).strftime("%Y-%m-%d")
        county_codes = self._map_counties_to_codes(counties)
        where_parts = [f"obligation_end_date_yyyymmdd >= '{start_date}'"]
        if county_codes:
            county_list = "', '".join(county_codes)
            where_parts.append(f"location_county IN ('{county_list}')")
        where_clause = " AND ".join(where_parts)

        soql = f"SELECT * WHERE {where_clause} ORDER BY obligation_end_date_yyyymmdd DESC"
        query_url = self._resource_url_to_query_url(self.beverage_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching beverage receipts from {start_date}...")
        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
        except (requests.HTTPError, requests.Timeout, requests.RequestException) as e:
            print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            data = self._soda2_fallback(
                self.beverage_endpoint,
                {
                    "$where": where_clause,
                    "$limit": 50000,
                    "$order": "obligation_end_date_yyyymmdd DESC",
                },
                timeout=min(_timeout, 120),
            )

        normalized: List[Dict] = []
        for receipt in data:
            raw_date = receipt.get("obligation_end_date_yyyymmdd")
            if raw_date and len(raw_date) == 8:
                obligation_end_date = f"{raw_date[0:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
            else:
                obligation_end_date = None

            normalized.append({
                "taxpayer_number": receipt.get("taxpayer_number"),
                "location_name": receipt.get("location_name"),
                "location_address": receipt.get("location_address"),
                "location_city": receipt.get("location_city"),
                "location_zip": receipt.get("location_zip"),
                "obligation_end_date": obligation_end_date,
                "total_receipts": receipt.get("total_receipts"),
                "liquor_receipts": receipt.get("liquor_receipts"),
                "wine_receipts": receipt.get("wine_receipts"),
                "beer_receipts": receipt.get("beer_receipts"),
                "tabc_permit_number": receipt.get("tabc_permit_number"),
            })
        print(f"OK Found {len(normalized)} receipt records")
        return normalized

    def fetch_franchise_tax_permits(
        self,
        days_back: int = 90,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch franchise tax permits for office tenant pipeline. Uses SODA 3 /query
        (POST, SoQL, pagination) when available; falls back to SODA 2 GET.
        Args:
            days_back: Days to look back for new formations
            counties: List of counties to filter
            timeout: Query timeout in seconds (default 600 for SODA 3).
            page_size: Rows per page for pagination (default 1000).
        Returns:
            List of permit dictionaries
        """
        if counties is None:
            counties = settings.TARGET_COUNTIES
        start_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
        county_codes = self._map_counties_to_codes(counties)
        where_parts = [
            f"responsibility_beginning_date >= '{start_date}'",
            "trim(right_to_transact_business_code) = 'A'",
        ]
        if county_codes:
            county_list = "', '".join(county_codes)
            where_parts.append(f"taxpayer_county_code IN ('{county_list}')")
        where_clause = " AND ".join(where_parts)

        soql = f"SELECT * WHERE {where_clause} ORDER BY responsibility_beginning_date DESC"
        query_url = self._resource_url_to_query_url(self.franchise_tax_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching franchise tax permits from last {days_back} days...")
        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
        except (requests.HTTPError, requests.Timeout, requests.RequestException) as e:
            print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            data = self._soda2_fallback(
                self.franchise_tax_endpoint,
                {
                    "$where": where_clause,
                    "$limit": 10000,
                    "$order": "responsibility_beginning_date DESC",
                },
                timeout=min(_timeout, 120),
            )

        normalized: List[Dict] = []
        for permit in data:
            normalized.append({
                "taxpayer_number": permit.get("taxpayer_number"),
                "taxpayer_name": permit.get("taxpayer_name"),
                "mailing_address": self._format_mailing_address(permit),
                "mailing_city": permit.get("taxpayer_city"),
                "mailing_zip": permit.get("taxpayer_zip"),
                "mailing_county": self._code_to_county_name(permit.get("taxpayer_county_code")),
                "responsibility_begin_date": permit.get("responsibility_beginning_date"),
                "right_to_transact_status": permit.get("right_to_transact_business_code"),
                "entity_type": permit.get("taxpayer_organizational_type"),
            })
        print(f"OK Found {len(normalized)} franchise permits")
        return normalized

    def fetch_sales_tax_permits_by_date_range(
        self,
        start_date: str,
        end_date: str,
        counties: Optional[List[str]] = None,
        apply_naics_filter: bool = False,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch sales tax permits by explicit date range. Returns raw permit data
        without NAICS filtering when apply_naics_filter=False (for analytics backfill).
        
        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            counties: List of counties to filter (optional)
            apply_naics_filter: If False, fetches ALL businesses (for raw data layer)
            timeout: Query timeout in seconds (default 600 for SODA 3)
            page_size: Rows per page for pagination (default 1000)
            
        Returns:
            List of raw permit dictionaries (not normalized)
        """
        county_codes = self._map_counties_to_codes(counties)
        
        # Build WHERE clause
        where_parts = [
            f"outlet_permit_issue_date >= '{start_date}'",
            f"outlet_permit_issue_date <= '{end_date}'"
        ]
        if county_codes:
            county_list = "', '".join(county_codes)
            where_parts.append(f"outlet_county_code IN ('{county_list}')")
        
        # Build NAICS filter only if requested
        if apply_naics_filter:
            naics_conditions: List[str] = []
            for prefix in RELEVANT_NAICS_PREFIXES:
                if not prefix.isdigit():
                    continue
                factor = 10 ** (6 - len(prefix))
                start = int(prefix) * factor
                end = start + factor - 1
                naics_conditions.append(f"outlet_naics_code BETWEEN {start} AND {end}")
            if naics_conditions:
                where_parts.append(f"({' OR '.join(naics_conditions)})")
        
        where_clause = " AND ".join(where_parts)
        # Use SELECT * - :id will be included automatically with include_system=True
        soql = f"SELECT * WHERE {where_clause} ORDER BY outlet_permit_issue_date ASC"
        query_url = self._resource_url_to_query_url(self.sales_tax_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching permits from {start_date} to {end_date}...")
        if not apply_naics_filter:
            print("(No NAICS filter - fetching ALL businesses)")
        if county_codes:
            county_names = [COUNTY_CODE_TO_NAME.get(code, code) for code in county_codes]
            print(f"Counties: {', '.join(county_names)}")
        
        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
            # Check if SODA 3 actually returned :id (may succeed but not include system fields)
            if data and (":id" not in data[0] and "id" not in data[0]):
                print("SODA 3 succeeded but missing :id field, falling back to SODA 2 GET")
                raise ValueError("SODA 3 response missing system fields")
        except (requests.HTTPError, requests.Timeout, requests.RequestException, ValueError) as e:
            if not isinstance(e, ValueError):
                print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            # SODA 2: Use $select=:*,* to include system fields like :id
            data = self._soda2_fallback(
                self.sales_tax_endpoint,
                {
                    "$select": ":*,*",  # Include all system fields (:id, :created_at, etc.)
                    "$where": where_clause,
                    "$limit": 100000,
                    "$order": "outlet_permit_issue_date ASC",
                },
                timeout=min(_timeout, 120),
            )
        
        print(f"OK Found {len(data)} permit records")
        return data  # Return raw data, not normalized

    def fetch_mixed_beverage_receipts_by_date_range(
        self,
        start_date: str,
        end_date: str,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch mixed beverage receipts by explicit date range. Handles YYYYMMDD
        date format conversion for beverage endpoint.
        
        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            counties: List of counties to filter (optional)
            timeout: Query timeout in seconds (default 600 for SODA 3)
            page_size: Rows per page for pagination (default 1000)
            
        Returns:
            List of raw receipt dictionaries (not normalized)
        """
        # Convert to YYYYMMDD format for text field comparison
        # The field is stored as text in YYYYMMDD format, so we must compare as strings
        start_yyyymmdd = start_date.replace("-", "")
        end_yyyymmdd = end_date.replace("-", "")
        
        # If end_date is today, use yesterday to avoid API issues
        today_str = datetime.now().strftime("%Y%m%d")
        if end_yyyymmdd == today_str:
            yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
            end_yyyymmdd = yesterday
        
        county_codes = self._map_counties_to_codes(counties)
        # Match working function exactly: use YYYY-MM-DD format with >= operator only
        # Note: The working fetch_mixed_beverage_receipts doesn't use an upper bound
        # We'll fetch all records >= start_date and filter by end_date in Python if needed
        where_parts = [f"obligation_end_date_yyyymmdd >= '{start_date}'"]
        if county_codes:
            county_list = "', '".join(county_codes)
            where_parts.append(f"location_county IN ('{county_list}')")
        where_clause = " AND ".join(where_parts)
        soql = f"SELECT * WHERE {where_clause} ORDER BY obligation_end_date_yyyymmdd ASC"
        query_url = self._resource_url_to_query_url(self.beverage_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching beverage receipts from {start_date} to {end_date}...")
        if county_codes:
            county_names = [COUNTY_CODE_TO_NAME.get(code, code) for code in county_codes]
            print(f"Counties: {', '.join(county_names)}")
        
        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
        except (requests.HTTPError, requests.Timeout, requests.RequestException) as e:
            print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            data = self._soda2_fallback(
                self.beverage_endpoint,
                {
                    "$where": where_clause,
                    "$limit": 50000,
                    "$order": "obligation_end_date_yyyymmdd ASC",
                },
                timeout=min(_timeout, 120),
            )
        
        # Filter by end_date in Python if we didn't include it in the query
        if end_date and end_date != start_date:
            end_yyyymmdd = end_date.replace("-", "")
            original_count = len(data)
            data = [
                rec for rec in data 
                if rec.get("obligation_end_date_yyyymmdd") and rec.get("obligation_end_date_yyyymmdd") <= end_yyyymmdd
            ]
        print(f"OK Found {len(data)} receipt records")
        return data  # Return raw data, not normalized

    def fetch_franchise_tax_permits_by_date_range(
        self,
        start_date: str,
        end_date: str,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch franchise tax permits by explicit date range.
        
        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            counties: List of counties to filter (optional)
            timeout: Query timeout in seconds (default 600 for SODA 3)
            page_size: Rows per page for pagination (default 1000)
            
        Returns:
            List of raw franchise tax dictionaries (not normalized)
        """
        county_codes = self._map_counties_to_codes(counties)
        where_parts = [
            f"responsibility_beginning_date >= '{start_date}'",
            f"responsibility_beginning_date <= '{end_date}'"
        ]
        if county_codes:
            county_list = "', '".join(county_codes)
            where_parts.append(f"taxpayer_county_code IN ('{county_list}')")
        where_clause = " AND ".join(where_parts)

        soql = f"SELECT * WHERE {where_clause} ORDER BY responsibility_beginning_date ASC"
        query_url = self._resource_url_to_query_url(self.franchise_tax_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching franchise tax permits from {start_date} to {end_date}...")
        if county_codes:
            county_names = [COUNTY_CODE_TO_NAME.get(code, code) for code in county_codes]
            print(f"Counties: {', '.join(county_names)}")
        
        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
        except (requests.HTTPError, requests.Timeout, requests.RequestException) as e:
            print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            data = self._soda2_fallback(
                self.franchise_tax_endpoint,
                {
                    "$where": where_clause,
                    "$limit": 100000,
                    "$order": "responsibility_beginning_date ASC",
                },
                timeout=min(_timeout, 120),
            )
        
        print(f"OK Found {len(data)} franchise tax records")
        return data  # Return raw data, not normalized

    def fetch_all_franchise_tax_status(
        self,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch ALL franchise tax status records (no date filtering).
        This is useful for getting a complete snapshot of all businesses.
        
        Args:
            counties: List of counties to filter (optional)
            timeout: Query timeout in seconds (default 600 for SODA 3)
            page_size: Rows per page for pagination (default 1000)
            
        Returns:
            List of raw franchise tax dictionaries (not normalized)
        """
        county_codes = self._map_counties_to_codes(counties)
        where_parts = []
        
        if county_codes:
            county_list = "', '".join(county_codes)
            where_parts.append(f"taxpayer_county_code IN ('{county_list}')")
        
        if where_parts:
            where_clause = " AND ".join(where_parts)
            soql = f"SELECT * WHERE {where_clause} ORDER BY taxpayer_number ASC"
        else:
            # No filters - fetch all records
            soql = "SELECT * ORDER BY taxpayer_number ASC"
        
        query_url = self._resource_url_to_query_url(self.franchise_tax_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print("Fetching ALL franchise tax status records...")
        if county_codes:
            county_names = [COUNTY_CODE_TO_NAME.get(code, code) for code in county_codes]
            print(f"Counties: {', '.join(county_names)}")
        else:
            print("No county filter - fetching all counties")
        
        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
        except (requests.HTTPError, requests.Timeout, requests.RequestException) as e:
            print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            params = {
                "$limit": 100000,  # SODA 2 has a limit, but we'll paginate if needed
                "$order": "taxpayer_number ASC",
            }
            if county_codes:
                county_list = "', '".join(county_codes)
                params["$where"] = f"taxpayer_county_code IN ('{county_list}')"
            
            # For SODA 2, we need to handle pagination manually if there are more than 100k records
            data = self._soda2_fallback(
                self.franchise_tax_endpoint,
                params,
                timeout=min(_timeout, 120),
            )
            
            # Note: SODA 2 has a 50,000 record limit per request
            # If we need more, we'd need to implement offset-based pagination
            if len(data) >= 50000:
                print(f"⚠ Warning: Fetched {len(data)} records. SODA 2 has a 50k limit per request.")
                print("  Consider using SODA 3 or filtering by date range for larger datasets.")

        print(f"OK Found {len(data)} franchise tax records")
        return data  # Return raw data, not normalized

    def fetch_veteran_businesses(
        self,
        status_filter: str = "In existence",
        page_size: int = DEFAULT_PAGE_SIZE
    ) -> List[Dict]:
        """
        Fetch veteran-owned business records from TX Secretary of State.
        Loads ALL Texas veteran businesses (no county filter at API level).

        Args:
            status_filter: Business status (default: "In existence" for active businesses)
            page_size: Records per page (default: 1000)

        Returns:
            List of veteran business records with normalized field names
        """
        print("=" * 70)
        print(f"Fetching Veteran-Owned Businesses from TX SOS")
        print(f"Status filter: {status_filter}")
        print("=" * 70)

        # Build SODA 3 query
        query_url = self._resource_url_to_query_url(self.veteran_business_endpoint)

        # Build SoQL WHERE clause
        where_clauses = []
        if status_filter:
            where_clauses.append(f"`STATUS_DESCRIPTION` = '{status_filter}'")

        soql = "SELECT *"
        if where_clauses:
            soql += " WHERE " + " AND ".join(where_clauses)

        print(f"SoQL: {soql}")
        print()

        # Try SODA 3 first
        data = []
        try:
            print("Attempting SODA 3 paginated fetch...")
            for row in self._fetch_paginated_soda3(
                query_url,
                soql,
                page_size=page_size,
                include_system=True  # Include :id field for deduplication
            ):
                data.append(row)
            print(f"✓ SODA 3 success: Fetched {len(data)} records")
        except Exception as soda3_error:
            print(f"⚠ SODA 3 failed: {soda3_error}")
            print("Falling back to SODA 2...")

            # SODA 2 fallback with pagination
            params = {}
            if status_filter:
                params["$where"] = f"STATUS_DESCRIPTION = '{status_filter}'"

            data = self._soda2_fallback(
                self.veteran_business_endpoint,
                params,
                timeout=120,
                paginate=True  # Enable pagination to fetch all records
            )

            print(f"✓ SODA 2 paginated fetch complete: {len(data)} records")

        # Normalize field names to lowercase with underscores
        normalized = []
        for record in data:
            # Extract Socrata :id for deduplication
            socrata_id = record.get(":id") or record.get("id")

            normalized.append({
                "socrata_id": socrata_id,
                "filing_number": record.get("FILING_NUMBER") or record.get("filing_number"),
                "taxid": record.get("TAXID") or record.get("taxid"),
                "name": record.get("NAME") or record.get("name"),
                "status_description": record.get("STATUS_DESCRIPTION") or record.get("status_description"),
                "corp_type": record.get("CORP_TYPE") or record.get("corp_type"),
                "creation_date": record.get("CREATION_DATE") or record.get("creation_date"),
                "inactive_date": record.get("INACTIVE_DATE") or record.get("inactive_date"),
                # Entity location
                "entity_address1": record.get("ENTITY_ADDRESS1") or record.get("entity_address1"),
                "entity_address2": record.get("ENTITY_ADDRESS2") or record.get("entity_address2"),
                "entity_city": record.get("ENTITY_CITY") or record.get("entity_city"),
                "entity_state": record.get("ENTITY_STATE") or record.get("entity_state"),
                "entity_zip_code": record.get("ENTITY_ZIP_CODE") or record.get("entity_zip_code"),
                "entity_zip_extension": record.get("ENTITY_ZIP_EXTENSION") or record.get("entity_zip_extension"),
                "entity_country": record.get("ENTITY_COUNTRY") or record.get("entity_country"),
                # Registered agent
                "agent_business_name": record.get("AGENT_BUSINESS_NAME") or record.get("agent_business_name"),
                "agent_first_name": record.get("AGENT_FIRST_NAME") or record.get("agent_first_name"),
                "agent_middle_name": record.get("AGENT_MIDDLE_NAME") or record.get("agent_middle_name"),
                "agent_last_name": record.get("AGENT_LAST_NAME") or record.get("agent_last_name"),
                "agent_suffix": record.get("AGENT_SUFFIX") or record.get("agent_suffix"),
                "agent_address1": record.get("AGENT_ADDRESS1") or record.get("agent_address1"),
                "agent_address2": record.get("AGENT_ADDRESS2") or record.get("agent_address2"),
                "agent_city": record.get("AGENT_CITY") or record.get("agent_city"),
                "agent_state": record.get("AGENT_STATE") or record.get("agent_state"),
                "agent_zip_code": record.get("AGENT_ZIP_CODE") or record.get("agent_zip_code"),
                "agent_zip_extension": record.get("AGENT_ZIP_EXTENSION") or record.get("agent_zip_extension"),
                "agent_country": record.get("AGENT_COUNTRY") or record.get("agent_country"),
            })

        print(f"OK Found {len(normalized)} veteran business records")
        return normalized

    def fetch_tdlr_licenses(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        status_filter: str = "Active",
        license_types: Optional[List[str]] = None,
        page_size: int = DEFAULT_PAGE_SIZE
    ) -> List[Dict]:
        """
        Fetch TDLR (Texas Department of Licensing & Regulation) licenses.
        Includes salons, barber shops, vehicle dealers, etc.

        Args:
            start_date: Filter by license_expiration_date >= start_date (YYYY-MM-DD)
            end_date: Filter by license_expiration_date <= end_date (YYYY-MM-DD)
            status_filter: License status (default: "Active")
            license_types: List of license types to fetch (e.g., ["Barber Shop", "Cosmetology Salon"])
            page_size: Records per page (default: 1000)

        Returns:
            List of TDLR license records with normalized field names
        """
        print("=" * 70)
        print(f"Fetching TDLR Licenses from Texas ODP")
        print(f"Date range: {start_date or 'N/A'} to {end_date or 'N/A'}")
        print(f"Status filter: {status_filter}")
        if license_types:
            print(f"License types: {', '.join(license_types)}")
        print("=" * 70)

        # Build SODA 3 query
        query_url = self._resource_url_to_query_url(self.tdlr_licenses_endpoint)

        # Build SoQL WHERE clause
        where_clauses = []
        if start_date:
            where_clauses.append(f"`license_expiration_date` >= '{start_date}T00:00:00.000'")
        if end_date:
            where_clauses.append(f"`license_expiration_date` <= '{end_date}T23:59:59.999'")
        if status_filter:
            where_clauses.append(f"`license_status` = '{status_filter}'")
        if license_types:
            types_str = "', '".join(license_types)
            where_clauses.append(f"`license_type` IN ('{types_str}')")

        soql = "SELECT *"
        if where_clauses:
            soql += " WHERE " + " AND ".join(where_clauses)

        print(f"SoQL: {soql}")
        print()

        # Try SODA 3 first
        data = []
        try:
            print("Attempting SODA 3 paginated fetch...")
            for row in self._fetch_paginated_soda3(
                query_url,
                soql,
                page_size=page_size,
                include_system=True  # Include :id field for deduplication
            ):
                data.append(row)
            print(f"OK SODA 3 success: Fetched {len(data)} records")
        except Exception as soda3_error:
            print(f"WARN SODA 3 failed: {soda3_error}")
            print("Falling back to SODA 2...")

            # SODA 2 fallback with pagination
            params = {}
            where_parts = []
            if start_date:
                where_parts.append(f"license_expiration_date >= '{start_date}T00:00:00.000'")
            if end_date:
                where_parts.append(f"license_expiration_date <= '{end_date}T23:59:59.999'")
            if status_filter:
                where_parts.append(f"license_status = '{status_filter}'")

            if where_parts:
                params["$where"] = " AND ".join(where_parts)

            data = self._soda2_fallback(
                self.tdlr_licenses_endpoint,
                params,
                timeout=120,
                paginate=True  # Enable pagination to fetch all records
            )

            print(f"OK SODA 2 paginated fetch complete: {len(data)} records")

        # Normalize field names to lowercase with underscores
        normalized = []
        for record in data:
            # Extract Socrata :id for deduplication
            socrata_id = record.get(":id") or record.get("id")

            normalized.append({
                "socrata_id": socrata_id,
                "license_number": record.get("license_number"),
                "license_type": record.get("license_type"),
                "license_expiration_date": record.get("license_expiration_date"),
                "business_name": record.get("business_name"),
                "business_address": record.get("business_address"),
                "business_city": record.get("business_city"),
                "business_zip": record.get("business_zip") or record.get("business_zip_code"),
                "business_county": record.get("business_county"),
                "license_status": record.get("license_status"),
                # Note: TDLR data may not have taxpayer_number directly
                # May need to match by business_name or other fields
                "taxpayer_number": record.get("taxpayer_number") or record.get("taxid"),
            })

        print(f"OK Found {len(normalized)} TDLR license records")
        return normalized

    def fetch_tabc_pending_applications(
        self,
        days_back: int = 90,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch TABC pending license applications from Texas ODP.
        These represent businesses actively planning to open (60-180 day lead time).
        Uses SODA 3 /query (POST, SoQL, pagination) when available; falls back to SODA 2 GET.

        Args:
            days_back: Number of days to look back for application submissions
            counties: List of counties to filter (default: from settings)
            timeout: Query timeout in seconds (default 600 for SODA 3)
            page_size: Rows per page for pagination (default 1000)

        Returns:
            List of application dictionaries
        """
        if counties is None:
            counties = settings.TARGET_COUNTIES
        start_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")

        # Build WHERE clause (county field is 'county', not code-based)
        where_parts = [f"submission_date >= '{start_date}'"]
        if counties:
            # IMPORTANT: Convert to title case (Travis not TRAVIS) - API is case-sensitive
            county_list = "', '".join(c.title() for c in counties)
            where_parts.append(f"county IN ('{county_list}')")
        # Filter for active/pending applications (simplified to avoid encoding issues)
        # Note: Removed complex status filter due to API encoding issues with special characters
        where_clause = " AND ".join(where_parts)

        soql = f"SELECT * WHERE {where_clause} ORDER BY submission_date DESC"
        query_url = self._resource_url_to_query_url(self.tabc_pending_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching TABC pending applications from {start_date}...")
        print(f"Counties: {', '.join(counties)}")

        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
            # Check if SODA 3 returned :id field
            if data and (":id" not in data[0] and "id" not in data[0]):
                print("SODA 3 succeeded but missing :id field, falling back to SODA 2 GET")
                raise ValueError("SODA 3 response missing system fields")
        except (requests.HTTPError, requests.Timeout, requests.RequestException, ValueError) as e:
            if not isinstance(e, ValueError):
                print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            data = self._soda2_fallback(
                self.tabc_pending_endpoint,
                {
                    "$where": where_clause,
                    "$limit": 50000,
                    "$order": "submission_date DESC",
                },
                timeout=min(_timeout, 120),
            )

        print(f"OK Found {len(data)} TABC pending applications")
        return data

    def fetch_warn_notices(
        self,
        start_date: str,
        end_date: str,
        counties: Optional[List[str]] = None,
        *,
        timeout: Optional[int] = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> List[Dict]:
        """
        Fetch WARN Act layoff notices from Texas ODP.
        These represent potential distress signals and sublease opportunities.
        Uses SODA 3 /query (POST, SoQL, pagination) when available; falls back to SODA 2 GET.

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            counties: List of counties to filter (default: from settings)
            timeout: Query timeout in seconds (default 600 for SODA 3)
            page_size: Rows per page for pagination (default 1000)

        Returns:
            List of WARN notice dictionaries
        """
        if counties is None:
            counties = settings.TARGET_COUNTIES

        # Build WHERE clause (county field is 'county_name', not code-based)
        where_parts = [
            f"notice_date >= '{start_date}'",
            f"notice_date <= '{end_date}'"
        ]
        if counties:
            county_list = "', '".join(counties)
            where_parts.append(f"county_name IN ('{county_list}')")
        where_clause = " AND ".join(where_parts)

        soql = f"SELECT * WHERE {where_clause} ORDER BY notice_date DESC"
        query_url = self._resource_url_to_query_url(self.warn_notices_endpoint)
        _timeout = timeout if timeout is not None else DEFAULT_QUERY_TIMEOUT

        print(f"Fetching WARN notices from {start_date} to {end_date}...")
        print(f"Counties: {', '.join(counties)}")

        try:
            data = list(
                self._fetch_paginated_soda3(
                    query_url,
                    soql,
                    page_size=page_size,
                    timeout=_timeout,
                    include_system=True,
                    include_synthetic=False,
                    ordering_specifier="total",
                )
            )
        except (requests.HTTPError, requests.Timeout, requests.RequestException) as e:
            print(f"SODA 3 /query unavailable ({e!r}), falling back to SODA 2 GET")
            data = self._soda2_fallback(
                self.warn_notices_endpoint,
                {
                    "$where": where_clause,
                    "$limit": 50000,
                    "$order": "notice_date DESC",
                },
                timeout=min(_timeout, 120),
            )

        print(f"OK Found {len(data)} WARN notices")
        return data
