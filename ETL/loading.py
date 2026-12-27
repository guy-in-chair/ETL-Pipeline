import pyodbc

from Domain.columns import StagingColumns, TransformedColumns


class Loading:

    def __init__(self, config, logger):

        self.config = config
        self.logger = logger

        self.database_config = self.config["database"]

        # Construct database connection string.
        self.connection_string = (
            f"DRIVER={{{self.database_config['driver']}}};"
            f"SERVER={self.database_config['server']};"
            f"DATABASE={self.database_config['name']};"
            f"Trusted_Connection={'Yes' if self.database_config['trusted_connection'] else 'No'};"
            f"Encrypt={'Yes' if self.database_config['encrypt'] else 'No'};"
            f"TrustServerCertificate={'Yes' if self.database_config['trust_server_certificate'] else 'No'};"
        )

        self.batch_id = self.config["batch_id"]
        self.transformed_df = None

    def run(self, transformed_df):

        self.logger.log_data("Loading phase started.")

        if transformed_df is None or transformed_df.empty:
            raise ValueError(
                "No valid records available for database loading."
            )

        self.transformed_df = transformed_df.copy()

        if StagingColumns.SOURCE_ROW_ID.value in self.transformed_df.columns:

            self.transformed_df[StagingColumns.SOURCE_ROW_ID.value] = range(
                1, len(self.transformed_df) + 1
            )

        else:

            self.transformed_df.insert(
                0,
                StagingColumns.SOURCE_ROW_ID.value,
                range(1, len(transformed_df) + 1)
            )

        self.transformed_df = self.transformed_df[[column.value for column in TransformedColumns]]

        records_json = self.transformed_df.to_json(
            orient="records",
            date_format="iso"
        )

        conn = None
        cursor = None

        try:
            # Establish database connection.
            conn = pyodbc.connect(self.connection_string)

            cursor = conn.cursor()

            # Execute stored procedure.
            cursor.execute(
                f"""
                    EXEC {self.database_config['stored_procedure']}
                        @RecordsJson = ?,
                        @BatchId = ?
                    """,
                records_json,
                self.batch_id
            )

            # Retrieve stored procedure result.
            result = cursor.fetchone()

            if result is None:
                raise RuntimeError(
                    "Stored procedure did not return a result."
                )

            # Commit transaction.
            conn.commit()

            # Log loading statistics.
            self.logger.log_data(
                f"Input records: {result.InputRecordCount}"
            )
            self.logger.log_data(
                f"Applications inserted: {result.ApplicationsInserted}"
            )
            self.logger.log_data(
                f"Applications updated: {result.ApplicationsUpdated}"
            )
            self.logger.log_data(
                f"Contacts inserted: {result.ContactsInserted}"
            )
            self.logger.log_data(
                f"Relationships closed: {result.RelationshipsClosed}"
            )
            self.logger.log_data(
                f"Relationships inserted: {result.RelationshipsInserted}"
            )
            self.logger.log_data(
                f"Reminders inserted: {result.RemindersInserted}"
            )

            self.logger.log_data("Loading phase completed successfully.")

        except Exception as e:

            if conn is not None:
                conn.rollback()

            self.logger.log_error(f"Database loading failed: {e}")

            raise

        finally:

            if cursor is not None:
                cursor.close()

            if conn is not None:
                conn.close()