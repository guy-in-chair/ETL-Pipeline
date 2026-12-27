
import logging


class ETLLogger:

    def __init__(self, config, batch_id):

        self.config = config
        self.batch_id = batch_id

        self.data_logger = None
        self.error_logger = None

        self.handlers = []

        self.configure_loggers()


    def configure_loggers(self):

        log_config = self.config["logging"]

        # Create directories
        log_directory = log_config["directories"]["info"]
        error_directory = log_config["directories"]["error"]

        log_directory.mkdir(parents=True, exist_ok=True)
        error_directory.mkdir(parents=True, exist_ok=True)

        # Generate common filename
        filename = (
            f"{log_config['filename_prefix']}_{self.batch_id}.log"
        )

        # Create formatter
        formatter = logging.Formatter(
            fmt=log_config["format"],
            datefmt=log_config["date_format"]
        )

        # Data quality logger
        self.data_logger = logging.getLogger(
            f"payment_reminders_etl.data.{self.batch_id}"
        )

        self.data_logger.setLevel(log_config["level"])
        self.data_logger.propagate = False

        # Error logger
        self.error_logger = logging.getLogger(
            f"payment_reminders_etl.errors.{self.batch_id}"
        )

        self.error_logger.setLevel(logging.ERROR)
        self.error_logger.propagate = False

        # Create file handlers
        data_handler = logging.FileHandler(
            log_directory / filename,
            encoding="utf-8"
        )

        error_handler = logging.FileHandler(
            error_directory / filename,
            encoding="utf-8"
        )

        # Apply formatting
        data_handler.setFormatter(formatter)
        error_handler.setFormatter(formatter)

        # Attach handlers
        self.data_logger.addHandler(data_handler)
        self.error_logger.addHandler(error_handler)

        self.handlers = [
            data_handler,
            error_handler
        ]


    def log_data(self, message):

        self.data_logger.info(message, stacklevel=2)


    def log_warning(self, message):

        self.data_logger.warning(message, stacklevel=2)


    def log_error(self, message):

        self.error_logger.error(message, stacklevel=2)


    def log_exception(self, message):

        self.error_logger.exception(message, stacklevel=2)


    def close(self):

        for logger, handler in [
            (self.data_logger, self.handlers[0]),
            (self.error_logger, self.handlers[1])
        ]:

            logger.removeHandler(handler)
            handler.close()


