"""Entry point for Batch Remux Tool GUI"""
import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.main_window import MainWindow
from src.config import Config


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock-eac3to", action="store_true", help="Use mocked eac3to output for development/tests")
    args = parser.parse_args(argv)

    app = QApplication([])
    cfg = Config.load()
    mw = MainWindow(config=cfg, mock_eac3to=args.mock_eac3to)
    mw.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
