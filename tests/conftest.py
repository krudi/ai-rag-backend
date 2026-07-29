"""Test-wide safeguards that keep heavyweight model warmup disabled."""

import os

os.environ.setdefault("WARMUP_RETRIEVER", "false")
