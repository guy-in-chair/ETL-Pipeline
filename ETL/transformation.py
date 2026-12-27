import pandas as pd
from pathlib import Path
from Domain.columns import ValidationColumns, StagingColumns
from Domain.templates import ReminderTemplate
from Helpers.FileHelper import FileHelper
from Domain.enums import ReminderStatus, TextOptStatus, MethodOfContact

class Transformation:

    # ============================================================
    # INITIALIZATION
    # ============================================================

    def __init__(self, config, logger):

        self.config = config
        self.logger = logger

        paths = config["paths"]
        self.batch_id = self.config["batch_id"]

        self.base_dir = Path(__file__).resolve().parent.parent
        self.staging_directory = (self._resolve_path(paths["staging_directory"]) / self.batch_id)
        self.valid_staged_df_path = Path(self.staging_directory / config["data"]["valid_staging_file"])
        self.invalid_staged_df_path = Path(self.staging_directory / config["data"]["invalid_staging_file"])


        self.df = None
        self.valid_df = None
        self.invalid_df = None

    def _resolve_path(self, path):

        path = Path(path)

        if not path.is_absolute():
            path = self.base_dir / path

        return path

    # ============================================================
    # TRANSFORMATION EXECUTION
    # ============================================================

    def run(self, staged_df):

        self.logger.log_data("Transformation phase started.")

        if staged_df is None or staged_df.empty:
            raise ValueError(
                "No valid records available for Transformation."
            )

        self.df = staged_df.copy()

        # Generate validation and transformation results for each record.
        validation_df = self.df.apply(
            self.validate_and_transform_record,
            axis=1
        )

        # Append the generated columns to the staging DataFrame.
        self.df = pd.concat(
            [self.df, validation_df],
            axis=1
        )

        # Standardise the data types of generated columns.
        self.df[[column.value for column in ValidationColumns]] = (
            self.df[[column.value for column in ValidationColumns]].astype("string")
        )

        # Separate valid and invalid records.
        self._separate_records()

        self.logger.log_data(
            f"Transformation completed | "
            f"Total: {len(self.df)} | "
            f"Valid: {len(self.valid_df)} | "
            f"Invalid: {len(self.invalid_df)}"
        )

        self.logger.log_data(f"Saving valid staged data to: {self.valid_staged_df_path}")
        self.logger.log_data(f"Saving invalid staged data to: {self.invalid_staged_df_path}")
        FileHelper.save_dataframe_to_parquet_file(self.valid_staged_df_path, self.valid_df)
        FileHelper.save_dataframe_to_parquet_file(self.invalid_staged_df_path, self.invalid_df)

        return self.valid_df, self.invalid_df

    def _separate_records(self):

        valid_mask = self.df[ValidationColumns.VALIDATION_STATUS.value].eq(
            ReminderStatus.VALID.value
        )

        self.valid_df = (
            self.df[valid_mask].reset_index(drop=True)
        )

        self.invalid_df = (
            self.df[~valid_mask].reset_index(drop=True)
        )

    # ============================================================
    # REMINDER GENERATION
    # ============================================================
    @staticmethod
    def _phrase_reminder_body(
        main,
        co_borrower,
        description,
        due_date,
        payment_amount,
        template_id
    ):

        # Check mandatory fields.
        # At least one borrower name must be available.
        if (
            (pd.isna(main) and pd.isna(co_borrower))
            or pd.isna(description)
            or pd.isna(due_date)
            or pd.isna(payment_amount)
        ):
            return None

        # Check whether the template ID exists.
        if pd.isna(template_id) or template_id not in {
            template.template_id for template in ReminderTemplate
        }:
            return None

        template = ReminderTemplate.get_message(template_id)

        # Combine available borrower names.
        names = ", ".join(
            name
            for name in [main, co_borrower]
            if pd.notna(name)
        )

        # Format the date and payment amount.
        formatted_date = pd.Timestamp(due_date).strftime("%d/%m/%Y")

        formatted_amount = f"{payment_amount:.2f}"

        # Replace template placeholders.
        reminder = (
            template
            .replace("<SALUTATION>", names)
            .replace("<DESCRIPTION>", description)
            .replace("<DUE DATE>", formatted_date)
            .replace("<PAYMENT AMOUNT>", formatted_amount)
        )

        return reminder

    # ============================================================
    # CONTACT METHOD DETERMINATION
    # ============================================================

    @staticmethod
    def process_mobile_number(mobile):
        if pd.isna(mobile):
            return pd.NA

        return "".join(
            character
            for character in str(mobile)
            if character.isdigit()
        )

    @staticmethod
    def decide_method_of_contact(
            moc,
            email,
            mobile,
            texting_opt_status
    ):

        # Contact values have already been validated in Extraction.
        valid_email = pd.notna(email)
        valid_mobile = pd.notna(mobile)

        # Determine whether the member opted in to texting, all values normalised in extraction to bbe either 0,1,2
        opted_in_to_texting = pd.notna(texting_opt_status) and texting_opt_status == TextOptStatus.OPTED_IN.value

        # No usable contact information.
        if not valid_email and not valid_mobile:
            return None, None

        # Requested Email or Phone.
        if pd.notna(moc) and moc in [MethodOfContact.PHONE.value, MethodOfContact.EMAIL.value]:

            if valid_email:
                return email, MethodOfContact.EMAIL.value

            if valid_mobile and opted_in_to_texting:
                return mobile, MethodOfContact.TEXT.value

        # Requested Text.
        elif pd.notna(moc) and moc == MethodOfContact.TEXT.value:

            if valid_mobile and opted_in_to_texting:
                return mobile, MethodOfContact.TEXT.value

            if valid_email:
                return email, MethodOfContact.EMAIL.value

        # No suitable contact method.
        return None, None

    # ============================================================
    # RECORD-LEVEL VALIDATION
    # ============================================================

    def validate_and_transform_record(self, row):

        # --------------------------------------------------------
        # 1. Generate the reminder.
        # --------------------------------------------------------

        reminder = self._phrase_reminder_body(
            main=row[StagingColumns.MAIN_NAME.value],
            co_borrower=row[StagingColumns.CO_BORROWER_NAME.value],
            description=row[StagingColumns.LOAN_DESCRIPTION.value],
            due_date=row[StagingColumns.DUE_DATE.value],
            payment_amount=row[StagingColumns.PAYMENT_AMOUNT.value],
            template_id=row[StagingColumns.TEMPLATE_ID.value]
        )

        can_be_phrased = reminder is not None

        # --------------------------------------------------------
        # 2. Determine the contact method.
        # --------------------------------------------------------

        contact_information, method_of_contact = (
            self.decide_method_of_contact(
                moc=row[StagingColumns.METHOD_OF_CONTACT.value],
                email=row[StagingColumns.EMAIL.value],
                mobile=row[StagingColumns.MOBILE.value],
                texting_opt_status=row[StagingColumns.TEXT_OPT_STATUS.value]
            )
        )

        can_be_contacted = contact_information is not None

        # --------------------------------------------------------
        # 3. Determine the validation status.
        # --------------------------------------------------------

        if can_be_phrased and can_be_contacted:

            return self._build_valid_record(
                reminder=reminder,
                method_of_contact=method_of_contact,
                email=row[StagingColumns.EMAIL.value],
                mobile=row[StagingColumns.MOBILE.value]
            )

        if not can_be_phrased:

            return self._build_invalid_record(
                status= ReminderStatus.CANNOT_BE_PHRASED.value,
                email=row[StagingColumns.EMAIL.value],
                mobile=row[StagingColumns.MOBILE.value]
            )

        return self._build_invalid_record(
            status= ReminderStatus.CANNOT_BE_CONTACTED.value,
            email=row[StagingColumns.EMAIL.value],
            mobile=row[StagingColumns.MOBILE.value]
        )

    # ============================================================
    # OUTPUT RECORD CONSTRUCTION
    # ============================================================

    def _build_valid_record(
        self,
        reminder,
        method_of_contact,
        email,
        mobile
    ):

        if method_of_contact == MethodOfContact.TEXT.value:

            recipient_email = pd.NA

            recipient_mobile = self.process_mobile_number(mobile)

        else:

            recipient_email = email

            recipient_mobile = pd.NA

        return pd.Series({
            ValidationColumns.VALIDATION_STATUS.value: ReminderStatus.VALID.value,
            ValidationColumns.REMINDER_BODY.value: reminder,
            ValidationColumns.RECIPIENT_EMAIL.value: recipient_email,
            ValidationColumns.RECIPIENT_MOBILE.value: recipient_mobile,
            ValidationColumns.CONTACT_METHOD_USED.value: method_of_contact
        })

    @staticmethod
    def _build_invalid_record(status, email, mobile):

        return pd.Series({
             ValidationColumns.VALIDATION_STATUS.value: status,
            ValidationColumns.REMINDER_BODY.value: pd.NA,
            ValidationColumns.RECIPIENT_EMAIL.value: email,
            ValidationColumns.RECIPIENT_MOBILE.value: mobile,
            ValidationColumns.CONTACT_METHOD_USED.value: pd.NA
        })
