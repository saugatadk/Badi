"""Keeps tests away from real data and real services, whatever is in the local .env file.

These assignments run before anything imports backend.config.
"""

import os

TEST_TOKEN = "test-operator-token"

os.environ["FALKORDB_HOST"] = os.environ.get("BADI_TEST_FALKORDB_HOST", "localhost")
os.environ["FALKORDB_PORT"] = os.environ.get("BADI_TEST_FALKORDB_PORT", "6379")
os.environ["FALKORDB_PASSWORD"] = ""
os.environ["FALKORDB_GRAPH"] = f"badi_test_{os.getpid()}"
os.environ["BADI_OPERATOR_TOKEN"] = TEST_TOKEN
os.environ["BADI_CORS_ORIGINS"] = ""
os.environ["GEMINI_API_KEY"] = ""
