import pandas as pd
import phonenumbers

from email_validator import validate_email, EmailNotValidError

class ContactHelper:

    @staticmethod
    def validate_email_address(email, check_deliverability = False):
        if pd.isna(email):
            return pd.NA

        email = email.strip()

        if not email:
            return pd.NA

        try:
            validated_email = validate_email(
                email,
                check_deliverability=check_deliverability
            )

            # Return a standardized lowercase email address.
            return validated_email.normalized.lower()

        except EmailNotValidError:
            return pd.NA

    @staticmethod
    def validate_mobile_number(mobile, region):
        if pd.isna(mobile):
            return pd.NA

        mobile = mobile.strip()

        if not mobile:
            return pd.NA

        try:
            number = phonenumbers.parse(mobile, region)

            if phonenumbers.is_valid_number(number):
                # Return the number in international E.164 format.
                return phonenumbers.format_number(
                    number,
                    phonenumbers.PhoneNumberFormat.E164
                )

            return pd.NA

        except phonenumbers.NumberParseException:
            return pd.NA
