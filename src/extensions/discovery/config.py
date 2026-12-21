"""Shared configuration for the X02 semantic discovery extension."""

from __future__ import annotations

from pathlib import Path

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384
INDEX_VERSION = "1.0.0"
COLLECTION_NAME = "sctp_documents_v1"
MAX_CHUNK_CHARS = 1300
CHUNK_OVERLAP_CHARS = 180

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = PROJECT_ROOT / "outputs" / "extensions" / "discovery" / "index_manifest.json"
EVALUATION_PATH = PROJECT_ROOT / "outputs" / "extensions" / "discovery" / "evaluation_report.json"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "extensions" / "discovery" / "qdrant_local"
DEFAULT_MODEL_CACHE = PROJECT_ROOT / "data" / "extensions" / "discovery" / "model_cache"
LOCAL_MODEL_DIR = DEFAULT_MODEL_CACHE / "bge-small-en-v1.5"
LOCAL_MODEL_FILE = LOCAL_MODEL_DIR / "model_optimized.onnx"
DB_LOCK_PATH = PROJECT_ROOT / "data" / "extensions" / "discovery" / "qdrant_local.owner.json"


def utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def stable_json(payload) -> str:
    import json

    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
