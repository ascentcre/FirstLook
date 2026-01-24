"""
Unit tests for DataValidator
"""

import pytest
from services.data_validator import DataValidator


class TestValidateSalesTaxPermit:
    """Tests for validate_sales_tax_permit"""

    def test_valid_permit(self, sample_permit):
        """Test that valid permit passes validation"""
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is True
        assert error is None

    def test_missing_taxpayer_number(self, sample_permit):
        """Test that missing taxpayer_number fails validation"""
        del sample_permit["taxpayer_number"]
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is False
        assert "taxpayer_number" in error

    def test_missing_outlet_number(self, sample_permit):
        """Test that missing outlet_number fails validation"""
        del sample_permit["outlet_number"]
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is False
        assert "outlet_number" in error

    def test_missing_taxpayer_name(self, sample_permit):
        """Test that missing taxpayer_name fails validation"""
        del sample_permit["taxpayer_name"]
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is False
        assert "taxpayer_name" in error

    def test_invalid_taxpayer_number_format(self, sample_permit):
        """Test that invalid taxpayer_number format fails"""
        sample_permit["taxpayer_number"] = "12345"  # Too short
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is False
        assert "taxpayer_number" in error

    def test_taxpayer_number_non_numeric(self, sample_permit):
        """Test that non-numeric taxpayer_number fails"""
        sample_permit["taxpayer_number"] = "ABC12345678"
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is False
        assert "taxpayer_number" in error

    def test_invalid_outlet_number_format(self, sample_permit):
        """Test that invalid outlet_number format fails"""
        sample_permit["outlet_number"] = "123"  # Too short
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is False
        assert "outlet_number" in error

    def test_invalid_naics_code(self, sample_permit):
        """Test that invalid NAICS code format fails"""
        sample_permit["naics_code"] = "ABC"  # Non-numeric
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is False
        assert "NAICS" in error

    def test_naics_code_optional(self, sample_permit):
        """Test that NAICS code can be None"""
        sample_permit["naics_code"] = None
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        assert is_valid is True

    def test_invalid_zip_code_warns_but_passes(self, sample_permit):
        """Test that invalid ZIP code warns but doesn't fail validation"""
        sample_permit["outlet_zip"] = "123"  # Invalid format
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        # Should pass validation but log warning
        assert is_valid is True

    def test_valid_zip_formats(self, sample_permit):
        """Test various valid ZIP code formats"""
        # 5 digit
        sample_permit["outlet_zip"] = "78701"
        assert DataValidator.validate_sales_tax_permit(sample_permit)[0] is True

        # 5+4 format
        sample_permit["outlet_zip"] = "78701-1234"
        assert DataValidator.validate_sales_tax_permit(sample_permit)[0] is True

    def test_date_validation_warns_but_passes(self, sample_permit):
        """Test that invalid dates warn but don't fail"""
        sample_permit["outlet_first_sales_date"] = "invalid-date"
        is_valid, error = DataValidator.validate_sales_tax_permit(sample_permit)
        # Should pass validation but log warning
        assert is_valid is True


class TestValidateBeverageReceipt:
    """Tests for validate_beverage_receipt"""

    def test_valid_receipt(self, sample_beverage_receipt):
        """Test that valid receipt passes validation"""
        is_valid, error = DataValidator.validate_beverage_receipt(sample_beverage_receipt)
        assert is_valid is True
        assert error is None

    def test_missing_taxpayer_number(self, sample_beverage_receipt):
        """Test that missing taxpayer_number fails"""
        del sample_beverage_receipt["taxpayer_number"]
        is_valid, error = DataValidator.validate_beverage_receipt(sample_beverage_receipt)
        assert is_valid is False
        assert "taxpayer_number" in error

    def test_missing_obligation_end_date(self, sample_beverage_receipt):
        """Test that missing obligation_end_date fails"""
        del sample_beverage_receipt["obligation_end_date"]
        is_valid, error = DataValidator.validate_beverage_receipt(sample_beverage_receipt)
        assert is_valid is False
        assert "obligation_end_date" in error

    def test_invalid_taxpayer_number(self, sample_beverage_receipt):
        """Test that invalid taxpayer_number fails"""
        sample_beverage_receipt["taxpayer_number"] = "INVALID"
        is_valid, error = DataValidator.validate_beverage_receipt(sample_beverage_receipt)
        assert is_valid is False
        assert "taxpayer_number" in error

    def test_invalid_date_format(self, sample_beverage_receipt):
        """Test that invalid date format fails"""
        sample_beverage_receipt["obligation_end_date"] = "invalid-date"
        is_valid, error = DataValidator.validate_beverage_receipt(sample_beverage_receipt)
        assert is_valid is False
        assert "date" in error.lower()

    def test_negative_amounts_warn(self, sample_beverage_receipt):
        """Test that negative amounts generate warnings but pass"""
        sample_beverage_receipt["total_receipts"] = "-1000"
        is_valid, error = DataValidator.validate_beverage_receipt(sample_beverage_receipt)
        # Should pass but log warning
        assert is_valid is True

    def test_non_numeric_amounts_warn(self, sample_beverage_receipt):
        """Test that non-numeric amounts generate warnings but pass"""
        sample_beverage_receipt["liquor_receipts"] = "ABC"
        is_valid, error = DataValidator.validate_beverage_receipt(sample_beverage_receipt)
        # Should pass but log warning
        assert is_valid is True


