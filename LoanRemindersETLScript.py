import yaml
from pathlib import Path
from datetime import datetime

from logger_config import ETLLogger
from ETL.extraction import Extraction
from ETL.transformation import Transformation
from ETL.loading import Loading


BASE_DIR = Path(__file__).resolve().parent


def generate_batch_id():

    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def load_config():

    config_path = BASE_DIR / "config.yaml"

    with open(config_path, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    if not isinstance(config, dict):
        raise ValueError("Invalid configuration file.")

    if "paths" not in config or "logging" not in config:
        raise ValueError("Configuration is missing required sections.")

    # Resolve paths against project directory
    for key, path in config["paths"].items():
        config["paths"][key] = BASE_DIR / Path(path)

    # Resolve logging directories against project directory
    for key, path in config["logging"]["directories"].items():
        config["logging"]["directories"][key] = BASE_DIR / Path(path)

    return config


def main():

    # 1. Load configuration
    config = load_config()

    # 2. Generate unique batch ID
    batch_id = generate_batch_id()
    config["batch_id"] = batch_id

    etl_logger = None

    try:

        # 3. Initialize logger
        etl_logger = ETLLogger(config, batch_id)

        etl_logger.log_data(
            f"ETL PIPELINE STARTED | Batch: {batch_id}"
        )

        # 4. Initialize ETL phases
        extraction = Extraction(config, etl_logger)
        transformation = Transformation(config, etl_logger)
        loading = Loading(config, etl_logger)

        # 5. Execute pipeline
        staged_data = extraction.run()
        valid_staged_data, invalid_staged_data = (
            transformation.run(staged_data)
        )
        loading.run(valid_staged_data)

        etl_logger.log_data(
            f"ETL PIPELINE COMPLETED | Batch: {batch_id}"
        )

    except Exception:

        if etl_logger is not None:
            etl_logger.log_exception(
                f"ETL PIPELINE FAILED | Batch: {batch_id}"
            )

        raise

    finally:

        # 6. Close logging handlers
        if etl_logger is not None:
            etl_logger.close()


if __name__ == "__main__":
    main()
