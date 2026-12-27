import pandas as pd
import pytest

from pathlib import Path

from ETL.extraction import Extraction
from Helpers.FileHelper import FileHelper
from Helpers.ContactHelper import ContactHelper
from Domain.columns import SourceColumns, StagingColumns
from Domain.enums import MethodOfContact, TextOptStatus


# --------------------------------------------------
# FIXTURES
# --------------------------------------------------

@pytest.fixture
def config(tmp_path):
    """Create a test configuration using temporary directories."""

    return {
        "batch_id": "TEST_BATCH_001",

        "paths": {
            "source": str(tmp_path / "source.csv"),
            "staging_directory": str(tmp_path / "staging"),
            "reports_directory": str(tmp_path / "reports")
        },

        "data": {
            "staging_file": "StagedDataFrame.parquet",
            "mobile_region": "IN",
            "check_deliverability": False
        }
    }


@pytest.fixture
def logger():
    """Provide a mock logger."""

    class MockLogger:

        def log_data(self, message):
            pass

        def log_warning(self, message):
            pass

        def log_error(self, message):
            pass

    return MockLogger()


@pytest.fixture
def extraction(config, logger):
    return Extraction(config, logger)


@pytest.fixture
def valid_record():
    """Return one valid source record."""

    return {
        SourceColumns.ACCOUNT_NUMBER.value: "100001",
        SourceColumns.NAMES.value: "John Doe|Jane Doe",
        SourceColumns.LOAN_ID.value: "LN001",
        SourceColumns.DUE_DATE.value: "2026-12-25",
        SourceColumns.PAYMENT_AMOUNT.value: "5000",
        SourceColumns.APPLICATION_ID.value: "APP001",
        SourceColumns.OPEN_DATE.value: "2025-01-01",
        SourceColumns.TEMPLATE_ID.value: "1",
        SourceColumns.LOAN_DESCRIPTION.value: "Personal Loan",
        SourceColumns.METHOD_OF_CONTACT.value: MethodOfContact.EMAIL.value,
        SourceColumns.MOBILE.value: "9876543210",
        SourceColumns.EMAIL.value: "john@example.com",
        SourceColumns.TEXT_OPT_STATUS.value: TextOptStatus.NEITHER.value
    }


@pytest.fixture
def valid_dataframe(valid_record):
    return pd.DataFrame([valid_record])


@pytest.fixture
def mock_file_helper(monkeypatch):
    """Prevent tests from creating actual Parquet files."""

    saved_reports = {}

    def mock_save(path, dataframe):
        saved_reports[Path(path).name] = dataframe.copy()

    monkeypatch.setattr(
        FileHelper,
        "verify_file",
        staticmethod(lambda *args, **kwargs: None)
    )

    monkeypatch.setattr(
        FileHelper,
        "verify_csv_header",
        staticmethod(lambda *args, **kwargs: None)
    )

    monkeypatch.setattr(
        FileHelper,
        "capture_source_metadata",
        staticmethod(lambda *args, **kwargs: None)
    )

    monkeypatch.setattr(
        FileHelper,
        "save_dataframe_to_parquet_file",
        staticmethod(mock_save)
    )

    return saved_reports


@pytest.fixture
def mock_contact_helper(monkeypatch):
    """Replace external contact validation with predictable results."""

    monkeypatch.setattr(
        ContactHelper,
        "validate_email_address",
        staticmethod(
            lambda email, check_deliverability=False:
            email.strip().lower() if pd.notna(email) and "@" in email
            else pd.NA
        )
    )

    monkeypatch.setattr(
        ContactHelper,
        "validate_mobile_number",
        staticmethod(
            lambda mobile, region:
            "+91" + mobile[-10:] if pd.notna(mobile) and len(mobile) >= 10
            else pd.NA
        )
    )


# --------------------------------------------------
# EXTRACTION TESTS
# --------------------------------------------------

def test_extract_source_data_loads_csv(
    extraction,
    config,
    valid_record,
    mock_file_helper
):
    """Verify that a valid CSV is loaded successfully."""

    source_path = Path(config["paths"]["source"])

    pd.DataFrame([valid_record]).to_csv(
        source_path,
        index=False
    )

    extraction.extract_source_data()

    assert extraction.df is not None
    assert len(extraction.df) == 1


def test_extract_source_data_generates_source_row_id(
    extraction,
    config,
    valid_record,
    mock_file_helper
):
    """Verify that SourceRowId is generated sequentially."""

    source_path = Path(config["paths"]["source"])

    pd.DataFrame(
        [valid_record, valid_record]
    ).to_csv(source_path, index=False)

    extraction.extract_source_data()

    source_row_id = SourceColumns.SOURCE_ROW_ID.value

    assert extraction.df[source_row_id].tolist() == [1, 2]


