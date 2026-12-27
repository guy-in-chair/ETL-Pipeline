import pandas as pd
import pytest

from pandas.testing import assert_frame_equal

from Domain.columns import ValidationColumns
from ETL.transformation import Transformation


# ============================================================
# TEST FIXTURES
# ============================================================

class DummyLogger:
    """A lightweight logger for unit tests."""

    def log_data(self, message):
        pass


@pytest.fixture
def transformation():

    config = {
        "templates": {
            "1": (
                "Dear <SALUTATION>, your <DESCRIPTION> payment "
                "of <PAYMENT AMOUNT> is due on <DUE DATE>."
            ),
            "2": (
                "Dear <SALUTATION>, your <DESCRIPTION> payment "
                "of <PAYMENT AMOUNT> is due tomorrow."
            ),
            "3": (
                "Dear <SALUTATION>, your <DESCRIPTION> payment "
                "of <PAYMENT AMOUNT> was due on <DUE DATE>."
            )
        }
    }

    return Transformation(
        config=config,
        logger=DummyLogger()
    )


@pytest.fixture
def valid_record():

    return {
        "AccountNumber": "100001",
        "LoanId": "200001",
        "ApplicationId": "300001",
        "MainName": "John Smith",
        "CoBorrowerName": "Jane Smith",
        "LoanDescription": "Personal Loan",
        "PaymentAmount": 1250.50,
        "OpenDate": pd.Timestamp("2025-01-01"),
        "DueDate": pd.Timestamp("2026-12-25"),
        "TemplateId": "1",
        "MethodOfContact": "Email",
        "TextOptStatus": "1",
        "Email": "john@example.com",
        "Mobile": "+919876543210"
    }


# ============================================================
# REMINDER GENERATION TESTS
# ============================================================

@pytest.mark.parametrize(
    "template_id, expected_text",
    [
        ("1", "is due on 25/12/2026."),
        ("2", "is due tomorrow."),
        ("3", "was due on 25/12/2026.")
    ]
)
def test_reminder_generation_for_each_template(
    transformation,
    template_id,
    expected_text
):

    reminder = transformation._phrase_reminder_body(
        main="John Smith",
        co_borrower="Jane Smith",
        description="Personal Loan",
        due_date=pd.Timestamp("2026-12-25"),
        payment_amount=1250.50,
        template_id=template_id
    )

    assert reminder is not None
    assert "John Smith, Jane Smith" in reminder
    assert "1250.50" in reminder
    assert expected_text in reminder


def test_reminder_with_only_main_name(transformation):

    reminder = transformation._phrase_reminder_body(
        main="John Smith",
        co_borrower=pd.NA,
        description="Personal Loan",
        due_date=pd.Timestamp("2026-12-25"),
        payment_amount=1250.50,
        template_id="1"
    )

    assert reminder is not None
    assert "John Smith" in reminder


def test_reminder_with_only_coborrower_name(transformation):

    reminder = transformation._phrase_reminder_body(
        main=pd.NA,
        co_borrower="Jane Smith",
        description="Personal Loan",
        due_date=pd.Timestamp("2026-12-25"),
        payment_amount=1250.50,
        template_id="1"
    )

    assert reminder is not None
    assert "Jane Smith" in reminder


@pytest.mark.parametrize(
    "field_values",
    [
        {
            "main": pd.NA,
            "co_borrower": pd.NA,
            "description": "Personal Loan",
            "due_date": pd.Timestamp("2026-12-25"),
            "payment_amount": 1250.50,
            "template_id": "1"
        },
        {
            "main": "John Smith",
            "co_borrower": pd.NA,
            "description": pd.NA,
            "due_date": pd.Timestamp("2026-12-25"),
            "payment_amount": 1250.50,
            "template_id": "1"
        },
        {
            "main": "John Smith",
            "co_borrower": pd.NA,
            "description": "Personal Loan",
            "due_date": pd.NaT,
            "payment_amount": 1250.50,
            "template_id": "1"
        },
        {
            "main": "John Smith",
            "co_borrower": pd.NA,
            "description": "Personal Loan",
            "due_date": pd.Timestamp("2026-12-25"),
            "payment_amount": pd.NA,
            "template_id": "1"
        },
        {
            "main": "John Smith",
            "co_borrower": pd.NA,
            "description": "Personal Loan",
            "due_date": pd.Timestamp("2026-12-25"),
            "payment_amount": 1250.50,
            "template_id": pd.NA
        },
        {
            "main": "John Smith",
            "co_borrower": pd.NA,
            "description": "Personal Loan",
            "due_date": pd.Timestamp("2026-12-25"),
            "payment_amount": 1250.50,
            "template_id": "4"
        }
    ]
)
def test_missing_or_invalid_reminder_fields(
    transformation,
    field_values
):

    reminder = transformation._phrase_reminder_body(
        **field_values
    )

    assert reminder is None


