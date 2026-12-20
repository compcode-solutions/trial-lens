#!/bin/sh
# Loads the saved records (safe to repeat: a record is replaced, not doubled), then serves.
# One worker: the daily question cap counts in memory.
set -e
python -m trials.ingest data/raw/*/*.json
exec uvicorn trials.api:app --host 0.0.0.0 --port 8000 --workers 1
