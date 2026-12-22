"""Test package. Every test runs against the tracked fixture user layer (tests/fixtures/user_layer), never the real
user/ folder: a contributor's own profile, rules and tracks must not change test results, and a fresh clone
(no user/ at all) must pass. Set AIJOB_TEST_REAL_USER=1 to run against the real user layer on purpose."""
import os
from pathlib import Path

if not os.environ.get("AIJOB_TEST_REAL_USER"):
    os.environ["AIJOB_USER_DIR"] = str(Path(__file__).resolve().parent / "fixtures" / "user_layer")
