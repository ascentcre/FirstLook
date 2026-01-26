import os
from pathlib import Path
from typing import List, Dict

from dotenv import load_dotenv

# Load .env file from project root
project_root = Path(__file__).parent.parent
env_path = project_root / ".env"
load_dotenv(dotenv_path=env_path, override=True)

# Default counties - matches COUNTY_NAME_TO_CODE in data/texas_odp.py
# All counties available in the county mapping
DEFAULT_TARGET_COUNTIES = "BASTROP,BELL,BLANCO,BRAZOS,BURNET,CALDWELL,COMAL,CORYELL,ELLIS,FALLS,GUADALUPE,HAYS,JOHNSON,LEE,LIMESTONE,LLANO,MCLENNAN,MILAM,TRAVIS,WILLIAMSON"


class Settings:
    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")

    # External APIs
    TEXAS_OPEN_DATA_TOKEN: str = os.getenv("TEXAS_OPEN_DATA_TOKEN", "")
    HUBSPOT_ACCESS_TOKEN: str = os.getenv("HUBSPOT_ACCESS_TOKEN", "")
    GOOGLE_GEOCODE_API_KEY: str = os.getenv("GOOGLE_GEOCODE_API_KEY", "")
    GOOGLE_MAPS_API_KEY: str = os.getenv("GOOGLE_GEOCODE_API_KEY", "")  # Alias for backward compatibility

    # Economic Data APIs
    CENSUS_API_KEY: str = os.getenv("CENSUS_API_KEY", "")
    FRED_API_KEY: str = os.getenv("FRED_API_KEY", "")
    BLS_API_KEY: str = os.getenv("BLS_API_KEY", "")

    # Configuration
    TARGET_COUNTIES: List[str] = os.getenv("TARGET_COUNTIES", DEFAULT_TARGET_COUNTIES).split(",")
    MIN_LEAD_SCORE: int = int(os.getenv("MIN_LEAD_SCORE", "60"))

    # Economic Data Configuration
    ECONOMIC_DATA_LOOKBACK_MONTHS: int = int(os.getenv("ECONOMIC_DATA_LOOKBACK_MONTHS", "24"))
    CLI_HIGH_THRESHOLD: float = float(os.getenv("CLI_HIGH_THRESHOLD", "5.0"))  # High opportunity if CLI > 5.0

    # County FIPS mapping (Texas counties - matches COUNTY_NAME_TO_CODE in data/texas_odp.py)
    COUNTY_FIPS_MAP: Dict[str, str] = {
        "TRAVIS": "48453",
        "WILLIAMSON": "48491",
        "HAYS": "48209",
        "BASTROP": "48021",
        "CALDWELL": "48055",
        "BURNET": "48027",
        "BELL": "48014",
        "CORYELL": "48050",
        "MCLENNAN": "48161",
        "LLANO": "48150",
        "BLANCO": "48016",
        "COMAL": "48046",
        "GUADALUPE": "48094",
        "LEE": "48144",
        "BRAZOS": "48021",
        "FALLS": "48073",
        "LIMESTONE": "48081",
        "ELLIS": "48070",
        "JOHNSON": "48126",
        "MILAM": "48166",
    }

    # Texas ODP Endpoints
    SALES_TAX_ENDPOINT: str = "https://data.texas.gov/resource/jrea-zgmq.json"
    BEVERAGE_ENDPOINT: str = "https://data.texas.gov/resource/naix-2893.json"
    FRANCHISE_TAX_ENDPOINT: str = "https://data.texas.gov/resource/9cir-efmm.json"
    VETERAN_BUSINESS_ENDPOINT: str = "https://data.texas.gov/resource/2vfr-72e4.json"
    TDLR_LICENSES_ENDPOINT: str = "https://data.texas.gov/resource/7358-krk7.json"
    TABC_PENDING_ENDPOINT: str = "https://data.texas.gov/resource/mxm5-tdpj.json"
    WARN_NOTICES_ENDPOINT: str = "https://data.texas.gov/resource/8w53-c4f6.json"

    # Economic Data Endpoints
    CENSUS_BPS_ENDPOINT: str = "https://api.census.gov/data/timeseries/bps"
    FRED_ENDPOINT: str = "https://api.stlouisfed.org/fred"
    BLS_ENDPOINT: str = "https://api.bls.gov/publicAPI/v2"

    # HubSpot API
    HUBSPOT_API_BASE: str = "https://api.hubapi.com"

    @classmethod
    def validate(cls) -> bool:
        """Validate required settings"""
        if not cls.DATABASE_URL:
            raise ValueError(
                "DATABASE_URL is required but not set.\n"
                f"Please check your .env file at: {env_path}\n"
                "Expected format: DATABASE_URL=postgresql://user:password@host:port/database"
            )
        if not cls.TARGET_COUNTIES:
            raise ValueError("TARGET_COUNTIES is required")
        return True
    
    @classmethod
    def reload(cls):
        """Reload settings from .env file"""
        load_dotenv(dotenv_path=env_path, override=True)
        # Update class attributes
        cls.DATABASE_URL = os.getenv("DATABASE_URL", "")
        cls.TEXAS_OPEN_DATA_TOKEN = os.getenv("TEXAS_OPEN_DATA_TOKEN", "")
        cls.HUBSPOT_ACCESS_TOKEN = os.getenv("HUBSPOT_ACCESS_TOKEN", "")
        cls.GOOGLE_GEOCODE_API_KEY = os.getenv("GOOGLE_GEOCODE_API_KEY", "")
        cls.GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_GEOCODE_API_KEY", "")  # Alias

        # Economic Data APIs
        cls.CENSUS_API_KEY = os.getenv("CENSUS_API_KEY", "")
        cls.FRED_API_KEY = os.getenv("FRED_API_KEY", "")
        cls.BLS_API_KEY = os.getenv("BLS_API_KEY", "")

        cls.TARGET_COUNTIES = os.getenv("TARGET_COUNTIES", DEFAULT_TARGET_COUNTIES).split(",")
        cls.MIN_LEAD_SCORE = int(os.getenv("MIN_LEAD_SCORE", "60"))
        cls.ECONOMIC_DATA_LOOKBACK_MONTHS = int(os.getenv("ECONOMIC_DATA_LOOKBACK_MONTHS", "24"))
        cls.CLI_HIGH_THRESHOLD = float(os.getenv("CLI_HIGH_THRESHOLD", "5.0"))


settings = Settings()
