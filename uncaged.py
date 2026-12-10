#!/usr/bin/env python3
"""Run uncaged from a clone: python3 uncaged.py"""
import sys

if sys.version_info < (3, 9):
    sys.exit("uncaged needs Python 3.9 or newer.")

import os  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from uncaged.cli import main  # noqa: E402

sys.exit(main())
