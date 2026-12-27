import pandas as pd
from io import StringIO
from pathlib import Path
from Domain.templates import ReminderTemplate
from Helpers.FileHelper import FileHelper
from Helpers.ContactHelper import ContactHelper
from Domain.columns import SourceColumns, StagingColumns
from Domain.enums import TextOptStatus, MethodOfContact

class Extraction:

    def __init__(self, config, logger):

        self.config = config
        self.logger = logger

        self.batch_id = self.config["batch_id"]
        paths = config["paths"]

        self.base_dir = Path(__file__).resolve().parent.parent
        self.source_path = self._resolve_path(paths["source"])
        self.staging_directory = (self._resolve_path(paths["staging_directory"]) / self.batch_id)
        self.reports_directory = (self._resolve_path(paths["reports_directory"]) / self.batch_id)
        self.staging_path = Path(self.staging_directory / config["data"]["staging_file"])

        self.df = None
        self.staging_df = None
        self.region = config["data"]["mobile_region"]
        self.check_deliverability = config["data"]["check_deliverability"]

    def _resolve_path(self, path):

        path = Path(path)

        if not path.is_absolute():
            path = self.base_dir / path

        return path

    # --------------------------------------------------
    # EXTRACTION
    # --------------------------------------------------

    def run(self):

        self.logger.log_data(
            f"Extraction phase started | Batch: {self.batch_id}"
        )

        self.extract_source_data()

        self.inspect_and_profile_source_data()

        self.stage_source_data()

        self.logger.log_data(f"Extraction phase completed | Batch: {self.batch_id}")

        return self.staging_df

    def extract_source_data(self):

        self.logger.log_data(f"Reading source CSV: {self.source_path}")

        FileHelper.verify_file(
            self.source_path,
            self.logger
        )

        FileHelper.verify_csv_header(
            self.source_path,
            [
                column.value
                for column in SourceColumns
                if column != SourceColumns.SOURCE_ROW_ID
            ],
            self.logger
        )

        FileHelper.capture_source_metadata(
            self.source_path,
            self.batch_id,
            self.logger
        )

        self.df = pd.read_csv(
            self.source_path,
            dtype={
                column.value: "string"
                for column in SourceColumns
                if column != SourceColumns.SOURCE_ROW_ID
            },
            encoding="utf-8-sig",
            delimiter=","
        )

        if self.df.empty:
            raise ValueError(
                "Source file contains no records."
            )

        self.df.insert(
            0,
            SourceColumns.SOURCE_ROW_ID.value,
            range(1, len(self.df) + 1)
        )

        self.logger.log_data(
            f"Source loaded successfully: "
            f"(rows, columns): {self.df.shape}"
        )

        # Copy of extracted data unmodified
        staging_path_copy = Path(self.staging_directory / "RawSource.parquet")
        FileHelper.save_dataframe_to_parquet_file(staging_path_copy, self.df)

    # --------------------------------------------------
    # SOURCE INSPECTION AND PROFILING
    # --------------------------------------------------

    def inspect_and_profile_source_data(self):

        self.logger.log_data("Starting source data inspection.")

        # Structural Profiling
        self.profile_structure()

        # Null Profiling
        self.profile_nulls()

        # Key Profiling
        self.profile_keys()

        # Categorical profiling
        self.profile_categorical_columns()

        # Numeric profiling
        self.profile_numeric_columns()

        # Date profiling
        self.profile_date_columns()

        # Contact availability
        self.profile_contacts()

        self.logger.log_data("Source data inspection completed.\n")

    def profile_structure(self):

        self.logger.log_data("\n========== STRUCTURAL INSPECTION ==========")

        self.logger.log_data(f"Dimensions: {self.df.shape}")
        self.logger.log_data(f"Column names: {self.df.columns.tolist()}")

        buffer = StringIO()
        self.df.info(verbose=True, buf=buffer)
        self.logger.log_data(
            f"\nDataFrame information:\n{buffer.getvalue()}"
        )

    def profile_nulls(self):

        self.logger.log_data("\n========== NULL PROFILING ==========")

        self.df[[
            column.value
                 for column in SourceColumns
                    if column != SourceColumns.SOURCE_ROW_ID
                 ]] = (
            self.df[[
            column.value
                 for column in SourceColumns
                    if column != SourceColumns.SOURCE_ROW_ID
                 ]]
            .apply(lambda col: col.str.strip())
            .replace("", pd.NA)
        )

        null_summary = pd.DataFrame({
            "null_count": self.df.isna().sum(),
            "null_percentage": self.df.isna().mean() * 100
        })

        key_columns = [
            SourceColumns.ACCOUNT_NUMBER.value,
            SourceColumns.LOAN_ID.value,
            SourceColumns.APPLICATION_ID.value
        ]
        invalid_keys = self.df[self.df[key_columns].isna().any(axis=1)]

        # By default, neither of these columns should have any null values
        if not invalid_keys.empty:
            self.logger.log_warning(
                f"Records with missing business keys: {len(invalid_keys)}"
            )
            self.df = self.df.dropna(
                subset=key_columns,
                how="any"
            )
            invalid_keys_path = Path(self.reports_directory) / f"InvalidBusinessKeys.parquet"
            FileHelper.save_dataframe_to_parquet_file(invalid_keys_path, invalid_keys)
            self.logger.log_data(f"Records with missing business keys saved to: {invalid_keys_path}")

        self.logger.log_data(f"\nNull Summary:\n{null_summary}")
        self.logger.log_data(f"(rows, columns):{self.df.shape[0],self.df.shape[1]}")

    def profile_keys(self):

        self.logger.log_data("\n========== KEY PROFILING ==========")

        key_columns = [
            SourceColumns.ACCOUNT_NUMBER.value,
            SourceColumns.LOAN_ID.value,
            SourceColumns.APPLICATION_ID.value
        ]

        for column in key_columns:
            self.logger.log_data(
                f"Duplicate {column}s: "
                f"{self.df[column].duplicated(keep=False).sum()}"
            )

        duplicate_keys = self.df[
            self.df.duplicated(
                subset=key_columns,
                keep=False
            )
        ]

        self.logger.log_warning(f"Duplicate business keys: {len(duplicate_keys)}")

        if not duplicate_keys.empty:
            duplicate_keys_path = Path(self.reports_directory) / f"DuplicateKeys.parquet"
            FileHelper.save_dataframe_to_parquet_file(duplicate_keys_path, duplicate_keys)
            self.logger.log_warning(f"Duplicate business key records saved to: {duplicate_keys_path}")

            # By default, these columns should have unique pairings
            self.df = self.df.drop_duplicates(
                subset=key_columns,
                keep=False
            )

        self.logger.log_data(f"(rows, columns):{self.df.shape[0],self.df.shape[1]}")

    def profile_categorical_columns(self):

        self.logger.log_data("\n========== CATEGORICAL PROFILING ==========")

        categorical_columns = [
            SourceColumns.TEMPLATE_ID.value,
            SourceColumns.METHOD_OF_CONTACT.value,
            SourceColumns.TEXT_OPT_STATUS.value
        ]

        for column in categorical_columns:
            self.logger.log_data(f"\n{self.df[column].value_counts(dropna=False)}")

        allowed_text_status = {column.value for column in TextOptStatus}
        unexpected_text_status = self.df[
            ~self.df[SourceColumns.TEXT_OPT_STATUS.value].isin(allowed_text_status)
            | self.df[SourceColumns.TEXT_OPT_STATUS.value].isna()
        ]

        if not unexpected_text_status.empty:
            unexpected_text_status_path = Path(self.reports_directory) / f"UnexpectedTextStatus.parquet"
            FileHelper.save_dataframe_to_parquet_file(unexpected_text_status_path, unexpected_text_status)
            self.logger.log_warning(f"Unexpected TextOptStatus records saved to: {unexpected_text_status_path}")

        allowed_template_id = {template.template_id for template in ReminderTemplate}
        unexpected_template_id = self.df[
            ~self.df[SourceColumns.TEMPLATE_ID.value].isin(allowed_template_id)
            | self.df[SourceColumns.TEMPLATE_ID.value].isna()
        ]

        if not unexpected_template_id.empty:
            unexpected_template_id_path = Path(self.reports_directory) / f"UnexpectedTemplateId.parquet"
            FileHelper.save_dataframe_to_parquet_file(unexpected_template_id_path, unexpected_template_id)
            self.logger.log_warning(f"Unexpected Template Id records saved to: {unexpected_template_id_path}")


        allowed_methods = {column.value for column in MethodOfContact}
        unexpected_methods = self.df[
            ~self.df[SourceColumns.METHOD_OF_CONTACT.value].isin(allowed_methods)
            | self.df[SourceColumns.METHOD_OF_CONTACT.value].isna()
        ]

        if not unexpected_methods.empty:
            unexpected_methods_path = Path(self.reports_directory) / f"UnexpectedMethodOfContact.parquet"
            FileHelper.save_dataframe_to_parquet_file(unexpected_methods_path, unexpected_methods)
            self.logger.log_warning(f"Unexpected Method Of Contact records saved to: {unexpected_methods_path}")

        # Standardise MethodOfContact
        self.df[SourceColumns.METHOD_OF_CONTACT.value] = (
            self.df[SourceColumns.METHOD_OF_CONTACT.value].where(
                self.df[SourceColumns.METHOD_OF_CONTACT.value].isin(
                    allowed_methods
                ),
                pd.NA
            )
        )

        # Standardise TextOptStatus
        # "0" is the default, it implies neither opted in nor out, this status implies that text should not be considered as a contact method
        self.df[SourceColumns.TEXT_OPT_STATUS.value] = (
            self.df[SourceColumns.TEXT_OPT_STATUS.value].where(
                self.df[SourceColumns.TEXT_OPT_STATUS.value].isin(
                    allowed_text_status
                ),
                TextOptStatus.NEITHER.value
            )
        )

        # Standardise TemplateId
        self.df[SourceColumns.TEMPLATE_ID.value] = (
            self.df[SourceColumns.TEMPLATE_ID.value].where(
                self.df[SourceColumns.TEMPLATE_ID.value].isin(
                    allowed_template_id
                ),
                pd.NA
            )
        )

        self.logger.log_data(f"(rows, columns):{self.df.shape[0], self.df.shape[1]}")

    def profile_numeric_columns(self):

        self.logger.log_data("\n========== NUMERIC PROFILING ==========")

        payment_amount = pd.to_numeric(
            self.df[SourceColumns.PAYMENT_AMOUNT.value],
            errors="coerce"
        )

        self.logger.log_data(f"\nPaymentAmount statistics: \n{payment_amount.describe()}")

        negative_payments = payment_amount < 0
        zero_payments = payment_amount == 0
        nan_payments = payment_amount.isna()

        self.logger.log_warning(f"Negative payments: {negative_payments.sum()}")
        self.logger.log_warning(f"Zero payments: {zero_payments.sum()}")
        self.logger.log_warning(f"Invalid PaymentAmount values: {nan_payments.sum()}")

        # Filter records
        negative_payments_df = self.df[negative_payments]
        zero_payments_df = self.df[zero_payments]
        nan_payments_df = self.df[nan_payments]

        # Define report paths
        reports = {
            "NegativePayments": negative_payments_df,
            "ZeroPayments": zero_payments_df,
            "InvalidPayments": nan_payments_df
        }

        # Save reports
        for report_name, report_df in reports.items():

            if not report_df.empty:
                report_path = Path(self.reports_directory) /f"{report_name}.parquet"
                FileHelper.save_dataframe_to_parquet_file(report_path, report_df)
                self.logger.log_warning(f"{report_name}: {len(report_df)} records saved to {report_path}")

        # Convert numeric fields, incorrect format to na
        self.df[SourceColumns.PAYMENT_AMOUNT.value] = payment_amount

        # replace negative values with na
        self.df.loc[
            negative_payments, SourceColumns.PAYMENT_AMOUNT.value
        ] = pd.NA
        # replace zero values with na
        self.df.loc[
            zero_payments, SourceColumns.PAYMENT_AMOUNT.value
        ] = pd.NA

        self.logger.log_data(f"(rows, columns):{self.df.shape[0], self.df.shape[1]}")

    def profile_date_columns(self):

        self.logger.log_data("\n========== DATE PROFILING ==========")

        date_columns = [SourceColumns.DUE_DATE.value, SourceColumns.OPEN_DATE.value]

        for col in date_columns:
            parsed_dates = pd.to_datetime(
                self.df[col],
                format="%Y-%m-%d",
                errors="coerce"
            )

            invalid_mask = parsed_dates.isna()

            if invalid_mask.any():
                self.logger.log_warning(f"Invalid {col}s: {invalid_mask.sum()}")

                invalid_path = Path(self.reports_directory) / f"Invalid{col}s.parquet"
                FileHelper.save_dataframe_to_parquet_file(invalid_path, self.df[invalid_mask])
                self.logger.log_warning(f"Invalid {col} records saved to {invalid_path}")

            self.df[col] = parsed_dates

    def profile_contacts(self):

        self.logger.log_data("\n========== CONTACT PROFILING ==========")

        # Validate contact details and replace invalid with nulls
        self.df[SourceColumns.EMAIL.value] = (
            self.df[SourceColumns.EMAIL.value]
            .astype("string")
            .apply(ContactHelper.validate_email_address, check_deliverability = self.check_deliverability)
        )

        self.df[SourceColumns.MOBILE.value] = (
            self.df[SourceColumns.MOBILE.value]
            .astype("string")
            .apply(ContactHelper.validate_mobile_number, region=self.region)
        )

        contact_columns = [SourceColumns.MOBILE.value, SourceColumns.EMAIL.value]

        duplicate_contacts = self.df[
            self.df.duplicated(
                subset=contact_columns,
                keep=False
            )
        ]

        self.logger.log_data(f"Duplicate contact details: {len(duplicate_contacts)}")

        if not duplicate_contacts.empty:
            duplicate_contacts_path = Path(self.reports_directory) / f"DuplicateContacts.parquet"
            FileHelper.save_dataframe_to_parquet_file(duplicate_contacts_path,duplicate_contacts)
            self.logger.log_data(f"Duplicate contact records saved to: {duplicate_contacts_path}")

        self.logger.log_data("\n========== CONTACT AVAILABILITY ==========")

        # MOC: Phone/Email to use email id:
        email_required = self.df[SourceColumns.METHOD_OF_CONTACT.value].eq(MethodOfContact.EMAIL.value)
        phone_required = self.df[SourceColumns.METHOD_OF_CONTACT.value].eq(MethodOfContact.PHONE.value)
        email_not_provided = self.df[SourceColumns.EMAIL.value].isna()

        email_required_none_provided = self.df[email_required & email_not_provided]
        phone_required_none_provided = self.df[phone_required & email_not_provided]

        # MOC: Mobile to use text:
        text_required = self.df[SourceColumns.METHOD_OF_CONTACT.value].eq(MethodOfContact.TEXT.value)
        mobile_not_provided = self.df[SourceColumns.MOBILE.value].isna()

        mobile_required_none_provided = self.df[text_required & mobile_not_provided]

        neither_mobile_nor_email_provided = self.df[email_not_provided & mobile_not_provided]

        if not email_required_none_provided.empty:
            self.logger.log_warning(f"Email method without email: {len(email_required_none_provided)}")
            email_required_none_provided_path = Path(self.reports_directory) / f"EmailMethodOfContactWithNoEmailProvided.parquet"
            FileHelper.save_dataframe_to_parquet_file(email_required_none_provided_path, email_required_none_provided)
            self.logger.log_data(f"Records saved to: {email_required_none_provided_path}")

        if not phone_required_none_provided.empty:
            self.logger.log_warning(f"Phone method without email:{len(phone_required_none_provided)}")
            phone_required_none_provided_path = Path(self.reports_directory) / f"PhoneMethodOfContactWithNoEmailProvided.parquet"
            FileHelper.save_dataframe_to_parquet_file(phone_required_none_provided_path, phone_required_none_provided)
            self.logger.log_data(f"Records saved to: {phone_required_none_provided_path}")

        if not mobile_required_none_provided.empty:
            self.logger.log_warning(f"Text method without mobile: {len(mobile_required_none_provided)}")
            mobile_required_none_provided_path = Path(self.reports_directory) / f"MobileMethodOfContactWithNoMobileProvided.parquet"
            FileHelper.save_dataframe_to_parquet_file(mobile_required_none_provided_path, mobile_required_none_provided)
            self.logger.log_data(f"Records saved to: {mobile_required_none_provided_path}")

        if not neither_mobile_nor_email_provided.empty:
            self.logger.log_warning(f"Neither mobile nor email provided: {len(neither_mobile_nor_email_provided)}")
            neither_mobile_nor_email_provided_path = Path(self.reports_directory) / f"NeitherMobileNorEmailProvided.parquet"
            FileHelper.save_dataframe_to_parquet_file(neither_mobile_nor_email_provided_path, neither_mobile_nor_email_provided)
            self.logger.log_data(f"Records saved to: {neither_mobile_nor_email_provided_path}")

    # --------------------------------------------------
    # STAGING
    # --------------------------------------------------

    def stage_source_data(self):

        self.create_staging_dataframe()

        self.save_staging_data()

    def create_staging_dataframe(self):

        self.logger.log_data("Creating staging DataFrame.\n")

        # Split concatenated names into separate
        self.df [[StagingColumns.MAIN_NAME.value, StagingColumns.CO_BORROWER_NAME.value]] = (
            self.df [SourceColumns.NAMES.value]
            .astype("string")
            .str.split("|", n=1, expand=True, regex=False)
            .reindex(columns=[0, 1])
            .astype("string")
            .apply(lambda col: col.str.strip())
            .replace("", pd.NA)
        )

        # Reset index
        self.df = self.df.reset_index(drop=True)

        self.staging_df = self.df[[
                column.value
                for column in StagingColumns
                if column != StagingColumns.SOURCE_ROW_ID
            ]].copy()

        self.staging_df.insert(
            0,
            StagingColumns.SOURCE_ROW_ID.value,
            range(1, len(self.staging_df) + 1)
        )

        self.logger.log_data(
            f"Staging DataFrame created: (rows, columns): {self.staging_df.shape[0],
            self.staging_df.shape[1]}"
        )

    def save_staging_data(self):

        self.logger.log_data(f"Saving staging data to: {self.staging_path}")
        FileHelper.save_dataframe_to_parquet_file( self.staging_path, self.staging_df )

        self.logger.log_data(f"Dimensions: {self.staging_df.shape}")
        self.logger.log_data(f"Column names: {self.staging_df.columns.tolist()}")

        buffer = StringIO()
        self.staging_df.info(verbose=True, buf=buffer)
        self.logger.log_data(
            f"\nDataFrame information:\n{buffer.getvalue()}"
        )

        self.logger.log_data("Staging data saved successfully.\n")
