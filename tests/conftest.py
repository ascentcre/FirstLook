"""
Pytest configuration and shared fixtures
"""

import pytest
from datetime import datetime, timedelta


@pytest.fixture
def sample_permit():
    """Sample sales tax permit for testing"""
    return {
        "taxpayer_number": "12345678901",
        "outlet_number": "00001",
        "taxpayer_name": "Test Business Inc",
        "outlet_address": "123 Main St",
        "outlet_city": "Austin",
        "outlet_zip": "78701",
        "outlet_county": "TRAVIS",
        "inside_city_limits": "Y",
        "outlet_first_sales_date": (datetime.now() + timedelta(days=45)).isoformat(),
        "permit_issue_date": datetime.now().isoformat(),
        "naics_code": "722511",
        "naics_description": "Full-Service Restaurants",
        "property_type": "Retail",
        "is_tenant": True,
        "is_expansion": False,
        "is_home_based": False,
    }


@pytest.fixture
def golden_window_permit():
    """Permit in golden window (30-90 days, address TBD)"""
    return {
        "taxpayer_number": "12345678901",
        "outlet_number": "00001",
        "taxpayer_name": "Golden Window Business",
        "outlet_address": "TBD",
        "outlet_city": "Austin",
        "outlet_zip": "78701",
        "outlet_county": "TRAVIS",
        "inside_city_limits": "Y",
        "outlet_first_sales_date": (datetime.now() + timedelta(days=60)).isoformat(),
        "permit_issue_date": datetime.now().isoformat(),
        "naics_code": "722511",
        "property_type": "Retail",
        "is_tenant": True,
        "is_expansion": False,
        "is_home_based": False,
    }


@pytest.fixture
def overdue_permit():
    """Permit past opening date (overdue)"""
    return {
        "taxpayer_number": "12345678901",
        "outlet_number": "00001",
        "taxpayer_name": "Overdue Business",
        "outlet_address": "456 Elm St",
        "outlet_city": "Austin",
        "outlet_zip": "78701",
        "outlet_county": "TRAVIS",
        "inside_city_limits": "Y",
        "outlet_first_sales_date": (datetime.now() - timedelta(days=30)).isoformat(),
        "permit_issue_date": (datetime.now() - timedelta(days=60)).isoformat(),
        "naics_code": "722511",
        "property_type": "Retail",
        "is_tenant": True,
        "is_expansion": False,
        "is_home_based": False,
    }


@pytest.fixture
def expansion_permit():
    """Multi-unit operator expansion"""
    return {
        "taxpayer_number": "12345678901",
        "outlet_number": "00003",
        "taxpayer_name": "Expansion Business",
        "outlet_address": "789 Oak Ave",
        "outlet_city": "Austin",
        "outlet_zip": "78701",
        "outlet_county": "TRAVIS",
        "inside_city_limits": "Y",
        "outlet_first_sales_date": (datetime.now() + timedelta(days=45)).isoformat(),
        "permit_issue_date": datetime.now().isoformat(),
        "naics_code": "722511",
        "property_type": "Retail",
        "is_tenant": True,
        "is_expansion": True,
        "is_home_based": False,
    }


@pytest.fixture
def sample_beverage_receipt():
    """Sample beverage receipt for testing"""
    return {
        "taxpayer_number": "12345678901",
        "location_name": "Test Restaurant",
        "location_address": "123 Main St",
        "location_city": "Austin",
        "location_zip": "78701",
        "obligation_end_date": "2024-01-31",
        "total_receipts": "50000.00",
        "liquor_receipts": "15000.00",
        "wine_receipts": "10000.00",
        "beer_receipts": "25000.00",
        "tabc_permit_number": "MB123456",
    }


@pytest.fixture
def invalid_permit():
    """Invalid permit missing required fields"""
    return {
        "taxpayer_name": "Invalid Business",
        # Missing taxpayer_number, outlet_number
    }
