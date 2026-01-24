NAICS_TAXONOMY = {
    # Retail & Hospitality
    "722511": {
        "title": "Full-Service Restaurants",
        "property_type": "Retail",
        "typical_sqft_min": 4000,
        "typical_sqft_max": 8000,
        "avg_sales_psf": 500.00,
        "avg_occupancy_cost_pct": 8.5,
    },
    "722513": {
        "title": "Limited-Service Restaurants",
        "property_type": "Retail",
        "typical_sqft_min": 1500,
        "typical_sqft_max": 3000,
        "avg_sales_psf": 700.00,
        "avg_occupancy_cost_pct": 7.5,
    },
    "722515": {
        "title": "Snack and Beverage Bars",
        "property_type": "Retail",
        "typical_sqft_min": 800,
        "typical_sqft_max": 1500,
        "avg_sales_psf": 600.00,
        "avg_occupancy_cost_pct": 9.0,
    },
    "722410": {
        "title": "Drinking Places",
        "property_type": "Retail",
        "typical_sqft_min": 2000,
        "typical_sqft_max": 5000,
        "avg_sales_psf": 400.00,
        "avg_occupancy_cost_pct": 10.0,
    },
    "445110": {
        "title": "Supermarkets",
        "property_type": "Retail",
        "typical_sqft_min": 40000,
        "typical_sqft_max": 70000,
        "avg_sales_psf": 600.00,
        "avg_occupancy_cost_pct": 2.5,
    },
    "448140": {
        "title": "Family Clothing Stores",
        "property_type": "Retail",
        "typical_sqft_min": 5000,
        "typical_sqft_max": 12000,
        "avg_sales_psf": 300.00,
        "avg_occupancy_cost_pct": 12.0,
    },
    "812112": {
        "title": "Beauty Salons",
        "property_type": "Retail",
        "typical_sqft_min": 1000,
        "typical_sqft_max": 2000,
        "avg_sales_psf": 250.00,
        "avg_occupancy_cost_pct": 8.0,
    },

    # Office & Professional
    "541110": {
        "title": "Offices of Lawyers",
        "property_type": "Office",
        "typical_sqft_min": 1000,
        "typical_sqft_max": 5000,
        "avg_occupancy_cost_pct": 12.0,
    },
    "541211": {
        "title": "Offices of CPAs",
        "property_type": "Office",
        "typical_sqft_min": 2000,
        "typical_sqft_max": 8000,
        "avg_occupancy_cost_pct": 10.0,
    },
    "541511": {
        "title": "Custom Computer Programming",
        "property_type": "Office",
        "typical_sqft_min": 3000,
        "typical_sqft_max": 15000,
        "avg_occupancy_cost_pct": 8.0,
    },
    "541512": {
        "title": "Computer Systems Design",
        "property_type": "Office",
        "typical_sqft_min": 3000,
        "typical_sqft_max": 15000,
        "avg_occupancy_cost_pct": 8.0,
    },

    # Medical
    "621111": {
        "title": "Offices of Physicians",
        "property_type": "Medical",
        "typical_sqft_min": 2500,
        "typical_sqft_max": 10000,
        "avg_occupancy_cost_pct": 15.0,
    },
    "621210": {
        "title": "Offices of Dentists",
        "property_type": "Medical",
        "typical_sqft_min": 1500,
        "typical_sqft_max": 4000,
        "avg_occupancy_cost_pct": 12.0,
    },

    # Industrial
    "493110": {
        "title": "General Warehousing",
        "property_type": "Industrial",
        "typical_sqft_min": 10000,
        "typical_sqft_max": 200000,
        "avg_occupancy_cost_pct": 4.5,
    },
    "493120": {
        "title": "Refrigerated Warehousing",
        "property_type": "Industrial",
        "typical_sqft_min": 15000,
        "typical_sqft_max": 100000,
        "avg_occupancy_cost_pct": 6.0,
    },
    "332312": {
        "title": "Fabricated Metal Manufacturing",
        "property_type": "Industrial",
        "typical_sqft_min": 15000,
        "typical_sqft_max": 50000,
        "avg_occupancy_cost_pct": 5.0,
    },
}

# Relevant NAICS prefixes for filtering
RELEVANT_NAICS_PREFIXES = [
    "722",  # Food services
    "445",  # Grocery
    "448",  # Clothing
    "453",  # Misc retail
    "812",  # Personal services
    "541",  # Professional services
    "621",  # Medical
    "493",  # Warehousing
    "423",  # Wholesalers
    "332",  # Manufacturing
]

# Excluded NAICS (not CRE opportunities)
EXCLUDED_NAICS = [
    "454110",  # E-commerce only
    "812990",  # Home-based services
    "624",  # Social assistance (prefix)
]


def get_property_type(naics_code: str) -> str:
    """Get property type for a NAICS code"""
    if not naics_code:
        return None

    # Check exact match
    if naics_code in NAICS_TAXONOMY:
        return NAICS_TAXONOMY[naics_code]["property_type"]

    # Check prefix match
    if (
        naics_code.startswith("722")
        or naics_code.startswith("445")
        or naics_code.startswith("448")
        or naics_code.startswith("453")
        or naics_code.startswith("812")
    ):
        return "Retail"
    if naics_code.startswith("541"):
        return "Office"
    if naics_code.startswith("621"):
        return "Medical"
    if naics_code.startswith("493") or naics_code.startswith("423") or naics_code.startswith("332"):
        return "Industrial"

    return None


def is_relevant_naics(naics_code: str) -> bool:
    """Check if NAICS code is relevant for CRE"""
    if not naics_code:
        return False

    # Check if excluded
    for excluded in EXCLUDED_NAICS:
        if naics_code.startswith(excluded):
            return False

    # Check if relevant
    for prefix in RELEVANT_NAICS_PREFIXES:
        if naics_code.startswith(prefix):
            return True

    return False
