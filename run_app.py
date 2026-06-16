#!/usr/bin/env python3
"""Launcher for Batch Remux Tool GUI.

Usage: python run_app.py [--mock]
"""
import sys
import argparse
import os

# ensure repo root (so `src` imports work)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from src.main_window import MainWindow
from src.config import Config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true", help="Run eac3to in mock mode")
    args = parser.parse_args()

    config = Config.load()

    app = QApplication(sys.argv)
    w = MainWindow(config, mock_eac3to=args.mock)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
