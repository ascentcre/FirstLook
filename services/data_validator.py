"""
Data validation module for FirstLook
Validates data from Texas Open Data Portal before database insertion
"""

import re
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)


class DataValidator:
    """Validates permit and receipt data before insertion"""

    # Texas taxpayer number format: 11 digits
    TAXPAYER_NUMBER_PATTERN = re.compile(r'^\d{11}$')

    # NAICS code format: 2-6 digits
    NAICS_CODE_PATTERN = re.compile(r'^\d{2,6}$')

    # ZIP code format: 5 digits or 5+4 format
    ZIP_CODE_PATTERN = re.compile(r'^\d{5}(-\d{4})?$')

    @staticmethod
    def validate_sales_tax_permit(permit: Dict) -> Tuple[bool, Optional[str]]:
        """
        Validate sales tax permit data

        Args:
            permit: Sales tax permit dictionary from Texas ODP

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check required fields
        required_fields = ['taxpayer_number', 'outlet_number', 'taxpayer_name']
        missing_fields = [field for field in required_fields if not permit.get(field)]
        if missing_fields:
            return False, f"Missing required fields: {', '.join(missing_fields)}"

        # Validate taxpayer_number format
        taxpayer_number = str(permit.get('taxpayer_number', ''))
        if not DataValidator.TAXPAYER_NUMBER_PATTERN.match(taxpayer_number):
            return False, f"Invalid taxpayer_number format: {taxpayer_number} (expected 11 digits)"

        # Validate outlet_number (should be 1-5 digits, will be zero-padded later)
        outlet_number = str(permit.get('outlet_number', ''))
        if not outlet_number.isdigit() or len(outlet_number) > 5:
            return False, f"Invalid outlet_number format: {outlet_number} (expected 1-5 digits)"

        # Validate NAICS code if present
        naics_code = permit.get('naics_code')
        if naics_code is not None:
            naics_str = str(naics_code)
            if naics_str and not DataValidator.NAICS_CODE_PATTERN.match(naics_str):
                return False, f"Invalid NAICS code format: {naics_str}"

        # Validate ZIP code if present
        outlet_zip = permit.get('outlet_zip')
        if outlet_zip:
            outlet_zip_str = str(outlet_zip)
            if not DataValidator.ZIP_CODE_PATTERN.match(outlet_zip_str):
                logger.warning(f"Invalid ZIP code format for {taxpayer_number}: {outlet_zip_str}")
                # Don't fail validation, just warn

        # Validate dates if present
        date_fields = ['outlet_first_sales_date', 'permit_issue_date']
        for field in date_fields:
            date_value = permit.get(field)
            if date_value:
                valid, error = DataValidator._validate_date(date_value, field)
                if not valid:
                    logger.warning(f"{error} for permit {taxpayer_number}")
                    # Don't fail validation for date issues, just warn

        return True, None

    @staticmethod
    def validate_beverage_receipt(receipt: Dict) -> Tuple[bool, Optional[str]]:
        """
        Validate mixed beverage receipt data

        Args:
            receipt: Beverage receipt dictionary from Texas ODP

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check required fields
        required_fields = ['taxpayer_number', 'obligation_end_date']
        missing_fields = [field for field in required_fields if not receipt.get(field)]
        if missing_fields:
            return False, f"Missing required fields: {', '.join(missing_fields)}"

        # Validate taxpayer_number format
        taxpayer_number = str(receipt.get('taxpayer_number', ''))
        if not DataValidator.TAXPAYER_NUMBER_PATTERN.match(taxpayer_number):
            return False, f"Invalid taxpayer_number format: {taxpayer_number}"

        # Validate obligation_end_date
        obligation_date = receipt.get('obligation_end_date')
        if not obligation_date:
            return False, "Missing obligation_end_date"

        valid, error = DataValidator._validate_date(obligation_date, 'obligation_end_date')
        if not valid:
            return False, error

        # Validate receipt amounts (should be numeric and non-negative)
        amount_fields = ['total_receipts', 'liquor_receipts', 'wine_receipts', 'beer_receipts']
        for field in amount_fields:
            amount = receipt.get(field)
            if amount is not None:
                try:
                    amount_float = float(amount)
                    if amount_float < 0:
                        logger.warning(f"Negative amount for {field}: {amount_float} (taxpayer: {taxpayer_number})")
                except (ValueError, TypeError):
                    logger.warning(f"Invalid amount format for {field}: {amount} (taxpayer: {taxpayer_number})")

        return True, None

    @staticmethod
    def _validate_date(date_value: str, field_name: str) -> Tuple[bool, Optional[str]]:
        """
        Validate date format

        Args:
            date_value: Date string to validate
            field_name: Name of the field (for error messages)

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not date_value:
            return True, None

        try:
            # Try ISO format with timezone
            datetime.fromisoformat(date_value.replace("Z", "+00:00"))
            return True, None
        except (ValueError, AttributeError):
            pass

        try:
            # Try YYYY-MM-DD format
            datetime.strptime(date_value, "%Y-%m-%d")
            return True, None
        except (ValueError, AttributeError):
            pass

        try:
            # Try YYYYMMDD format (for beverage receipts)
            if len(date_value) == 8 and date_value.isdigit():
                datetime.strptime(date_value, "%Y%m%d")
                return True, None
        except (ValueError, AttributeError):
            pass

        return False, f"Invalid date format for {field_name}: {date_value}"

    @staticmethod
    def validate_batch(
        data: List[Dict],
        validator_func
    ) -> Tuple[List[Dict], List[Tuple[Dict, str]]]:
        """
        Validate a batch of records

        Args:
            data: List of records to validate
            validator_func: Validation function (validate_sales_tax_permit or validate_beverage_receipt)

        Returns:
            Tuple of (valid_records, invalid_records_with_errors)
        """
        valid_records = []
        invalid_records = []

        for record in data:
            is_valid, error = validator_func(record)
            if is_valid:
                valid_records.append(record)
            else:
                invalid_records.append((record, error))
                logger.warning(f"Validation failed: {error}")

        if invalid_records:
            logger.warning(
                f"Validation summary: {len(valid_records)} valid, "
                f"{len(invalid_records)} invalid out of {len(data)} total records"
            )

        return valid_records, invalid_records