# ============================================================
# CONTACT METHOD TESTS
# ============================================================

@pytest.mark.parametrize(
    "moc, email, mobile, opt_status, expected_method",
    [
        # Email requested.
        ("Email", "john@example.com", "+919876543210", "1", "Email"),
        ("Email", "john@example.com", pd.NA, "1", "Email"),
        ("Email", pd.NA, "+919876543210", "1", "Text"),
        ("Email", pd.NA, "+919876543210", "0", None),
        ("Email", pd.NA, pd.NA, "1", None),

        # Phone requested: intentionally resolves to Email first.
        ("Phone", "john@example.com", "+919876543210", "1", "Email"),
        ("Phone", pd.NA, "+919876543210", "1", "Text"),
        ("Phone", pd.NA, "+919876543210", "0", None),

        # Text requested.
        ("Text", "john@example.com", "+919876543210", "1", "Text"),
        ("Text", "john@example.com", pd.NA, "1", "Email"),
        ("Text", "john@example.com", "+919876543210", "0", "Email"),
        ("Text", pd.NA, "+919876543210", "1", "Text"),
        ("Text", pd.NA, "+919876543210", "0", None),
        ("Text", pd.NA, pd.NA, "1", None),

        # Missing or unsupported preferences.
        (pd.NA, "john@example.com", "+919876543210", "1", None),
        (pd.NA, pd.NA, pd.NA, "0", None)
    ]
)
def test_contact_method_decision(
    transformation,
    moc,
    email,
    mobile,
    opt_status,
    expected_method
):

    contact_information, method = (
        transformation.decide_method_of_contact(
            moc=moc,
            email=email,
            mobile=mobile,
            texting_opt_status=opt_status
        )
    )

    assert method == expected_method

    if expected_method is None:
        assert contact_information is None

    elif expected_method == "Email":
        assert contact_information == email

    elif expected_method == "Text":
        assert contact_information == mobile


@pytest.mark.parametrize(
    "opt_status",
    ["0", "2", pd.NA]
)
def test_texting_requires_explicit_opt_in(
    transformation,
    opt_status
):

    contact_information, method = (
        transformation.decide_method_of_contact(
            moc="Text",
            email=pd.NA,
            mobile="+919876543210",
            texting_opt_status=opt_status
        )
    )

    assert contact_information is None
    assert method is None


# ============================================================
# MOBILE NUMBER FORMATTING TESTS
# ============================================================

@pytest.mark.parametrize(
    "mobile, expected",
    [
        ("+91 98765-43210", "919876543210"),
        ("9876543210", "9876543210"),
        ("(987) 654-3210", "9876543210")
    ]
)
def test_mobile_number_formatting(
    transformation,
    mobile,
    expected
):

    result = transformation.process_mobile_number(mobile)

    assert result == expected


def test_missing_mobile_number_formatting(transformation):

    result = transformation.process_mobile_number(pd.NA)

    assert pd.isna(result)


# ============================================================
# RECORD-LEVEL VALIDATION TESTS
# ============================================================

def test_valid_email_reminder(
    transformation,
    valid_record
):

    result = transformation.validate_and_transform_record(
        pd.Series(valid_record)
    )

    assert result["ValidationStatus"] == "Valid Reminder"
    assert result["ReminderBody"] is not pd.NA
    assert result["RecipientEmail"] == "john@example.com"
    assert pd.isna(result["RecipientMobile"])
    assert result["ContactMethodUsed"] == "Email"


