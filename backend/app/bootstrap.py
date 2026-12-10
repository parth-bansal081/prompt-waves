import argparse
import json
from typing import Optional

import pandas as pd

from app.config import DATA_DIR, settings
from app.db import get_db_connection, init_db


def _latest_snapshot_date() -> str:
    index_path = DATA_DIR / "prices" / "^NSEI.csv"
    if not index_path.exists():
        raise FileNotFoundError(f"Local index price file not found: {index_path}")

    dates = pd.read_csv(index_path, usecols=["date"])["date"].dropna()
    if dates.empty:
        raise ValueError(f"Local index price file has no dates: {index_path}")
    return str(dates.max())


def seed_local_snapshot(as_of: Optional[str] = None) -> dict:
    settings.PRICE_DATA_MODE = "local"
    init_db()

    from app.ingest.load_local_dataset import ingest_local_dataset

    ingestion = ingest_local_dataset()
    if ingestion["errors"]:
        raise RuntimeError(f"Local ingestion reported {ingestion['errors']} errors")

    conn = get_db_connection()
    try:
        document_count = int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
    finally:
        conn.close()
    if document_count == 0:
        raise RuntimeError("Local ingestion completed without loading any documents")

    from app.forecast.baseline import load_baseline, train_baseline

    metrics = train_baseline(as_of or _latest_snapshot_date())
    model, scaler, _ = load_baseline()
    if model is None or scaler is None:
        raise RuntimeError("Baseline training finished without producing model artifacts")

    conn = get_db_connection()
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()

    return {
        "documents": document_count,
        "chunks": ingestion["total_chunks"],
        "baseline_test_brier": metrics["test"]["brier"],
        "baseline_test_base_rate_brier": metrics["test"]["brier_base_rate"],
        "baseline_test_samples": metrics["n_test"],
        "baseline_test_period": metrics["test_date_range"],
        "price_snapshot_as_of": as_of or _latest_snapshot_date(),
    }


def precompute(as_of: Optional[str] = None) -> dict:
    from app.pipeline import precompute_forecasts

    return precompute_forecasts(as_of)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed local data, train the baseline, or precompute forecasts.")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--seed", action="store_true", help="Ingest the bundled local corpus and train the baseline")
    actions.add_argument("--precompute", action="store_true", help="Run LLM-backed analysis for the configured universe")
    actions.add_argument("--all", action="store_true", help="Seed and train, then run LLM-backed analysis")
    parser.add_argument("--as-of", help="ISO date for baseline training or forecast analysis")
    args = parser.parse_args()

    result = {}
    if args.seed or args.all:
        result["seed"] = seed_local_snapshot(args.as_of)
    if args.precompute or args.all:
        result["precompute"] = precompute(args.as_of)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
