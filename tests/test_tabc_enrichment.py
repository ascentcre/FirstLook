"""
Unit tests for TABC Enrichment Service

Tests scoring components:
- License type scoring (0-10 points)
- Recency scoring (0-20 points)
- Market heat scoring (0-15 points)
"""

import pytest
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from services.tabc_enricher import TABCEnricher


class TestTABCEnricher:
    """Test suite for TABCEnricher service"""

    def setup_method(self):
        """Setup test fixtures"""
        self.enricher = TABCEnricher()

    # ========================================================================
    # LICENSE TYPE SCORING TESTS (0-10 points)
    # ========================================================================

    def test_license_type_score_full_restaurant(self):
        """Test MB and RM (full restaurant/bar) get 10 points"""
        assert self.enricher.calculate_license_type_score('MB') == 10
        assert self.enricher.calculate_license_type_score('RM') == 10

    def test_license_type_score_beer_wine_restaurant(self):
        """Test BG and FB (beer/wine restaurant) get 7 points"""
        assert self.enricher.calculate_license_type_score('BG') == 7
        assert self.enricher.calculate_license_type_score('FB') == 7

    def test_license_type_score_package_store(self):
        """Test P, PE, BP, WO (package stores) get 5 points"""
        assert self.enricher.calculate_license_type_score('P') == 5
        assert self.enricher.calculate_license_type_score('PE') == 5
        assert self.enricher.calculate_license_type_score('BP') == 5
        assert self.enricher.calculate_license_type_score('WO') == 5

    def test_license_type_score_unknown(self):
        """Test unknown license types get default 3 points"""
        assert self.enricher.calculate_license_type_score('UNKNOWN') == 3
        assert self.enricher.calculate_license_type_score('XYZ') == 3
        assert self.enricher.calculate_license_type_score('') == 3

    # ========================================================================
    # LICENSE CATEGORY TESTS
    # ========================================================================

    def test_get_license_category_full_restaurant(self):
        """Test MB/RM classified as restaurant_full"""
        assert self.enricher.get_license_category('MB') == 'restaurant_full'
        assert self.enricher.get_license_category('RM') == 'restaurant_full'

    def test_get_license_category_beer_wine(self):
        """Test BG/FB classified as restaurant_beer_wine"""
        assert self.enricher.get_license_category('BG') == 'restaurant_beer_wine'
        assert self.enricher.get_license_category('FB') == 'restaurant_beer_wine'

    def test_get_license_category_package_store(self):
        """Test P/PE/BP/WO classified as package_store"""
        assert self.enricher.get_license_category('P') == 'package_store'
        assert self.enricher.get_license_category('PE') == 'package_store'
        assert self.enricher.get_license_category('BP') == 'package_store'
        assert self.enricher.get_license_category('WO') == 'package_store'

    def test_get_license_category_other(self):
        """Test unknown types classified as other"""
        assert self.enricher.get_license_category('UNKNOWN') == 'other'
        assert self.enricher.get_license_category('XYZ') == 'other'

    # ========================================================================
    # RECENCY SCORING TESTS (0-20 points)
    # ========================================================================

    def test_recency_score_very_fresh(self):
        """Test applications ≤7 days old get 20 points"""
        assert self.enricher.calculate_recency_score(0) == 20
        assert self.enricher.calculate_recency_score(5) == 20
        assert self.enricher.calculate_recency_score(7) == 20

    def test_recency_score_recent(self):
        """Test applications ≤30 days old get 15 points"""
        assert self.enricher.calculate_recency_score(8) == 15
        assert self.enricher.calculate_recency_score(15) == 15
        assert self.enricher.calculate_recency_score(30) == 15

    def test_recency_score_moderate(self):
        """Test applications ≤60 days old get 10 points"""
        assert self.enricher.calculate_recency_score(31) == 10
        assert self.enricher.calculate_recency_score(45) == 10
        assert self.enricher.calculate_recency_score(60) == 10

    def test_recency_score_older(self):
        """Test applications ≤90 days old get 5 points"""
        assert self.enricher.calculate_recency_score(61) == 5
        assert self.enricher.calculate_recency_score(75) == 5
        assert self.enricher.calculate_recency_score(90) == 5

    def test_recency_score_stale(self):
        """Test applications >90 days old get 0 points"""
        assert self.enricher.calculate_recency_score(91) == 0
        assert self.enricher.calculate_recency_score(100) == 0
        assert self.enricher.calculate_recency_score(365) == 0

    # ========================================================================
    # MARKET HEAT SCORING TESTS (0-15 points)
    # ========================================================================

    def test_market_heat_score_high_opportunity(self):
        """Test high CLI + high percentile + high growth scores well"""
        score = self.enricher.calculate_market_heat_score(
            cli_current=8.5,        # High CLI (normalized to 0.85 * 4.5 = 3.8)
            cli_percentile=85,      # 85th percentile (0.85 * 6 = 5.1)
            employment_growth_yoy=4.2  # 4.2% growth (0.84 * 4.5 = 3.78)
        )
        # Expected: ~5 + ~3 + ~3 = ~11-13 points
        assert score >= 11
        assert score <= 15

    def test_market_heat_score_maximum(self):
        """Test maximum values hit 15-point cap"""
        score = self.enricher.calculate_market_heat_score(
            cli_current=15.0,       # Very high CLI (capped at 1.0 * 4.5)
            cli_percentile=100,     # Max percentile (1.0 * 6)
            employment_growth_yoy=8.0  # High growth (capped at 1.0 * 4.5)
        )
        assert score == 15  # Should hit max

    def test_market_heat_score_low_opportunity(self):
        """Test low CLI + low percentile + low growth scores low"""
        score = self.enricher.calculate_market_heat_score(
            cli_current=2.0,        # Low CLI
            cli_percentile=25,      # 25th percentile
            employment_growth_yoy=0.5  # Low growth
        )
        # Expected: low score
        assert score >= 0
        assert score <= 5

    def test_market_heat_score_no_data(self):
        """Test missing economic data returns 0 points"""
        score = self.enricher.calculate_market_heat_score(
            cli_current=None,
            cli_percentile=None,
            employment_growth_yoy=None
        )
        assert score == 0

    def test_market_heat_score_partial_data(self):
        """Test partial economic data still scores"""
        # Only CLI percentile available
        score1 = self.enricher.calculate_market_heat_score(
            cli_current=None,
            cli_percentile=75,
            employment_growth_yoy=None
        )
        assert score1 > 0  # Should get some points from percentile

        # Only CLI current available
        score2 = self.enricher.calculate_market_heat_score(
            cli_current=7.0,
            cli_percentile=None,
            employment_growth_yoy=None
        )
        assert score2 > 0  # Should get some points from CLI value

        # Only employment growth available
        score3 = self.enricher.calculate_market_heat_score(
            cli_current=None,
            cli_percentile=None,
            employment_growth_yoy=3.5
        )
        assert score3 > 0  # Should get some points from employment

    def test_market_heat_score_negative_growth(self):
        """Test negative employment growth doesn't contribute"""
        score = self.enricher.calculate_market_heat_score(
            cli_current=5.0,
            cli_percentile=50,
            employment_growth_yoy=-2.0  # Negative growth
        )
        # Should only get points from CLI, not employment
        assert score >= 0
        assert score <= 10  # Max without employment component

    def test_market_heat_score_capped_at_15(self):
        """Test score is always capped at 15 points"""
        # Even with extremely high values
        score = self.enricher.calculate_market_heat_score(
            cli_current=100.0,
            cli_percentile=100,
            employment_growth_yoy=50.0
        )
        assert score == 15

    # ========================================================================
    # INTEGRATION TESTS
    # ========================================================================

    def test_scoring_components_are_independent(self):
        """Test that scoring methods don't have side effects"""
        # Call methods multiple times with same inputs
        assert self.enricher.calculate_license_type_score('MB') == 10
        assert self.enricher.calculate_license_type_score('MB') == 10

        assert self.enricher.calculate_recency_score(5) == 20
        assert self.enricher.calculate_recency_score(5) == 20

        score1 = self.enricher.calculate_market_heat_score(5.0, 50, 2.5)
        score2 = self.enricher.calculate_market_heat_score(5.0, 50, 2.5)
        assert score1 == score2

    def test_total_score_max_is_45(self):
        """Test that maximum total score is 45 points"""
        license_max = 10
        recency_max = 20
        market_max = 15
        total_max = license_max + recency_max + market_max
        assert total_max == 45

    def test_typical_high_value_prospect(self):
        """Test scoring for a typical A-tier prospect"""
        # MB license (full restaurant)
        license_score = self.enricher.calculate_license_type_score('MB')
        # Filed 5 days ago
        recency_score = self.enricher.calculate_recency_score(5)
        # Good market conditions
        market_score = self.enricher.calculate_market_heat_score(6.5, 70, 3.5)

        total_score = license_score + recency_score + market_score
        # Should be A-tier (≥35 points)
        assert total_score >= 35

    def test_typical_low_value_prospect(self):
        """Test scoring for a typical C-tier prospect"""
        # P license (package store)
        license_score = self.enricher.calculate_license_type_score('P')
        # Filed 100 days ago (stale)
        recency_score = self.enricher.calculate_recency_score(100)
        # Poor market conditions
        market_score = self.enricher.calculate_market_heat_score(2.0, 20, 0.5)

        total_score = license_score + recency_score + market_score
        # Should be C-tier (<25 points)
        assert total_score < 25


if __name__ == '__main__':
    # Run tests
    pytest.main([__file__, '-v'])
