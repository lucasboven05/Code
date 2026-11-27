# data/raw — IMMUTABLE raw datasets

Rules:
1. Files here are exactly as downloaded/exported. Never edit, re-save or "clean" them. Corrections happen in `data/processed/` via code.
2. Each file gets a manifest entry in `data/manifest/` (provider, symbol, instrument type, date range, timeframe, time zone, volume type, adjustments, SHA-256, download date, licence note).
3. After ingestion, set files read-only (`chmod a-w`).
4. Raw files are git-ignored (licensing and size). The manifest + the download/ingest script are what make the dataset reproducible.
5. Do not place broker credentials, account numbers or statements here.