def test_extract_source_data_rejects_empty_csv(
    extraction,
    config,
    mock_file_helper
):
    """Verify that a CSV containing headers but no records is rejected."""

    source_path = Path(config["paths"]["source"])

    pd.DataFrame(
        columns=[
            column.value
            for column in SourceColumns
            if column != SourceColumns.SOURCE_ROW_ID
        ]
    ).to_csv(source_path, index=False)

    with pytest.raises(ValueError, match="Source file contains no records"):
        extraction.extract_source_data()


# --------------------------------------------------
# NULL AND KEY VALIDATION TESTS
# --------------------------------------------------

def test_profile_nulls_strips_whitespace_and_converts_empty_values(
    extraction,
    valid_record
):
    """Verify whitespace cleanup and empty-string conversion."""

    valid_record[SourceColumns.EMAIL.value] = "   "

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_nulls()

    assert pd.isna(
        extraction.df.loc[0, SourceColumns.EMAIL.value]
    )


def test_profile_nulls_removes_records_with_missing_business_keys(
    extraction,
    valid_record,
    mock_file_helper
):
    """Verify that records with missing business keys are removed."""

    invalid_record = valid_record.copy()

    invalid_record[SourceColumns.ACCOUNT_NUMBER.value] = None

    extraction.df = pd.DataFrame([
        valid_record,
        invalid_record
    ])

    extraction.profile_nulls()

    assert len(extraction.df) == 1

    assert "InvalidBusinessKeys.parquet" in mock_file_helper


def test_profile_keys_removes_duplicate_business_keys(
    extraction,
    valid_record,
    mock_file_helper
):
    """Verify that all records with duplicate composite keys are removed."""

    extraction.df = pd.DataFrame([
        valid_record,
        valid_record
    ])

    extraction.profile_keys()

    assert extraction.df.empty

    assert "DuplicateKeys.parquet" in mock_file_helper


def test_profile_keys_keeps_unique_business_keys(
    extraction,
    valid_record
):
    """Verify that records with unique composite keys remain."""

    second_record = valid_record.copy()

    second_record[SourceColumns.LOAN_ID.value] = "LN002"

    extraction.df = pd.DataFrame([
        valid_record,
        second_record
    ])

    extraction.profile_keys()

    assert len(extraction.df) == 2


# --------------------------------------------------
# CATEGORICAL VALIDATION TESTS
# --------------------------------------------------

def test_profile_categorical_columns_replaces_invalid_template_id(
    extraction,
    valid_record,
    mock_file_helper
):
    """Verify invalid template IDs become missing values."""

    valid_record[SourceColumns.TEMPLATE_ID.value] = "99"

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_categorical_columns()

    assert pd.isna(
        extraction.df.loc[0, SourceColumns.TEMPLATE_ID.value]
    )

    assert "UnexpectedTemplateId.parquet" in mock_file_helper


def test_profile_categorical_columns_defaults_invalid_text_status(
    extraction,
    valid_record,
    mock_file_helper
):
    """Verify invalid TextOptStatus is replaced with the default."""

    valid_record[SourceColumns.TEXT_OPT_STATUS.value] = "99"

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_categorical_columns()

    assert (
        extraction.df.loc[0, SourceColumns.TEXT_OPT_STATUS.value]
        == TextOptStatus.NEITHER.value
    )


def test_profile_categorical_columns_replaces_invalid_method(
    extraction,
    valid_record,
    mock_file_helper
):
    """Verify invalid contact methods become missing values."""

    valid_record[SourceColumns.METHOD_OF_CONTACT.value] = "WhatsApp"

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_categorical_columns()

    assert pd.isna(
        extraction.df.loc[0, SourceColumns.METHOD_OF_CONTACT.value]
    )


# --------------------------------------------------
# NUMERIC VALIDATION TESTS
# --------------------------------------------------

def test_profile_numeric_columns_converts_payment_amount(
    extraction,
    valid_record
):
    """Verify valid payment amounts are converted to numeric values."""

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_numeric_columns()

    assert extraction.df[
        SourceColumns.PAYMENT_AMOUNT.value
    ].iloc[0] == 5000


@pytest.mark.parametrize(
    "payment_amount",
    ["invalid", "-100", "0"]
)
def test_profile_numeric_columns_replaces_invalid_payment_amounts(
    extraction,
    valid_record,
    payment_amount,
    mock_file_helper
):
    """Verify invalid, negative and zero payment amounts become missing."""

    valid_record[SourceColumns.PAYMENT_AMOUNT.value] = payment_amount

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_numeric_columns()

    assert pd.isna(
        extraction.df.loc[0, SourceColumns.PAYMENT_AMOUNT.value]
    )


# --------------------------------------------------
# DATE VALIDATION TESTS
# --------------------------------------------------

