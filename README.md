# Reminder-ETL-Pipeline
ETL pipeline for Extracting loan data under a batch of accounts, Transforming the data into reminders sent out towards the loan and Loading the generated reminders into a database for business operation purposes.

# Payment Reminders ETL Pipeline

A Python-based ETL pipeline that extracts loan payment data from CSV files, performs data-quality checks, generates payment reminder messages, determines the appropriate contact method, and loads valid records into a SQL Server database.

## Overview

The Payment Reminders ETL Pipeline automates the preparation of loan payment reminder records for downstream communication.

The pipeline processes source data through three stages:

1. **Extraction** – Reads loan application data from a CSV file, validates the source structure, profiles the data, and identifies invalid records.
2. **Transformation** – Generates reminder messages, determines the appropriate recipient and contact method, and separates valid records from records that cannot be processed.
3. **Loading** – Serializes the transformed records and loads them into SQL Server through a stored procedure.

The project is designed around a modular class-based structure, with configuration-driven paths and settings, batch-specific output directories, and structured logging.

## ETL Workflow

```text
          Source CSV
              |
              v
       +--------------+
       |  Extraction  |
       +--------------+
              |
       Data validation
       Data profiling
       Data cleaning
              |
              v
       Staged DataFrame
              |
              v
       +----------------+
       | Transformation |
       +----------------+
              |
       Generate reminder
       Select contact method
       Validate recipient
              |
        +-----+-----+
        |           |
        v           v
   Valid Records  Invalid Records
        |
        v
   +---------+
   | Loading |
   +---------+
        |
        v
    SQL Server
```

## Features

### 1. Extraction

- Validates source file availability and accessibility.
- Checks CSV headers and source structure before processing records.
- Reads source fields as strings to reduce unintended type inference.
- Captures source file metadata, including file size and SHA-256 checksum.
- Assigns source row identifiers for record traceability.
- Profiles missing values, duplicate business keys, categorical fields, numeric values, dates, and contact information.
- Validates email addresses and mobile numbers.
- Preserves invalid records in separate data-quality reports.
- Converts cleaned source data into a standardized staging DataFrame.
- Saves staged data in Parquet format.

**Business key:** `AccountNumber`, `LoanId`, and `ApplicationId`.

**Contact validation:** Email addresses are validated using `email-validator`, and mobile numbers are validated using `phonenumbers`.

### 2. Transformation

- Generates payment reminder messages using predefined templates.
- Formats due dates and payment amounts for reminder messages.
- Determines whether a record can be phrased and whether the member can be contacted.
- Selects the appropriate contact method based on the requested method, available contact details, and texting opt-in status.
- Normalizes Phone and Email contact requests to Email where possible.
- Uses Text only when a valid mobile number is available and the member has opted in.
- Separates records into valid and invalid datasets.
- Saves both datasets as batch-specific Parquet files.

**Reminder templates:**

| Template ID | Reminder timing |
|---|---|
| 1 | Seven days before the due date |
| 2 | One day before the due date |
| 3 | One day after the due date |

**Record validation outcomes:**

| Status | Description |
|---|---|
| Valid Reminder | Reminder can be generated and the member can be contacted. |
| Reminder Cannot be Phrased | Required information for generating the reminder is unavailable or invalid. |
| Member cannot be contacted | No suitable contact method is available. |

### 3. Loading

- Receives valid transformed records.
- Selects the columns required by the SQL loading process.
- Serializes records into JSON.
- Connects to SQL Server using `pyodbc`.
- Executes the configured stored procedure using parameterized inputs.
- Passes the batch identifier alongside the transformed records.
- Commits successful operations and rolls back when an exception occurs.
- Logs loading results and errors.

The SQL Server stored procedure is responsible for processing the incoming records according to the target database schema.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | ETL implementation |
| Pandas | Data manipulation and validation |
| PyArrow | Parquet file processing |
| PyYAML | Configuration management |
| PyODBC | SQL Server connectivity |
| SQL Server | Target database |
| email-validator | Email address validation |
| phonenumbers | Mobile number validation |
| Logging | Batch-level execution and error logging |
| Pytest | Automated testing |

## Project Structure

The project follows a modular structure. The following is a high-level representation; individual files may evolve as development continues.

