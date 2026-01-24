import os
from pathlib import Path
from typing import List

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

    # Configuration
    TARGET_COUNTIES: List[str] = os.getenv("TARGET_COUNTIES", DEFAULT_TARGET_COUNTIES).split(",")
    MIN_LEAD_SCORE: int = int(os.getenv("MIN_LEAD_SCORE", "60"))

    # Texas ODP Endpoints
    SALES_TAX_ENDPOINT: str = "https://data.texas.gov/resource/jrea-zgmq.json"
    BEVERAGE_ENDPOINT: str = "https://data.texas.gov/resource/naix-2893.json"
    FRANCHISE_TAX_ENDPOINT: str = "https://data.texas.gov/resource/9cir-efmm.json"
    VETERAN_BUSINESS_ENDPOINT: str = "https://data.texas.gov/resource/2vfr-72e4.json"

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
        cls.TARGET_COUNTIES = os.getenv("TARGET_COUNTIES", DEFAULT_TARGET_COUNTIES).split(",")
        cls.MIN_LEAD_SCORE = int(os.getenv("MIN_LEAD_SCORE", "60"))


settings = Settings()