def test_valid_text_reminder(
    transformation,
    valid_record
):

    valid_record["MethodOfContact"] = "Text"

    result = transformation.validate_and_transform_record(
        pd.Series(valid_record)
    )

    assert result["ValidationStatus"] == "Valid Reminder"
    assert pd.isna(result["RecipientEmail"])
    assert result["RecipientMobile"] == "919876543210"
    assert result["ContactMethodUsed"] == "Text"


def test_reminder_failure_takes_priority(
    transformation,
    valid_record
):

    valid_record["MainName"] = pd.NA
    valid_record["CoBorrowerName"] = pd.NA
    valid_record["MethodOfContact"] = pd.NA
    valid_record["Email"] = pd.NA
    valid_record["Mobile"] = pd.NA

    result = transformation.validate_and_transform_record(
        pd.Series(valid_record)
    )

    assert (
        result["ValidationStatus"]
        == "Reminder Cannot Be Phrased"
    )

    assert pd.isna(result["ReminderBody"])
    assert pd.isna(result["ContactMethodUsed"])


def test_contact_failure_when_reminder_is_valid(
    transformation,
    valid_record
):

    valid_record["MethodOfContact"] = "Text"
    valid_record["Email"] = pd.NA
    valid_record["Mobile"] = pd.NA

    result = transformation.validate_and_transform_record(
        pd.Series(valid_record)
    )

    assert (
        result["ValidationStatus"]
        == "Member cannot be contacted"
    )

    assert pd.isna(result["ReminderBody"])
    assert pd.isna(result["ContactMethodUsed"])


# ============================================================
# RUN METHOD / DATAFRAME TESTS
# ============================================================

def test_run_separates_valid_and_invalid_records(
    transformation,
    valid_record
):

    invalid_record = valid_record.copy()
    invalid_record["AccountNumber"] = "100002"
    invalid_record["LoanId"] = "200002"
    invalid_record["ApplicationId"] = "300002"
    invalid_record["MainName"] = pd.NA
    invalid_record["CoBorrowerName"] = pd.NA

    staged_df = pd.DataFrame([
        valid_record,
        invalid_record
    ])

    valid_df, invalid_df = transformation.run(staged_df)

    assert len(valid_df) == 1
    assert len(invalid_df) == 1

    assert (
        valid_df.iloc[0]["ValidationStatus"]
        == "Valid Reminder"
    )

    assert (
        invalid_df.iloc[0]["ValidationStatus"]
        == "Reminder Cannot Be Phrased"
    )


def test_run_preserves_original_staging_dataframe(
    transformation,
    valid_record
):

    staged_df = pd.DataFrame([valid_record])

    original_df = staged_df.copy(deep=True)

    transformation.run(staged_df)

    assert_frame_equal(staged_df, original_df)


def test_run_accounts_for_all_records(
    transformation,
    valid_record
):

    second_record = valid_record.copy()
    second_record["AccountNumber"] = "100002"
    second_record["LoanId"] = "200002"
    second_record["ApplicationId"] = "300002"
    second_record["Email"] = pd.NA
    second_record["Mobile"] = pd.NA

    staged_df = pd.DataFrame([
        valid_record,
        second_record
    ])

    valid_df, invalid_df = transformation.run(staged_df)

    assert len(valid_df) + len(invalid_df) == len(staged_df)


def test_run_creates_all_output_columns(
    transformation,
    valid_record
):

    staged_df = pd.DataFrame([valid_record])

    valid_df, invalid_df = transformation.run(staged_df)

    expected_columns = [column.value for column in ValidationColumns]

    for column in expected_columns:
        assert column in valid_df.columns
        assert column in invalid_df.columns


def test_run_uses_string_dtype_for_output_columns(
    transformation,
    valid_record
):

    staged_df = pd.DataFrame([valid_record])

    valid_df, invalid_df = transformation.run(staged_df)

    for column in [column.value for column in ValidationColumns]:
        assert valid_df[column].dtype == pd.StringDtype()
        assert invalid_df[column].dtype == pd.StringDtype()


