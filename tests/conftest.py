"""pytest configuration for the tests/ package.

pawpal_system.py lives at the project root, one level above this folder. By
default pytest puts the *test file's* directory on sys.path, which would be
tests/ — so a bare ``import pawpal_system`` would fail. This adds the project
root to sys.path so the tests can import the module under test directly.
"""
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
