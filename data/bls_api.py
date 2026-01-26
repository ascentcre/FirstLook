"""
BLS (Bureau of Labor Statistics) API Client

Fetches employment and wage data from the U.S. Bureau of Labor Statistics.
API Documentation: https://www.bls.gov/developers/api_signature_v2.htm

Rate Limit: 500 requests per day (with registered API key)
Without key: 25 requests per day, 10 years max per query
With key: 500 requests per day, 20 years max per query, 50 series per query
"""

import requests
from typing import List, Dict, Optional
import logging
import time

from config.settings import settings
from services.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


class BLSClient:
    """
    Client for fetching employment data from BLS API

    Key BLS series for Texas counties:
    - LAUCN{FIPS}0000000003: County Unemployment Rate
    - LAUCN{FIPS}0000000004: County Unemployment Count
    - LAUCN{FIPS}0000000005: County Employment Count
    - LAUCN{FIPS}0000000006: County Labor Force

    Example: LAUCN48453000000003 = Travis County, TX Unemployment Rate
    """

    # Key BLS series for Commercial Lag Index analysis
    SERIES_CONFIG = {
        # Travis County (Austin)
        "travis_unemployment_rate": "LAUCN48453000000003",
        "travis_unemployment_count": "LAUCN48453000000004",
        "travis_employment": "LAUCN48453000000005",
        "travis_labor_force": "LAUCN48453000000006",

        # Williamson County
        "williamson_unemployment_rate": "LAUCN48491000000003",
        "williamson_employment": "LAUCN48491000000005",
        "williamson_labor_force": "LAUCN48491000000006",

        # Hays County
        "hays_unemployment_rate": "LAUCN48209000000003",
        "hays_employment": "LAUCN48209000000005",
        "hays_labor_force": "LAUCN48209000000006",
    }

    def __init__(self):
        self.api_key = settings.BLS_API_KEY
        self.base_url = "https://api.bls.gov/publicAPI/v2" if self.api_key else "https://api.bls.gov/publicAPI/v1"
        # Rate limiter: 500 req/day = ~0.006 req/sec, use conservative 450/day
        self.rate_limiter = RateLimiter(max_requests=450, time_window=86400.0)

        if not self.api_key:
            logger.warning("BLS_API_KEY not set. API requests will be severely limited (25/day).")

    def _build_payload(
        self,
        series_ids: List[str],
        start_year: int,
        end_year: int,
        **kwargs
    ) -> dict:
        """
        Build request payload for BLS API

        Args:
            series_ids: List of BLS series IDs (max 50 with API key, 25 without)
            start_year: Start year (YYYY)
            end_year: End year (YYYY)

        Returns:
            Request payload dictionary
        """
        payload = {
            "seriesid": series_ids,
            "startyear": str(start_year),
            "endyear": str(end_year)
        }

        if self.api_key:
            payload["registrationkey"] = self.api_key

        payload.update(kwargs)
        return payload

    def _make_request(self, payload: dict) -> Dict:
        """
        Make rate-limited POST request to BLS API

        Args:
            payload: Request payload

        Returns:
            JSON response as dictionary

        Raises:
            requests.RequestException: If request fails
        """
        # Wait if needed to respect rate limit
        self.rate_limiter.wait_if_needed()

        headers = {"Content-Type": "application/json"}
        response = requests.post(
            f"{self.base_url}/timeseries/data/",
            json=payload,
            headers=headers,
            timeout=60
        )
        response.raise_for_status()

        return response.json()

    def fetch_series_data(
        self,
        series_ids: List[str],
        start_year: int,
        end_year: int
    ) -> List[Dict]:
        """
        Fetch BLS series data (batch request up to 50 series with API key)

        Args:
            series_ids: List of BLS series IDs (max 50 with key, 25 without)
            start_year: Start year (YYYY)
            end_year: End year (YYYY)

        Returns:
            List of observation dictionaries with keys:
            - series_id: Series identifier
            - year: Year
            - period: Period code (M01-M12 for monthly, Q01-Q04 for quarterly)
            - periodName: Period name (e.g., "January", "February")
            - value: Observation value
            - footnotes: Any footnotes

        Example:
            [
                {
                    "series_id": "LAUCN48453000000003",
                    "year": "2024",
                    "period": "M01",
                    "periodName": "January",
                    "value": "3.5",
                    "footnotes": []
                },
                ...
            ]
        """
        # Validate series count
        max_series = 50 if self.api_key else 25
        if len(series_ids) > max_series:
            logger.warning(
                f"Request exceeds max series limit ({max_series}). "
                f"Truncating to first {max_series} series."
            )
            series_ids = series_ids[:max_series]

        try:
            payload = self._build_payload(series_ids, start_year, end_year)

            logger.info(
                f"Fetching {len(series_ids)} BLS series from {start_year} to {end_year}"
            )

            data = self._make_request(payload)

            # Check response status
            if data.get("status") != "REQUEST_SUCCEEDED":
                error_msg = data.get("message", ["Unknown error"])[0]
                logger.error(f"BLS API request failed: {error_msg}")
                return []

            # Parse series data
            all_observations = []
            for series in data.get("Results", {}).get("series", []):
                series_id = series.get("seriesID")

                for obs in series.get("data", []):
                    observation = {
                        "series_id": series_id,
                        "year": obs.get("year"),
                        "period": obs.get("period"),
                        "period_name": obs.get("periodName"),
                        "value": obs.get("value"),
                        "footnotes": obs.get("footnotes", [])
                    }
                    all_observations.append(observation)

            logger.info(f"Fetched {len(all_observations)} observations from BLS")

            return all_observations

        except requests.RequestException as e:
            logger.error(f"Error fetching BLS data: {e}")
            return []

    def fetch_county_employment(
        self,
        county_fips: str,
        start_year: int,
        end_year: int
    ) -> List[Dict]:
        """
        Fetch employment data for a specific county

        Fetches unemployment rate, employment count, and labor force.

        Args:
            county_fips: County FIPS code (e.g., "48453" for Travis County)
            start_year: Start year (YYYY)
            end_year: End year (YYYY)

        Returns:
            List of employment observations

        Example:
            client.fetch_county_employment("48453", 2020, 2024)
        """
        # Construct BLS series IDs for county
        # Format: LAUCN{FIPS}0000000{measure}
        # Measure codes: 03=Unemployment Rate, 04=Unemployment, 05=Employment, 06=Labor Force
        series_ids = [
            f"LAUCN{county_fips}0000000003",  # Unemployment Rate
            f"LAUCN{county_fips}0000000004",  # Unemployment Count
            f"LAUCN{county_fips}0000000005",  # Employment Count
            f"LAUCN{county_fips}0000000006",  # Labor Force
        ]

        logger.info(f"Fetching employment data for FIPS {county_fips}")

        return self.fetch_series_data(series_ids, start_year, end_year)

    def fetch_multiple_counties(
        self,
        county_fips_list: List[str],
        start_year: int,
        end_year: int,
        measure_code: str = "0000000003"
    ) -> List[Dict]:
        """
        Fetch employment data for multiple counties in batch

        Args:
            county_fips_list: List of county FIPS codes
            start_year: Start year (YYYY)
            end_year: End year (YYYY)
            measure_code: BLS measure code (default: 0000000003 for unemployment rate)
                          0000000003 = Unemployment Rate
                          0000000004 = Unemployment Count
                          0000000005 = Employment Count
                          0000000006 = Labor Force

        Returns:
            List of employment observations for all counties

        Example:
            client.fetch_multiple_counties(["48453", "48491", "48209"], 2020, 2024)
        """
        # Construct series IDs for all counties
        series_ids = [f"LAUCN{fips}{measure_code}" for fips in county_fips_list]

        # Batch in groups of 25 (to stay safe with rate limits)
        batch_size = 25
        all_observations = []

        for i in range(0, len(series_ids), batch_size):
            batch = series_ids[i:i + batch_size]
            logger.info(f"Fetching batch {i//batch_size + 1} ({len(batch)} series)")

            observations = self.fetch_series_data(batch, start_year, end_year)
            all_observations.extend(observations)

            # Small delay between batches to avoid bursting
            if i + batch_size < len(series_ids):
                time.sleep(1.0)

        return all_observations

    def fetch_austin_metro_employment(
        self,
        start_year: int,
        end_year: int
    ) -> List[Dict]:
        """
        Fetch employment data for Austin-Round Rock-Georgetown MSA

        Args:
            start_year: Start year (YYYY)
            end_year: End year (YYYY)

        Returns:
            List of employment observations

        Note: MSA series codes follow different format than county codes
        """
        # Austin MSA series codes (LAUMT48 prefix for Texas MSAs)
        series_ids = [
            "LAUMT483738000000003",  # Austin MSA Unemployment Rate
            "LAUMT483738000000004",  # Austin MSA Unemployment Count
            "LAUMT483738000000005",  # Austin MSA Employment Count
            "LAUMT483738000000006",  # Austin MSA Labor Force
        ]

        logger.info(f"Fetching Austin MSA employment data from {start_year} to {end_year}")

        return self.fetch_series_data(series_ids, start_year, end_year)

    def parse_period_to_month(self, period: str) -> Optional[int]:
        """
        Convert BLS period code to month number

        Args:
            period: BLS period code (e.g., "M01", "M12", "Q01")

        Returns:
            Month number (1-12) or None if not monthly

        Example:
            "M01" -> 1
            "M12" -> 12
            "Q01" -> None (quarterly data)
        """
        if period.startswith("M"):
            try:
                return int(period[1:])
            except ValueError:
                return None
        return None

    def get_latest_month_data(
        self,
        series_id: str,
        years_back: int = 2
    ) -> Optional[Dict]:
        """
        Get the most recent monthly observation for a series

        Args:
            series_id: BLS series ID
            years_back: How many years back to search (default: 2)

        Returns:
            Most recent observation dict or None

        Example:
            client.get_latest_month_data("LAUCN48453000000003")
        """
        import datetime
        current_year = datetime.datetime.now().year
        start_year = current_year - years_back

        observations = self.fetch_series_data([series_id], start_year, current_year)

        if not observations:
            return None

        # Filter to monthly data only
        monthly_obs = [
            obs for obs in observations
            if obs.get("period", "").startswith("M")
        ]

        if not monthly_obs:
            return None

        # Sort by year and period descending
        sorted_obs = sorted(
            monthly_obs,
            key=lambda x: (int(x["year"]), x["period"]),
            reverse=True
        )

        return sorted_obs[0] if sorted_obs else None