def test_run_resets_output_indexes(
    transformation,
    valid_record
):

    second_record = valid_record.copy()
    second_record["AccountNumber"] = "100002"
    second_record["LoanId"] = "200002"
    second_record["ApplicationId"] = "300002"

    staged_df = pd.DataFrame(
        [valid_record, second_record],
        index=[10, 20]
    )

    valid_df, invalid_df = transformation.run(staged_df)

    assert list(valid_df.index) == [0, 1]
    assert list(invalid_df.index) == []


def test_run_with_comprehensive_staged_dataframe(transformation, valid_record):

    records = []

    # 1. Valid Email reminder
    records.append(valid_record.copy())

    # 2. Valid Text reminder
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Text",
        "TextOptStatus": "1"
    })
    records.append(record)

    # 3. Email unavailable, Text fallback
    record = valid_record.copy()
    record.update({
        "Email": pd.NA,
        "MethodOfContact": "Email",
        "TextOptStatus": "1"
    })
    records.append(record)

    # 4. Text unavailable due to opt-out, Email fallback
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Text",
        "TextOptStatus": "2"
    })
    records.append(record)

    # 4.1. Text unavailable, Email fallback
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Text",
        "TextOptStatus": pd.NA
    })
    records.append(record)

    # 5. Both borrower names missing
    record = valid_record.copy()
    record.update({
        "MainName": pd.NA,
        "CoBorrowerName": pd.NA
    })
    records.append(record)

    # 5.1. Either borrower names missing
    record = valid_record.copy()
    record.update({
        "CoBorrowerName": pd.NA
    })
    records.append(record)

    # 5.2. Either borrower names missing
    record = valid_record.copy()
    record.update({
        "MainName": pd.NA
    })
    records.append(record)

    # 6. Missing loan description
    record = valid_record.copy()
    record["LoanDescription"] = pd.NA
    records.append(record)

    # 7. Missing due date
    record = valid_record.copy()
    record["DueDate"] = pd.NaT
    records.append(record)

    # 8. Missing payment amount
    record = valid_record.copy()
    record["PaymentAmount"] = pd.NA
    records.append(record)

    # 9. Unsupported template ID (as normalised by Extraction)
    record = valid_record.copy()
    record["TemplateId"] = pd.NA
    records.append(record)

    # 9.1. Unsupported template ID (as normalised by Extraction)
    record = valid_record.copy()
    record["TemplateId"] = "k"
    records.append(record)

    # 10. No valid contact information
    record = valid_record.copy()
    record.update({
        "Email": pd.NA,
        "Mobile": pd.NA
    })
    records.append(record)

    # 11. Missing contact preference
    record = valid_record.copy()
    record["MethodOfContact"] = pd.NA
    records.append(record)

    # 12. Text opted out, no Email fallback
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Text",
        "TextOptStatus": "2",
        "Email": pd.NA
    })
    records.append(record)

    # 13. Email, no Text fallback
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Email",
        "TextOptStatus": "2",
        "Email": pd.NA
    })
    records.append(record)

    # 14. Phone requested, Email unavailable, Text opted out
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Phone",
        "Email": pd.NA,
        "TextOptStatus": "2"
    })
    records.append(record)

    # 15. Phone requested, Email unavailable, Text opt status missing
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Phone",
        "Email": pd.NA,
        "TextOptStatus": "0"
    })
    records.append(record)

    # 16. Email requested, Email available, Text opted out
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Email",
        "TextOptStatus": "2"
    })
    records.append(record)

    # 17. Phone requested, Email available, Text opted out
    record = valid_record.copy()
    record.update({
        "MethodOfContact": "Phone",
        "TextOptStatus": "2"
    })
    records.append(record)


    staged_df = pd.DataFrame(records)

    # Execute Transformation
    valid_df, invalid_df = transformation.run(staged_df)

    # --------------------------------------------------
    # Validate record counts
    # --------------------------------------------------

    assert len(staged_df) == 21
    assert len(valid_df) == 9
    assert len(invalid_df) == 12
    assert len(valid_df) + len(invalid_df) == len(staged_df)

    # --------------------------------------------------
    # Validate valid records
    # --------------------------------------------------

    assert valid_df["ValidationStatus"].eq("Valid Reminder").all()

    # Valid records retain their original relative order:
    # Original records: 1, 2, 3, 4, 4.1, 5.1, 5.2, 16, 17

    expected_contact_methods = [
        "Email",  # 1. Valid Email
        "Text",   # 2. Valid Text
        "Text",   # 3. Email unavailable, Text fallback
        "Email",  # 4. Text opted out, Email fallback
        "Email",  # 4.1. Missing opt status, Email fallback
        "Email",  # 5.1. Main name present
        "Email",  # 5.2. Co-borrower name present
        "Email",  # 16. Email requested, Text opted out
        "Email"   # 17. Phone requested, Text opted out
    ]

    assert valid_df["ContactMethodUsed"].tolist() == expected_contact_methods

    # Record 1: Email
    assert valid_df.iloc[0]["RecipientEmail"] == "john@example.com"
    assert pd.isna(valid_df.iloc[0]["RecipientMobile"])

    # Record 2: Text
    assert pd.isna(valid_df.iloc[1]["RecipientEmail"])
    assert valid_df.iloc[1]["RecipientMobile"] == "919876543210"

    # Record 3: Text fallback
    assert pd.isna(valid_df.iloc[2]["RecipientEmail"])
    assert valid_df.iloc[2]["RecipientMobile"] == "919876543210"

    # Record 4: Email fallback
    assert valid_df.iloc[3]["RecipientEmail"] == "john@example.com"
    assert pd.isna(valid_df.iloc[3]["RecipientMobile"])

    # Record 4.1: Email fallback with missing opt status
    assert valid_df.iloc[4]["RecipientEmail"] == "john@example.com"
    assert pd.isna(valid_df.iloc[4]["RecipientMobile"])

    # Records 5.1 and 5.2: One borrower name available
    assert valid_df.iloc[5]["ReminderBody"].startswith("Dear John Smith")
    assert valid_df.iloc[6]["ReminderBody"].startswith("Dear Jane Smith")

    # Records 16 and 17: Email selected despite texting opt-out
    assert valid_df.iloc[7]["RecipientEmail"] == "john@example.com"
    assert valid_df.iloc[8]["RecipientEmail"] == "john@example.com"

    # Every valid record must have a reminder body
    assert valid_df["ReminderBody"].notna().all()

    # Every valid record must have exactly one recipient channel
    assert (
        valid_df["RecipientEmail"].notna()
        ^ valid_df["RecipientMobile"].notna()
    ).all()

    # --------------------------------------------------
    # Validate invalid records
    # --------------------------------------------------

    expected_statuses = [
        "Reminder Cannot Be Phrased",  # 5. Both names missing
        "Reminder Cannot Be Phrased",  # 6. Missing description
        "Reminder Cannot Be Phrased",  # 7. Missing due date
        "Reminder Cannot Be Phrased",  # 8. Missing payment amount
        "Reminder Cannot Be Phrased",  # 9. Missing template ID
        "Reminder Cannot Be Phrased",  # 9.1. Unsupported template ID
        "Member cannot be contacted",  # 10. No contact information
        "Member cannot be contacted",  # 11. Missing contact preference
        "Member cannot be contacted",  # 12. Text opted out, no Email
        "Member cannot be contacted",  # 13. Email unavailable, no Text
        "Member cannot be contacted",  # 14. Phone, Email missing, opted out
        "Member cannot be contacted",  # 15. Phone, Email missing, not opted in
    ]

    # Note: There are 12 invalid records, not 7.
    assert invalid_df["ValidationStatus"].tolist() == expected_statuses

    # Invalid records must not have generated reminder bodies
    assert invalid_df["ReminderBody"].isna().all()

    # Invalid records must not have a selected contact method
    assert invalid_df["ContactMethodUsed"].isna().all()

    # Verify that the original staged DataFrame was not modified
    assert len(staged_df) == 21
