import csv
import hashlib
from datetime import datetime

class FileHelper:

    @staticmethod
    def verify_file(file_path, logger):

        logger.log_data(f"Verifying source file: {file_path}")

        if not file_path.exists():
            logger.log_error(f"File does not exist: {file_path}")
            raise FileNotFoundError(file_path)

        if file_path.stat().st_size == 0:
            logger.log_error("Source file is empty.")
            raise ValueError("Source file contains no data.")

        try:
            with open(file_path, "r", encoding="utf-8-sig", newline=""):
                pass

        except (PermissionError, OSError):
            logger.log_exception("Unable to access source file.")
            raise

        logger.log_data("File verification successful.")

    @staticmethod
    def verify_csv_header(file_path, required_columns, logger):

        logger.log_data("Verifying CSV header.")

        try:
            with open(
                file_path, "r", encoding="utf-8-sig", newline=""
            ) as file:
                reader = csv.reader(file, strict=True)
                headers = next(reader, None)

        except Exception:
            logger.log_exception("Failed to read CSV header.")
            raise

        if not headers:
            logger.log_error("CSV header is missing.")
            raise ValueError("CSV does not contain a header.")

        if any(not column.strip() for column in headers):
            logger.log_error("CSV contains blank column names.")
            raise ValueError("Blank column names detected.")

        if any(column != column.strip() for column in headers):
            logger.log_error("Whitespace detected in column names.")
            raise ValueError("Invalid whitespace in column names.")

        if len(headers) != len(set(headers)):
            logger.log_error("CSV contains duplicate column names.")
            raise ValueError("Duplicate column names detected.")

        missing_columns = [
            column for column in required_columns
            if column not in headers
        ]

        if missing_columns:
            logger.log_error(
                f"Missing required columns: {missing_columns}"
            )
            raise ValueError(
                f"Source CSV is missing columns: {missing_columns}"
            )

        unexpected_columns = [
            column for column in headers
            if column not in required_columns
        ]

        if unexpected_columns:
            logger.log_warning(
                f"Unexpected columns detected: {unexpected_columns}"
            )

        logger.log_data(
            f"CSV header verification successful | Columns: {len(headers)}"
        )

        return headers

    @staticmethod
    def capture_source_metadata(file_path, batch_id, logger):

        logger.log_data("Capturing source file metadata.")

        # Retrieve file system metadata
        file_stat = file_path.stat()

        # Generate SHA-256 checksum
        sha256 = hashlib.sha256()

        with open(file_path, "rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                sha256.update(chunk)

        # Store metadata
        source_metadata = {
            "file_name": file_path.name,
            "file_path": str(file_path),
            "file_size_bytes": file_stat.st_size,
            "last_modified": datetime.fromtimestamp(
                file_stat.st_mtime
            ).astimezone().isoformat(),
            "extraction_timestamp": datetime.now().astimezone().isoformat(),
            "batch_id": batch_id,
            "file_checksum": sha256.hexdigest()  #Unique code for the files' contents
        }

        # Log metadata
        for key, value in source_metadata.items():
            logger.log_data(f"Source metadata | {key}: {value}")

        logger.log_data("Source file metadata captured successfully.")

    @staticmethod
    def save_dataframe_to_parquet_file(path, df):

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )
        df.to_parquet(
            path,
            index=False
        )