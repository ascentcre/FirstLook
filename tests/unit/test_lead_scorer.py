"""
Unit tests for LeadScorer
"""

import pytest
from datetime import datetime, timedelta
from services.lead_scorer import LeadScorer


class TestLeadScorerCalculateScore:
    """Tests for calculate_score method"""

    def test_golden_window_high_score(self, golden_window_permit):
        """Test that golden window permits get high scores"""
        score = LeadScorer.calculate_score(golden_window_permit)
        assert 60 <= score <= 85, f"Expected high score for golden window, got {score}"

    def test_overdue_permit_penalty(self, overdue_permit):
        """Test that overdue permits get penalty points"""
        score = LeadScorer.calculate_score(overdue_permit)
        # Should have penalty from time urgency
        # Retail (20) + Tenant (15) + penalties = lower score
        assert score < 50, f"Expected lower score for overdue permit, got {score}"

    def test_expansion_bonus_points(self, expansion_permit):
        """Test that expansion permits get bonus points"""
        score = LeadScorer.calculate_score(expansion_permit)
        # Expansion adds 10 points
        assert score >= 50, f"Expected high score for expansion, got {score}"

    def test_consistent_scoring_same_permit(self, sample_permit):
        """Test that scoring is consistent when called multiple times"""
        scores = [LeadScorer.calculate_score(sample_permit) for _ in range(10)]
        assert len(set(scores)) == 1, f"Inconsistent scores: {scores}"

    def test_property_type_retail_highest(self):
        """Test that Retail property type gets highest points"""
        permit = {
            "property_type": "Retail",
            "is_tenant": True,
            "outlet_number": "00001"
        }
        score = LeadScorer.calculate_score(permit)
        assert score >= 35  # Retail (20) + Tenant (15)

    def test_property_type_office(self):
        """Test Office property type scoring"""
        permit = {
            "property_type": "Office",
            "is_tenant": True,
            "outlet_number": "00001"
        }
        score = LeadScorer.calculate_score(permit)
        assert score >= 30  # Office (15) + Tenant (15)

    def test_property_type_industrial(self):
        """Test Industrial property type scoring"""
        permit = {
            "property_type": "Industrial",
            "is_tenant": True,
            "outlet_number": "00001"
        }
        score = LeadScorer.calculate_score(permit)
        assert score >= 25  # Industrial (10) + Tenant (15)

    def test_tenant_status_bonus(self):
        """Test that confirmed tenants get bonus points"""
        permit = {"is_tenant": True, "property_type": "Other"}
        score = LeadScorer.calculate_score(permit)
        assert score >= 20  # Tenant (15) + Other (5)

    def test_unknown_tenant_status_partial_points(self):
        """Test that unknown tenant status gets partial points"""
        permit = {"is_tenant": None, "property_type": "Other"}
        score = LeadScorer.calculate_score(permit)
        assert score >= 10  # Unknown tenant (5) + Other (5)

    def test_owner_occupied_no_tenant_bonus(self):
        """Test that owner-occupied gets no tenant bonus"""
        permit = {"is_tenant": False, "property_type": "Other"}
        score = LeadScorer.calculate_score(permit)
        assert score == 5  # Only Other (5), no tenant bonus

    def test_beverage_revenue_bonus(self):
        """Test that beverage revenue adds points"""
        permit = {"property_type": "Retail", "is_tenant": True}

        # High revenue (50k/month)
        score_high = LeadScorer.calculate_score(permit, beverage_revenue=50000)
        # Low revenue (5k/month)
        score_low = LeadScorer.calculate_score(permit, beverage_revenue=5000)

        assert score_high > score_low, "Higher revenue should yield higher score"
        assert score_high >= 35 + 10, "High revenue should add significant points"

    def test_home_based_bonus(self):
        """Test that home-based businesses get bonus points"""
        permit = {"is_home_based": True, "property_type": "Other", "is_tenant": None}
        score = LeadScorer.calculate_score(permit)
        assert score >= 15  # Home-based (5) + Unknown tenant (5) + Other (5)

    def test_time_urgency_very_close(self):
        """Test scoring for permits very close to opening (< 30 days)"""
        permit = {
            "outlet_first_sales_date": (datetime.now() + timedelta(days=15)).isoformat(),
            "property_type": "Retail",
            "is_tenant": True
        }
        score = LeadScorer.calculate_score(permit)
        # Should get high time urgency score (25-30 pts) + Retail (20) + Tenant (15)
        assert score >= 60, f"Expected high score for imminent opening, got {score}"

    def test_time_urgency_far_future(self):
        """Test scoring for permits far in future (> 90 days)"""
        permit = {
            "outlet_first_sales_date": (datetime.now() + timedelta(days=200)).isoformat(),
            "property_type": "Retail",
            "is_tenant": True
        }
        score = LeadScorer.calculate_score(permit)
        # Low time urgency score + Retail (20) + Tenant (15)
        assert score <= 50, f"Expected lower score for far future, got {score}"

    def test_invalid_date_format_handled(self):
        """Test that invalid date formats don't crash"""
        permit = {
            "outlet_first_sales_date": "invalid-date",
            "property_type": "Retail",
            "is_tenant": True
        }
        score = LeadScorer.calculate_score(permit)
        # Should still calculate score without time component
        assert score >= 35  # Retail (20) + Tenant (15)

    def test_missing_date_handled(self):
        """Test that missing dates are handled gracefully"""
        permit = {
            "property_type": "Retail",
            "is_tenant": True
        }
        score = LeadScorer.calculate_score(permit)
        assert score >= 35  # Retail (20) + Tenant (15)

    def test_score_never_exceeds_100(self):
        """Test that score is capped at 100"""
        permit = {
            "outlet_first_sales_date": (datetime.now() + timedelta(days=15)).isoformat(),
            "property_type": "Retail",
            "is_tenant": True,
            "is_expansion": True,
            "is_home_based": True
        }
        score = LeadScorer.calculate_score(permit, beverage_revenue=100000)
        assert score <= 100, f"Score should be capped at 100, got {score}"

    def test_score_never_below_zero(self):
        """Test that score doesn't go negative even with penalties"""
        permit = {
            "outlet_first_sales_date": (datetime.now() - timedelta(days=100)).isoformat(),
            "property_type": "Other",
            "is_tenant": False
        }
        score = LeadScorer.calculate_score(permit)
        assert score >= 0, f"Score should never be negative, got {score}"


