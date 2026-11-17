"""CloudAxis Backend Automated Test Runner.

Runs all test suites against isolated in-memory SQLite with StaticPool,
guaranteeing zero writes to backend/cloudaxis.db.
"""
from __future__ import annotations

import os
import sys
import time
import unittest

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

DEV_DB = os.path.join(BACKEND_DIR, "cloudaxis.db")


def main() -> int:
    print("=" * 70)
    print("CLOUDAXIS BACKEND TEST SUITE RUNNER")
    print("=" * 70)

    # Record baseline state of development database
    dev_db_exists = os.path.exists(DEV_DB)
    baseline_mtime = os.path.getmtime(DEV_DB) if dev_db_exists else None
    baseline_size = os.path.getsize(DEV_DB) if dev_db_exists else None

    print(f"Base Directory: {BACKEND_DIR}")
    if dev_db_exists:
        print(f"Dev Database:   {DEV_DB} (size={baseline_size} bytes, mtime={baseline_mtime})")
    else:
        print("Dev Database:   Not present")

    tests_dir = os.path.join(BACKEND_DIR, "tests")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py")

    count = suite.countTestCases()
    print(f"Discovered {count} test cases across suites in {tests_dir}")
    print("-" * 70)

    start_time = time.time()
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    elapsed = time.time() - start_time

    print("-" * 70)
    print(f"Tests Run:      {result.testsRun}")
    print(f"Passed:         {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures:       {len(result.failures)}")
    print(f"Errors:         {len(result.errors)}")
    print(f"Time Taken:     {elapsed:.2f}s")

    # Verify development database integrity
    if dev_db_exists:
        current_mtime = os.path.getmtime(DEV_DB)
        current_size = os.path.getsize(DEV_DB)
        if current_mtime != baseline_mtime or current_size != baseline_size:
            print("CRITICAL ERROR: backend/cloudaxis.db was touched during test execution!")
            return 1
        print("Database Check: PASSED (cloudaxis.db was completely untouched)")

    print("=" * 70)

    if result.wasSuccessful():
        print("ALL BACKEND TESTS PASSED SUCCESSFULLY!")
        return 0
    else:
        print("BACKEND TESTS FAILED.")
        return 1


if __name__ == "__main__":
    sys.exit(main())

