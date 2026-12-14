"""Isolated test database: never use development or corporate test evidence."""
import os
import tempfile

TEST_DIR = tempfile.TemporaryDirectory(prefix="edit-qa-tests-")
os.environ["QA_DATA_DIR"] = TEST_DIR.name
os.environ["QA_ADMIN_PASSWORD"] = "offline-testing-admin-password"
