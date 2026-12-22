"""Runtime configuration, read from the environment and an optional project-root .env file.

Read these as ``config.NAME`` rather than importing the names, so that a single
place controls each value.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATASET_FILE = BASE_DIR / "data" / "trishuli_flood_dataset.json"
FRONTEND_DIR = BASE_DIR / "frontend"

FALKORDB_HOST: str = os.getenv("FALKORDB_HOST", "localhost")
FALKORDB_PORT: int = int(os.getenv("FALKORDB_PORT", "6379"))
FALKORDB_PASSWORD: str | None = os.getenv("FALKORDB_PASSWORD") or None
FALKORDB_GRAPH: str = os.getenv("FALKORDB_GRAPH", "badi_trishuli_graph")

# Shared secret required by every endpoint that writes. Writes are refused while it is empty.
OPERATOR_TOKEN: str = os.getenv("BADI_OPERATOR_TOKEN", "").strip()

# Extra browser origins allowed to call the API. The bundled UI is same-origin and needs none.
CORS_ORIGINS: list[str] = [o.strip() for o in os.getenv("BADI_CORS_ORIGINS", "").split(",") if o.strip()]

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip()