class TestValidateBatch:
    """Tests for validate_batch function"""

    def test_all_valid_records(self, sample_permit):
        """Test batch with all valid records"""
        permits = [sample_permit.copy() for _ in range(5)]
        valid, invalid = DataValidator.validate_batch(
            permits,
            DataValidator.validate_sales_tax_permit
        )
        assert len(valid) == 5
        assert len(invalid) == 0

    def test_all_invalid_records(self, invalid_permit):
        """Test batch with all invalid records"""
        permits = [invalid_permit.copy() for _ in range(3)]
        valid, invalid = DataValidator.validate_batch(
            permits,
            DataValidator.validate_sales_tax_permit
        )
        assert len(valid) == 0
        assert len(invalid) == 3

    def test_mixed_valid_invalid(self, sample_permit, invalid_permit):
        """Test batch with mix of valid and invalid records"""
        permits = [
            sample_permit.copy(),
            invalid_permit.copy(),
            sample_permit.copy(),
            invalid_permit.copy(),
        ]
        valid, invalid = DataValidator.validate_batch(
            permits,
            DataValidator.validate_sales_tax_permit
        )
        assert len(valid) == 2
        assert len(invalid) == 2

    def test_empty_batch(self):
        """Test empty batch"""
        valid, invalid = DataValidator.validate_batch(
            [],
            DataValidator.validate_sales_tax_permit
        )
        assert len(valid) == 0
        assert len(invalid) == 0

    def test_invalid_records_include_error_messages(self, invalid_permit):
        """Test that invalid records include error messages"""
        permits = [invalid_permit]
        valid, invalid = DataValidator.validate_batch(
            permits,
            DataValidator.validate_sales_tax_permit
        )
        assert len(invalid) == 1
        record, error = invalid[0]
        assert error is not None
        assert isinstance(error, str)
        assert len(error) > 0


class TestDateValidation:
    """Tests for _validate_date internal method"""

    def test_iso_format_with_timezone(self):
        """Test ISO format with timezone"""
        is_valid, error = DataValidator._validate_date(
            "2024-01-15T10:30:00Z",
            "test_date"
        )
        assert is_valid is True
        assert error is None

    def test_iso_format_without_timezone(self):
        """Test ISO format without timezone"""
        is_valid, error = DataValidator._validate_date(
            "2024-01-15T10:30:00",
            "test_date"
        )
        assert is_valid is True

    def test_yyyy_mm_dd_format(self):
        """Test YYYY-MM-DD format"""
        is_valid, error = DataValidator._validate_date(
            "2024-01-15",
            "test_date"
        )
        assert is_valid is True

    def test_yyyymmdd_format(self):
        """Test YYYYMMDD format (for beverage receipts)"""
        is_valid, error = DataValidator._validate_date(
            "20240115",
            "test_date"
        )
        assert is_valid is True

    def test_invalid_date_format(self):
        """Test invalid date format"""
        is_valid, error = DataValidator._validate_date(
            "01/15/2024",
            "test_date"
        )
        assert is_valid is False
        assert "test_date" in error

    def test_empty_date(self):
        """Test empty date string"""
        is_valid, error = DataValidator._validate_date("", "test_date")
        assert is_valid is True
        assert error is None

    def test_none_date(self):
        """Test None date"""
        is_valid, error = DataValidator._validate_date(None, "test_date")
        assert is_valid is True
        assert error is None
