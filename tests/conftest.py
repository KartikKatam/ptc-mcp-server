"""Pytest configuration for PTC server hardening tests."""
import sys
from pathlib import Path

# Add server dir to path so imports resolve
SERVER_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(SERVER_DIR))
