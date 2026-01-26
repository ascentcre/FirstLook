from datetime import datetime, date
from typing import Dict, Optional
import logging

from config.naics_taxonomy import get_property_type

logger = logging.getLogger(__name__)


class LeadScorer:
    @staticmethod
    def calculate_score(
        permit: Dict,
        beverage_revenue: Optional[float] = None,
        market_heat: Optional[int] = None
    ) -> int:
        """
        Calculate lead score (0-100)
        Args:
            permit: Sales tax permit data
            beverage_revenue: Monthly beverage revenue if available
            market_heat: Market heat score (0-100) from economic signals
        Returns:
            Lead score (0-100)
        """
        score = 0

        # Time Urgency (25 pts max)
        # Golden window is 30-90 days before opening
        # Score decreases as we get further from opening date
        # Past-due permits get penalty points
        if permit.get("outlet_first_sales_date"):
            try:
                sales_date = datetime.fromisoformat(
                    permit["outlet_first_sales_date"].replace("Z", "+00:00")
                )
                # Use date() to avoid time-of-day variations in scoring
                days_until = (sales_date.date() - date.today()).days

                if days_until < 0:
                    # Overdue/past opening date - apply penalty
                    # Up to -12 points for very stale leads (45+ days overdue)
                    penalty = max(-12, days_until / 3.75)
                    score += int(penalty)
                elif days_until <= 30:
                    # Very close to opening - highest urgency (20-25 pts)
                    time_score = 25 - (days_until / 3.6)
                    score += int(time_score)
                elif days_until <= 90:
                    # Golden window - high urgency (12-20 pts)
                    time_score = 25 - (days_until / 3.6)
                    score += int(time_score)
                else:
                    # Far future - lower urgency (0-12 pts)
                    time_score = max(0, 25 - (days_until / 3.6))
                    score += int(time_score)

            except (ValueError, AttributeError, TypeError) as e:
                logger.warning(f"Invalid sales date format: {permit.get('outlet_first_sales_date')} - {e}")
                pass

        # Property Type Value (20 pts)
        property_type = permit.get("property_type") or get_property_type(permit.get("naics_code"))
        if property_type == "Retail":
            score += 20
        elif property_type in ["Office", "Medical"]:
            score += 15
        elif property_type == "Industrial":
            score += 10
        else:
            score += 5

        # Revenue Potential (15 pts) - if beverage data available
        if beverage_revenue:
            revenue_score = min(beverage_revenue / 10000, 1) * 15
            score += int(revenue_score)

        # Market Heat Score (15 pts) - economic opportunity signals
        if market_heat is not None:
            # Normalize market_heat (0-100) to 0-15 points
            market_score = (market_heat / 100) * 15
            score += int(market_score)

        # Tenant Status (15 pts)
        is_tenant = permit.get("is_tenant")
        if is_tenant is True:
            score += 15
        elif is_tenant is None:
            # Unknown, give partial points
            score += 5
        # Owner-occupied gets 0

        # Expansion Signal (10 pts)
        if permit.get("is_expansion"):
            score += 10

        # Home-Based Signal (5 pts)
        if permit.get("is_home_based"):
            score += 5

        return min(score, 100)

    @staticmethod
    def determine_status(permit: Dict) -> str:
        """
        Determine lead status category
        Args:
            permit: Sales tax permit data
        Returns:
            Status string (Golden Window, New Entrant, etc.)
        """
        # Golden Window check (30-90 days until opening, address TBD)
        if permit.get("outlet_first_sales_date"):
            try:
                sales_date = datetime.fromisoformat(
                    permit["outlet_first_sales_date"].replace("Z", "+00:00")
                )
                # Use date() for consistent day-level calculations
                days_until = (sales_date.date() - date.today()).days
                if 30 <= days_until <= 90:
                    # Check if address is TBD or missing
                    address = permit.get("outlet_address", "").strip().upper()
                    if not address or address == "TBD" or address == "TO BE DETERMINED":
                        return "Golden Window"
            except (ValueError, AttributeError, TypeError) as e:
                logger.warning(f"Invalid sales date in status determination: {permit.get('outlet_first_sales_date')} - {e}")
                pass

        # Expansion check
        if permit.get("is_expansion"):
            return "Expansion"

        # New Entrant check
        if permit.get("outlet_number") == "00001":
            return "New Entrant"

        # Owner-Occupied check
        if permit.get("is_tenant") is False:
            return "Owner-Occupied"

        # Home-Based check
        if permit.get("is_home_based"):
            return "Home-Based"

        # Default
        return "Under Review"
