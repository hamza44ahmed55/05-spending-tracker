#!/usr/bin/env python3
"""Entry point: python3 spend.py <command> [options]"""
import sys

from spending.cli import main

if __name__ == "__main__":
    sys.exit(main())
