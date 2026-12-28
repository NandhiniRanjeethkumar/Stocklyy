"""
config.py
=========
Shared constants, directory paths, chronological fold definitions, and
governance locks for the Stockly Risk Analysis Agent (Task 15.2).
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

RANDOM_SEED: int = 42
TRADING_DAYS_PER_YEAR: float = 252.0
MAX_ALLOWED_DEV_DATE: str = "2022-06-24"
PURGE_2_START_DATE: str = "2022-06-27"
TEST_START_DATE: str = "2022-07-04"
HORIZONS: Tuple[int, ...] = (5, 21)

RISK_AGENT_DIR: Path = Path(__file__).resolve().parent
BACKEND_DIR: Path = RISK_AGENT_DIR.parents[1]
PROJECT_ROOT: Path = BACKEND_DIR.parent

TASK_12_38_DIR: Path = (
    BACKEND_DIR
    / "ml"
    / "technical_agent"
    / "experiments"
    / "task12_38_dataset_expansion"
)
TASK_12_38_VALIDATED_DIR: Path = TASK_12_38_DIR / "validated"

DATA_DIR: Path = RISK_AGENT_DIR / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
MANIFESTS_DIR: Path = RISK_AGENT_DIR / "manifests"
REPORTS_DIR: Path = RISK_AGENT_DIR / "reports"

# Expanding chronological walk-forward folds aligned with Task 12.39 / 12.40 / 12.43
TRAIN_MIN_DATE: str = "2012-01-02"
WF_FOLDS: List[Dict[str, str]] = [
    {
        "fold": "WF-Fold 1",
        "train_start": TRAIN_MIN_DATE,
        "val_start": "2017-07-17",
        "val_end": "2019-04-08",
    },
    {
        "fold": "WF-Fold 2",
        "train_start": TRAIN_MIN_DATE,
        "val_start": "2019-04-16",
        "val_end": "2020-12-31",
    },
    {
        "fold": "WF-Fold 3",
        "train_start": TRAIN_MIN_DATE,
        "val_start": "2021-01-08",
        "val_end": "2022-06-24",
    },
]

SECTOR_INDEX_MAP: Dict[str, str] = {
    "Financial Services": "^NSEBANK",
    "Information Technology": "^CNXIT",
    "Healthcare": "^CNXPHARMA",
    "Automobile and Auto Components": "^CNXAUTO",
    "Fast Moving Consumer Goods": "^CNXFMCG",
    "Oil Gas & Consumable Fuels": "^CNXENERGY",
    "Metals & Mining": "^CNXMETAL",
    "Construction": "^CNXINFRA",
    "Capital Goods": "^CNXINFRA",
    "Power": "^CNXINFRA",
    "Services": "^CNXINFRA",
    "Realty": "^CNXREALTY",
}

SYMBOL_FALLBACK_SECTOR: Dict[str, str] = {
    "ACC.NS": "^CNXINFRA",
    "AUROPHARMA.NS": "^CNXPHARMA",
    "BHEL.NS": "^CNXINFRA",
    "DABUR.NS": "^CNXFMCG",
    "HEROMOTOCO.NS": "^CNXAUTO",
    "HINDPETRO.NS": "^CNXENERGY",
    "INDUSINDBK.NS": "^NSEBANK",
    "INDUSTOWER.NS": "^CNXINFRA",
    "LUPIN.NS": "^CNXPHARMA",
    "NMDC.NS": "^CNXMETAL",
    "SAIL.NS": "^CNXMETAL",
    "SHREECEM.NS": "^CNXINFRA",
    "UPL.NS": "^NSEI",
    "YESBANK.NS": "^NSEBANK",
    "ZEEL.NS": "^NSEI",
}