class TestLeadScorerDetermineStatus:
    """Tests for determine_status method"""

    def test_golden_window_status(self, golden_window_permit):
        """Test Golden Window status detection"""
        status = LeadScorer.determine_status(golden_window_permit)
        assert status == "Golden Window"

    def test_golden_window_requires_tbd_address(self):
        """Test that Golden Window requires TBD address"""
        permit = {
            "outlet_first_sales_date": (datetime.now() + timedelta(days=60)).isoformat(),
            "outlet_address": "123 Main St",  # Not TBD
            "outlet_number": "00001"
        }
        status = LeadScorer.determine_status(permit)
        assert status != "Golden Window"

    def test_golden_window_variations(self):
        """Test various TBD address formats"""
        base_permit = {
            "outlet_first_sales_date": (datetime.now() + timedelta(days=60)).isoformat(),
            "outlet_number": "00001"
        }

        # Test "TBD"
        permit1 = {**base_permit, "outlet_address": "TBD"}
        assert LeadScorer.determine_status(permit1) == "Golden Window"

        # Test "tbd" (lowercase)
        permit2 = {**base_permit, "outlet_address": "tbd"}
        assert LeadScorer.determine_status(permit2) == "Golden Window"

        # Test "TO BE DETERMINED"
        permit3 = {**base_permit, "outlet_address": "TO BE DETERMINED"}
        assert LeadScorer.determine_status(permit3) == "Golden Window"

        # Test empty string
        permit4 = {**base_permit, "outlet_address": ""}
        assert LeadScorer.determine_status(permit4) == "Golden Window"

    def test_expansion_status(self, expansion_permit):
        """Test Expansion status detection"""
        status = LeadScorer.determine_status(expansion_permit)
        assert status == "Expansion"

    def test_new_entrant_status(self):
        """Test New Entrant status (outlet_number = 00001)"""
        permit = {"outlet_number": "00001"}
        status = LeadScorer.determine_status(permit)
        assert status == "New Entrant"

    def test_owner_occupied_status(self):
        """Test Owner-Occupied status"""
        permit = {"is_tenant": False, "outlet_number": "00002"}
        status = LeadScorer.determine_status(permit)
        assert status == "Owner-Occupied"

    def test_home_based_status(self):
        """Test Home-Based status"""
        permit = {"is_home_based": True, "outlet_number": "00002"}
        status = LeadScorer.determine_status(permit)
        assert status == "Home-Based"

    def test_under_review_default(self):
        """Test Under Review as default status"""
        permit = {"outlet_number": "00002"}
        status = LeadScorer.determine_status(permit)
        assert status == "Under Review"

    def test_status_priority_expansion_over_new_entrant(self):
        """Test that Expansion takes priority over New Entrant"""
        permit = {"is_expansion": True, "outlet_number": "00001"}
        status = LeadScorer.determine_status(permit)
        assert status == "Expansion"

    def test_invalid_date_doesnt_crash_status(self):
        """Test that invalid dates don't crash status determination"""
        permit = {
            "outlet_first_sales_date": "invalid-date",
            "outlet_address": "TBD",
            "outlet_number": "00001"
        }
        status = LeadScorer.determine_status(permit)
        # Should fall through to New Entrant
        assert status == "New Entrant"