```text
Reminder-ETL-Pipeline/
│
├── Data/
│   ├── Source/
│   │   └── LoanApplicationData.csv
│   │
│   ├── Staging/
│   │   └── {batch_id}/
│   │       ├── StagedDataFrame.parquet
│   │       ├── ValidStagedDataFrame.parquet
│   │       └── InvalidStagedDataFrame.parquet
│   │
│   └── Reports/
│       └── {batch_id}/
│           └── Data quality reports
│
├── Domain/
│   ├── columns.py
│   ├── enums.py
│   └── templates.py
│
├── ETL/
│   ├── extraction.py
│   ├── transformation.py
│   └── loading.py
│
├── Helpers/
│   └── FileHelper.py
│
├── Logs/
├── ErrorLogs/
├── Tests/
│
├── logger_config.py
├── LoanRemindersETLScript.py
├── config.yaml
└── README.md
```

## Installation and Setup

### Prerequisites

- Python 3.10 or later
- Microsoft SQL Server
- Microsoft ODBC Driver 17 for SQL Server
- Git

### 1. Clone the repository

```bash
git clone <repository-url>
cd Reminder-ETL-Pipeline
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate the environment:

**Windows:**

```bash
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install pandas pyarrow pyyaml pyodbc email-validator phonenumbers pytest
```

### 4. Configure the pipeline

Update the YAML configuration file with the required settings:

- Source CSV location.
- Staging and reports directories.
- Batch-specific output filenames.
- Logging directories and formatting.
- SQL Server connection details.
- Stored procedure configuration.
- Contact validation settings.

Do not commit database credentials or other sensitive configuration values to the repository.

### 5. Prepare the SQL Server database

Create the target database and the stored procedure expected by the loading module.

The loading process invokes:

`dbo.usp_LoadPaymentReminders`

The procedure accepts the transformed records as JSON together with the batch identifier. Its expected parameters and target table schema must match the Python loading implementation.

## Running the Pipeline

Ensure that the source CSV and configuration are in place, then execute the main script:

```bash
python LoanRemindersETLScript.py
```

The main script orchestrates the ETL phases:

1. Initialize the batch and logger.
2. Execute extraction.
3. Pass the staged DataFrame to transformation.
4. Pass valid transformed records to loading.
5. Log execution results and errors.

## Batch Processing and Output

Each execution uses a unique batch identifier in the format:

`YYYYMMDD_HHMMSS_%f`

Batch-specific directories keep the output of individual executions separate.

Example:

```text
Data/
├── Staging/
│   └── 20261222_120000_123456/
│       ├── StagedDataFrame.parquet
│       ├── ValidStagedDataFrame.parquet
│       └── InvalidStagedDataFrame.parquet
│
└── Reports/
    └── 20261222_120000_123456/
        ├── InvalidDueDates.parquet
        ├── InvalidOpenDates.parquet
        └── duplicatekeys.parquet
```

The exact reports generated depend on the data-quality issues identified during extraction.

## Logging

The pipeline uses a centralized `ETLLogger` to maintain separate data and error logs.

- **Data logs:** Record execution progress, processing statistics, and important events.
- **Error logs:** Capture exceptions and error-related information.

Log files are organized by batch identifier to make individual executions easier to investigate.

## Testing

Automated tests are maintained under the `Tests/` directory.

Run the test suite using:

```bash
pytest
```

## Project Goals

This project demonstrates practical ETL development concepts, including:

- Building a modular Python ETL application.
- Working with Pandas DataFrames.
- Implementing data-quality validation and profiling.
- Handling missing, malformed, and duplicate data.
- Using Parquet for intermediate data storage.
- Managing batch-specific processing and logging.
- Applying configuration-driven development.
- Integrating Python applications with SQL Server.
- Writing maintainable, testable data-processing code.

## Future Improvements

Potential areas for further development include:

- Improved batch execution tracking and audit logging.
- More comprehensive integration tests against SQL Server.
- Performance improvements for larger source datasets.
- Enhanced monitoring and failure recovery.
- Automated scheduling and pipeline orchestration.

---

**Project:** Reminder-ETL-Pipeline  
**Primary language:** Python  
**Pipeline type:** Batch ETL  
**Source:** CSV  
**Intermediate storage:** Parquet  
**Target:** Microsoft SQL Server