@pytest.mark.parametrize(
    "date_value",
    ["2026-15-40", "invalid-date", ""]
)
def test_profile_date_columns_replaces_invalid_dates(
    extraction,
    valid_record,
    date_value,
    mock_file_helper
):
    """Verify invalid dates are converted to NaT."""

    valid_record[SourceColumns.DUE_DATE.value] = date_value

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_date_columns()

    assert pd.isna(
        extraction.df.loc[0, SourceColumns.DUE_DATE.value]
    )

    assert "InvalidDueDates.parquet" in mock_file_helper


def test_profile_date_columns_converts_valid_dates(
    extraction,
    valid_record
):
    """Verify valid dates are converted to pandas datetime values."""

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_date_columns()

    assert pd.api.types.is_datetime64_any_dtype(
        extraction.df[SourceColumns.DUE_DATE.value]
    )


# --------------------------------------------------
# CONTACT VALIDATION TESTS
# --------------------------------------------------

def test_profile_contacts_validates_email_and_mobile(
    extraction,
    valid_record,
    mock_contact_helper,
    mock_file_helper
):
    """Verify contact values are standardized by the helper."""

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_contacts()

    assert (
        extraction.df.loc[0, SourceColumns.EMAIL.value]
        == "john@example.com"
    )

    assert (
        extraction.df.loc[0, SourceColumns.MOBILE.value]
        == "+919876543210"
    )


def test_profile_contacts_replaces_invalid_email_and_mobile(
    extraction,
    valid_record,
    mock_contact_helper,
    mock_file_helper
):
    """Verify invalid contact values are replaced with missing values."""

    valid_record[SourceColumns.EMAIL.value] = "invalid-email"
    valid_record[SourceColumns.MOBILE.value] = "123"

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_contacts()

    assert pd.isna(
        extraction.df.loc[0, SourceColumns.EMAIL.value]
    )

    assert pd.isna(
        extraction.df.loc[0, SourceColumns.MOBILE.value]
    )


def test_profile_contacts_reports_missing_email_for_email_method(
    extraction,
    valid_record,
    mock_contact_helper,
    mock_file_helper
):
    """Verify that missing email details are reported."""

    valid_record[SourceColumns.EMAIL.value] = ""

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_contacts()

    assert (
        "EmailMethodOfContactWithNoEmailProvided.parquet"
        in mock_file_helper
    )


def test_profile_contacts_reports_missing_mobile_for_text_method(
    extraction,
    valid_record,
    mock_contact_helper,
    mock_file_helper
):
    """Verify that missing mobile details are reported for Text."""

    valid_record[SourceColumns.METHOD_OF_CONTACT.value] = (
        MethodOfContact.TEXT.value
    )

    valid_record[SourceColumns.MOBILE.value] = ""

    extraction.df = pd.DataFrame([valid_record])

    extraction.profile_contacts()

    assert (
        "MobileMethodOfContactWithNoMobileProvided.parquet"
        in mock_file_helper
    )


# --------------------------------------------------
# STAGING TESTS
# --------------------------------------------------

def test_create_staging_dataframe_splits_names(
    extraction,
    valid_record
):
    """Verify that Names is split into MainName and CoBorrowerName."""

    extraction.df = pd.DataFrame([valid_record])

    extraction.create_staging_dataframe()

    assert (
        extraction.staging_df[
            StagingColumns.MAIN_NAME.value
        ].iloc[0]
        == "John Doe"
    )

    assert (
        extraction.staging_df[
            StagingColumns.CO_BORROWER_NAME.value
        ].iloc[0]
        == "Jane Doe"
    )


def test_create_staging_dataframe_handles_missing_coborrower(
    extraction,
    valid_record
):
    """Verify that a missing co-borrower name becomes missing."""

    valid_record[SourceColumns.NAMES.value] = "John Doe"

    extraction.df = pd.DataFrame([valid_record])

    extraction.create_staging_dataframe()

    assert (
        extraction.staging_df[
            StagingColumns.MAIN_NAME.value
        ].iloc[0]
        == "John Doe"
    )

    assert pd.isna(
        extraction.staging_df[
            StagingColumns.CO_BORROWER_NAME.value
        ].iloc[0]
    )


# --------------------------------------------------
# COMPLETE PIPELINE TEST
# --------------------------------------------------

def test_run_executes_extraction_pipeline(
    extraction,
    config,
    valid_record,
    mock_file_helper,
    mock_contact_helper
):
    """Verify the complete Extraction pipeline returns staging data."""

    source_path = Path(config["paths"]["source"])

    pd.DataFrame([valid_record]).to_csv(
        source_path,
        index=False
    )

    result = extraction.run()

    assert isinstance(result, pd.DataFrame)
    assert len(result) == 1

    assert list(result.columns) == [
        column.value for column in StagingColumns
    ]

    assert result.iloc[0][
        StagingColumns.MAIN_NAME.value
    ] == "John Doe"

    assert "StagedDataFrame.parquet" in mock_file_helper
