# Batch 16 - Task 8: Chunked Claims Processor

Processes 250,000 prescription claims in chunks of 10,000 rows.
Author: Darshana.K | Mentor: MadhanPrasad Mathivanan

## Setup (Windows)

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item config\settings.example.ini config\settings.ini

Create the PostgreSQL user and database named in settings.ini.

## Run

    python src\generate_sample_claims.py
    python src\chunked_claims_processor.py

## Outputs

- Table: stg_claims_territory_summary
- Rejected rows: output/quarantined_claims.csv
- Log: logs/chunked_processor.log

## Notes

- Falls back to SQLite (data/pharma_ops.db) if PostgreSQL is unavailable.
- A row failing several rules gets the first reason: quantity, rebate, territory.
- Price bands for Immunology and Neurology are assumed.
- tracemalloc reports traced Python memory, not total process memory.

## Memory-Safe Processing Features

- Generator-based CSV chunk streaming.
- Configurable chunk size of 10,000 rows.
- Memory monitoring using tracemalloc.
- Execution-time tracking using time.perf_counter().
- Invalid record quarantine and validation.
- Territory-wise and drug-wise sales aggregation.