"""Convenient top-level entry point for running the CloudAxis Telemetry Worker."""
import os
import sys

# Ensure backend directory is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.workers.telemetry_worker import main

if __name__ == "__main__":
    main()

