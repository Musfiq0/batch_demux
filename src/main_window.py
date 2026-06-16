"""MainWindow for Batch Remux Tool - clean consolidated implementation.

Provides a single, consistent MainWindow implementation with no
duplicated methods. Focus is on correct scoping so import-time
errors do not occur.
"""

from typing import List, Optional, Dict
import os
import re

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QPushButton,
    QFileDialog,
    QTextEdit,
    QLabel,
    QHBoxLayout,
    QTableView,
    QCheckBox,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QAbstractItemView,
    QComboBox,
    QTabWidget,
    QProgressBar,
    QHeaderView,
    QSplitter,
    QScrollArea,
    QApplication,
)
from PySide6.QtCore import Qt, QTimer, QObject, Signal

from src.config import Config
from src.eac3to_runner import Eac3toRunner
from src.utils.eac3to_parser import parse_eac3to_output
from src.viewmodels.track_table_model import TrackTableModel
from natsort import natsorted
from src.utils.filename_utils import split_ext_keep
from src.viewmodels.job_manager import JobManager
from src.models.entities import Track
from src.utils.sequence_utils import generate_sequential_names
from src.views.drag_select_list import DragSelectListWidget


class JobSignals(QObject):
    """Thread-safe signals for job updates."""
    stdout_received = Signal(str)  # line: str
    stderr_received = Signal(str)  # line: str
    progress_updated = Signal(int, int)  # job_id: int, percent: int
    job_completed = Signal(int, int)  # job_id: int, return_code: int


class MainWindow(QMainWindow):
    """Main application window (consolidated, syntactically-correct).

    This class purposely focuses on being importable and keeping the
    previous behavior surface. It doesn't attempt deep refactors.
    """

    def __init__(self, config: Config, mock_eac3to: bool = False):
        super().__init__()
        # Set window title with mock mode indicator
        if mock_eac3to:
            self.setWindowTitle("Batch Remux Tool - MOCK MODE (Testing Only)")
        else:
            self.setWindowTitle("Batch Remux Tool")
        self.config = config
        self.mock = mock_eac3to

        self.runner = Eac3toRunner(config.eac3to_path, mock=self.mock)
        self.job_manager = JobManager(config.eac3to_path, mock=self.mock)
        self.active_jobs = []  # Track active job controllers for cleanup
        self._processing_selection = False  # Flag to prevent overlapping selection processing
        self._active_detections = []  # Track active eac3to detection processes
        
        # Job queue system for sequential processing
        self._job_queue = []  # Queue of jobs to be processed
        self._current_job = None  # Currently running job
        self._job_widgets = {}  # Map job IDs to UI widgets
        self._next_job_id = 1  # Counter for unique job IDs
        
        # Thread-safe job signals
        self._job_signals = JobSignals()
        self._job_signals.stdout_received.connect(self._on_job_stdout)
        self._job_signals.stderr_received.connect(self._on_job_stderr)
        self._job_signals.progress_updated.connect(self._on_job_progress)
        self._job_signals.job_completed.connect(self._on_job_completed)
        
        # Debounce timer for selection changes
        self._selection_timer = QTimer()
        self._selection_timer.setSingleShot(True)
        self._selection_timer.timeout.connect(self._process_delayed_selection)
        self._pending_selection = None

        # Set modern dark window styling
        self.setStyleSheet("""
            QMainWindow {
                background-color: #000000;
                color: #ffffff;
            }
            
            QTabWidget::pane {
                border: 1px solid #333333;
                border-radius: 6px;
                background-color: #1a1a1a;
                margin-top: -1px;
            }
            
            QTabWidget::tab-bar {
                alignment: left;
            }
            
            QTabBar::tab {
                background-color: #2d2d2d;
                border: 1px solid #333333;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                padding: 8px 16px;
                margin-right: 2px;
                color: #cccccc;
                font-weight: 500;
                min-width: 80px;
            }
            
            QTabBar::tab:selected {
                background-color: #1a1a1a;
                color: #ffffff;
                border-bottom: 1px solid #1a1a1a;
            }
            
            QTabBar::tab:hover:!selected {
                background-color: #404040;
                color: #ffffff;
            }
            
            QPushButton {
                background-color: #404040;
                color: #ffffff;
                border: 2px solid #666666;
                border-radius: 8px;
                padding: 10px 16px;
                font-weight: 600;
                font-size: 10pt;
                min-height: 20px;
            }
            
            QPushButton:hover {
                background-color: #505050;
                border-color: #777777;
                color: #ffffff;
            }
            
            QPushButton:pressed {
                background-color: #606060;
                border-color: #888888;
                color: #ffffff;
            }
            
            QPushButton:disabled {
                background-color: #2d2d2d;
                border-color: #404040;
                color: #888888;
            }
            
            QLabel {
                color: #ffffff;
                font-size: 10pt;
                font-weight: 500;
                font-family: "Segoe UI", "Helvetica", "Arial", sans-serif;
            }
            
            QLineEdit, QTextEdit, QComboBox {
                border: 2px solid #666666;
                border-radius: 6px;
                padding: 8px 12px;
                background-color: #2d2d2d;
                color: #ffffff;
                font-size: 10pt;
                font-weight: 500;
            }
            
            QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
                border-color: #888888;
                outline: none;
                background-color: #404040;
            }
            
            QLineEdit::placeholder {
                color: #999999;
            }
            
            QTextEdit {
                background-color: #0d1117;
                border: 1px solid #404040;
                color: #ffffff;
                selection-background-color: #404040;
                selection-color: #ffffff;
            }
            
            QComboBox {
                background-color: #2d2d2d;
                border: 2px solid #666666;
                border-radius: 6px;
                padding: 6px 12px;
                color: #ffffff;
                font-weight: 500;
            }
            
            QComboBox::drop-down {
                border: none;
                background-color: #505050;
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
                width: 20px;
            }
            
            QComboBox::down-arrow {
                image: none;
                border: 2px solid #ffffff;
                width: 3px;
                height: 3px;
                border-top: none;
                border-right: none;
                margin: 4px;
            }
            
            QComboBox QAbstractItemView {
                border: 2px solid #666666;
                background-color: #404040;
                color: #ffffff;
                selection-background-color: #555555;
                selection-color: #ffffff;
            }
            
            QCheckBox {
                color: #ffffff;
                font-size: 10pt;
                spacing: 8px;
            }
            
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border: 1px solid #555555;
                border-radius: 3px;
                background-color: #2d2d2d;
            }
            
            QCheckBox::indicator:checked {
                background-color: #666666;
                border-color: #777777;
            }
            
            QListWidget {
                border: 1px solid #555555;
                border-radius: 6px;
                background-color: #1a1a1a;
                color: #ffffff;
                font-size: 10pt;
                selection-background-color: #404040;
                selection-color: #ffffff;
            }
            
            QListWidget::item {
                padding: 6px 8px;
                border-bottom: 1px solid #333333;
            }
            
            QListWidget::item:hover {
                background-color: #2d2d2d;
            }
            
            QListWidget::item:selected {
                background-color: #404040;
                color: #ffffff;
            }
            
            QProgressBar {
                border: 1px solid #555555;
                border-radius: 6px;
                background-color: #2d2d2d;
                height: 20px;
                text-align: center;
                color: #ffffff;
                font-weight: 500;
            }
            
            QProgressBar::chunk {
                background-color: #666666;
                border-radius: 5px;
            }
        """)

        central = QWidget()
        self.setCentralWidget(central)
        self._layout = QVBoxLayout(central)
        self._layout.setContentsMargins(12, 12, 12, 12)
        self._layout.setSpacing(12)

        # Add mock mode warning banner if in mock mode
        if mock_eac3to:
            self._create_mock_mode_banner()

        # Add title and toolbar
        self._create_header()

        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.North)
        self._layout.addWidget(self.tabs)

        self._make_source_tab()
        self._make_tracks_tab()
        self._make_preview_tab()
        self._make_jobs_tab()
        self._make_settings_tab()

        # Modern footer with better spacing
        self._create_footer()

        self.selected_playlist: Optional[object] = None
        self.resolved_m2ts: Optional[List[str]] = None

        try:
            self.resize(1470, 945)  # Increased by 5% (1400*1.05=1470, 900*1.05=945)
            self.setMinimumSize(1050, 735)  # Also increase minimum size by 5%
        except Exception:
            pass

    def _create_mock_mode_banner(self):
        """Create a prominent banner to indicate mock mode is active."""
        banner = QWidget()
        banner.setStyleSheet("""
            QWidget {
                background-color: #ffc107;
                border: 2px solid #ff9800;
                border-radius: 6px;
                margin: 0px;
            }
        """)
        
        banner_layout = QHBoxLayout(banner)
        banner_layout.setContentsMargins(16, 12, 16, 12)
        
        # Warning icon (using text)
        icon_label = QLabel("⚠️")
        icon_label.setStyleSheet("font-size: 18pt; color: #d73a49; background: transparent; border: none;")
        
        # Warning text
        text_label = QLabel("MOCK MODE ACTIVE - No files will be extracted! This is for testing only.")
        text_label.setStyleSheet("""
            font-size: 12pt; 
            font-weight: 700; 
            color: #000000; 
            background: transparent; 
            border: none;
        """)
        
        # Instructions
        instruction_label = QLabel("To extract real files, restart without --mock flag")
        instruction_label.setStyleSheet("""
            font-size: 10pt; 
            font-weight: 500; 
            color: #333333; 
            background: transparent; 
            border: none;
        """)
        
        # Layout
        banner_layout.addWidget(icon_label)
        banner_layout.addWidget(text_label)
        banner_layout.addStretch()
        banner_layout.addWidget(instruction_label)
        
        self._layout.addWidget(banner)

    def _create_header(self):
        """Create compact header with title and quick actions."""
        header_frame = QWidget()
        header_frame.setStyleSheet("""
            QWidget {
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-radius: 6px;
            }
        """)
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(10, 6, 10, 6)  # More compact
        
        # Title only (no subtitle for compactness)
        title_label = QLabel("Batch Remux Tool")
        title_label.setStyleSheet("font-size: 12pt; font-weight: 600; color: #ffffff; background: transparent; border: none;")
        
        header_layout.addWidget(title_label)
        header_layout.addStretch()
        
        # Quick action buttons
        quick_save_btn = QPushButton("Quick Save")
        quick_save_btn.setStyleSheet("""
            QPushButton { 
                background-color: #1a472a; 
                border: 2px solid #2ea043; 
                color: #ffffff; 
                font-weight: 500; 
                font-size: 9pt;
                min-height: 24px;
                padding: 4px 10px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #2ea043;
                border-color: #46954a;
            }
        """)
        quick_save_btn.clicked.connect(self.save_config)
        
        header_layout.addWidget(quick_save_btn)
        
        self._layout.addWidget(header_frame)

    def _create_footer(self):
        """Create modern footer with status and actions."""
        footer_frame = QWidget()
        footer_frame.setStyleSheet("""
            QWidget {
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-radius: 6px;
            }
        """)
        footer_layout = QHBoxLayout(footer_frame)
        footer_layout.setContentsMargins(12, 8, 12, 8)  # Reduced padding
        
        # Status section
        status_label = QLabel("Ready")
        status_label.setStyleSheet("color: #cccccc; font-size: 10pt; background: transparent; border: none;")
        footer_layout.addWidget(status_label)
        footer_layout.addStretch()
        
        # Action buttons
        self.save_btn = QPushButton("Save Configuration")
        self.save_btn.setStyleSheet("font-size: 10pt; min-height: 28px; padding: 6px 12px;")
        self.reset_btn = QPushButton("Reset to Defaults")
        self.reset_btn.setStyleSheet("""
            QPushButton { 
                background-color: #cf222e; 
                border-color: #cf222e; 
                font-size: 10pt; 
                min-height: 28px; 
                padding: 6px 12px;
            }
            QPushButton:hover { 
                background-color: #a40e26; 
                border-color: #a40e26; 
            }
        """)
        
        footer_layout.addWidget(self.save_btn)
        footer_layout.addWidget(self.reset_btn)
        
        self._layout.addWidget(footer_frame)
        
        self.save_btn.clicked.connect(self.save_config)
        self.reset_btn.clicked.connect(self.reset_config)

    def _make_source_tab(self):
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(12, 12, 12, 12)
        l.setSpacing(12)
        
        # Directory selection controls (compact, at top)
        dirs_row = QHBoxLayout()
        dirs_row.setSpacing(16)
        
        # Source directory
        src_label = QLabel("Source:")
        src_label.setMinimumWidth(55)
        src_label.setStyleSheet("font-size: 10pt; font-weight: 600; color: #ffffff; background: transparent; border: none;")
        
        self.src_folder_display = QLabel("No folder selected")
        self.src_folder_display.setStyleSheet("""
            QLabel {
                color: #cccccc; 
                font-size: 9pt; 
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 4px 8px;
                min-height: 22px;
            }
        """)
        
        self.src_btn = QPushButton("Browse")
        self.src_btn.setStyleSheet("""
            QPushButton { 
                background-color: #2d2d2d; 
                border: 2px solid #555555; 
                color: #ffffff; 
                font-size: 9pt; 
                font-weight: 500;
                border-radius: 4px;
                padding: 4px 8px;
                min-height: 24px;
                min-width: 70px;
                max-width: 70px;
            }
            QPushButton:hover {
                background-color: #404040;
                border-color: #666666;
            }
            QPushButton:pressed {
                background-color: #555555;
                border-color: #777777;
            }
        """)
        
        # Destination directory
        dst_label = QLabel("Output:")
        dst_label.setMinimumWidth(55)
        dst_label.setStyleSheet("font-size: 10pt; font-weight: 600; color: #ffffff; background: transparent; border: none;")
        
        self.dst_folder_display = QLabel("No folder selected")
        self.dst_folder_display.setStyleSheet("""
            QLabel {
                color: #cccccc; 
                font-size: 9pt; 
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-radius: 4px;
                padding: 4px 8px;
                min-height: 22px;
            }
        """)
        
        self.dst_btn = QPushButton("Browse")
        self.dst_btn.setStyleSheet("""
            QPushButton { 
                background-color: #2d2d2d; 
                border: 2px solid #555555; 
                color: #ffffff; 
                font-size: 9pt; 
                font-weight: 500;
                border-radius: 4px;
                padding: 4px 8px;
                min-height: 24px;
                min-width: 70px;
                max-width: 70px;
            }
            QPushButton:hover {
                background-color: #404040;
                border-color: #666666;
            }
            QPushButton:pressed {
                background-color: #555555;
                border-color: #777777;
            }
        """)
        
        # Scan button
        self.scan_btn = QPushButton("Scan for Media Files")
        self.scan_btn.setStyleSheet("""
            QPushButton { 
                background-color: #1a472a; 
                border: 2px solid #2ea043; 
                color: #ffffff; 
                font-size: 9pt; 
                font-weight: 600; 
                border-radius: 4px;
                padding: 6px 12px;
                min-height: 28px;
            }
            QPushButton:hover {
                background-color: #2ea043;
                border-color: #46954a;
            }
            QPushButton:pressed {
                background-color: #1a7f37;
                border-color: #238636;
            }
        """)
        
        # Add all controls to the row
        dirs_row.addWidget(src_label)
        dirs_row.addWidget(self.src_folder_display, 1)
        dirs_row.addWidget(self.src_btn)
        dirs_row.addSpacing(20)
        dirs_row.addWidget(dst_label)
        dirs_row.addWidget(self.dst_folder_display, 1)
        dirs_row.addWidget(self.dst_btn)
        dirs_row.addSpacing(20)
        dirs_row.addWidget(self.scan_btn)
        
        l.addLayout(dirs_row)

        # Media files list card
        files_card, files_layout = self._create_card("Media Files")
        
        files_info = QLabel("Select media files to process:")
        files_info.setStyleSheet("color: #cccccc; font-size: 10pt; font-weight: 500; background: transparent; border: none;")
        files_layout.addWidget(files_info)
        
        self.playlist_list = DragSelectListWidget()
        self.playlist_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.playlist_list.itemSelectionChanged.connect(self._on_playlist_selected)
        self.playlist_list.setStyleSheet("""
            QListWidget {
                min-height: 160px;
                font-size: 10pt;
                font-weight: 500;
                background-color: #1a1a1a;
                border: 1px solid #555555;
                border-radius: 6px;
                color: #ffffff;
                selection-background-color: #404040;
                selection-color: #ffffff;
            }
            QListWidget::item {
                padding: 6px 10px;
                border-bottom: 1px solid #333333;
                background: transparent;
            }
            QListWidget::item:hover {
                background-color: #2d2d2d;
                color: #ffffff;
            }
            QListWidget::item:selected {
                background-color: #404040;
                color: #ffffff;
            }
        """)
        files_layout.addWidget(self.playlist_list)

        # Selection status (separate from list to avoid overlap)
        self.selection_status = QLabel("")
        self.selection_status.setVisible(False)
        self.selection_status.setStyleSheet("""
            QLabel {
                color: #2ea043; 
                font-size: 10pt; 
                font-weight: 600; 
                background: transparent; 
                border: none;
                padding: 4px 8px;
                border-radius: 4px;
                background-color: rgba(46, 160, 67, 0.1);
            }
        """)
        files_layout.addWidget(self.selection_status)
        
        l.addWidget(files_card)

        # Tools configuration card (bottom section)
        tools_card, tools_layout = self._create_card("Tools & Logging")
        
        # Create two-column layout for tools
        tools_grid = QHBoxLayout()
        
        # Left side - eac3to configuration
        eac3to_section = QVBoxLayout()
        eac3to_label = QLabel("eac3to Path:")
        eac3to_label.setStyleSheet("font-weight: 600; font-size: 10pt; color: #ffffff; background: transparent; border: none;")
        eac3to_section.addWidget(eac3to_label)
        
        eac3to_row = QHBoxLayout()
        self.eac3to_edit = QLineEdit(self.config.eac3to_path or "")
        self.eac3to_edit.setReadOnly(True)
        self.eac3to_edit.setPlaceholderText("Path to eac3to.exe")
        self.eac3to_edit.setStyleSheet("font-size: 9pt; min-height: 22px;")
        self.eac3to_btn = QPushButton("Browse")
        self.eac3to_btn.setStyleSheet("""
            QPushButton { 
                background-color: #2d2d2d; 
                border: 2px solid #555555; 
                color: #ffffff; 
                font-weight: 500;
                font-size: 9pt;
                border-radius: 4px;
                padding: 4px 8px;
                min-width: 60px;
                max-width: 60px;
                min-height: 22px;
            }
            QPushButton:hover {
                background-color: #404040;
                border-color: #666666;
            }
            QPushButton:pressed {
                background-color: #555555;
                border-color: #777777;
            }
        """)
        eac3to_row.addWidget(self.eac3to_edit)
        eac3to_row.addWidget(self.eac3to_btn)
        eac3to_section.addLayout(eac3to_row)
        
        # Right side - logging configuration
        log_section = QVBoxLayout()
        log_label = QLabel("Logging:")
        log_label.setStyleSheet("font-weight: 600; font-size: 10pt; color: #ffffff; background: transparent; border: none;")
        log_section.addWidget(log_label)
        
        log_folder_row = QHBoxLayout()
        self.log_folder_edit = QLineEdit(self.config.log_folder or "")
        self.log_folder_edit.setReadOnly(True)
        self.log_folder_edit.setPlaceholderText("Log directory")
        self.log_folder_edit.setStyleSheet("font-size: 9pt; min-height: 22px;")
        self.log_folder_btn = QPushButton("Browse")
        self.log_folder_btn.setStyleSheet("""
            QPushButton { 
                background-color: #2d2d2d; 
                border: 2px solid #555555; 
                color: #ffffff; 
                font-weight: 500;
                font-size: 9pt;
                border-radius: 4px;
                padding: 4px 8px;
                min-width: 60px;
                max-width: 60px;
                min-height: 22px;
            }
            QPushButton:hover {
                background-color: #404040;
                border-color: #666666;
            }
            QPushButton:pressed {
                background-color: #555555;
                border-color: #777777;
            }
        """)
        log_folder_row.addWidget(self.log_folder_edit)
        log_folder_row.addWidget(self.log_folder_btn)
        log_section.addLayout(log_folder_row)
        
        # Log basename
        log_basename_row = QHBoxLayout()
        basename_label = QLabel("Basename:")
        basename_label.setMinimumWidth(65)
        basename_label.setStyleSheet("font-size: 10pt; font-weight: 500; color: #ffffff; background: transparent; border: none;")
        self.log_basename_edit = QLineEdit(self.config.log_basename or "eac3to_log")
        self.log_basename_edit.setPlaceholderText("Log file prefix")
        self.log_basename_edit.setStyleSheet("font-size: 9pt; min-height: 22px;")
        log_basename_row.addWidget(basename_label)
        log_basename_row.addWidget(self.log_basename_edit)
        log_section.addLayout(log_basename_row)
        
        # Add sections to grid
        tools_grid.addLayout(eac3to_section, 1)
        tools_grid.addSpacing(20)
        tools_grid.addLayout(log_section, 1)
        tools_layout.addLayout(tools_grid)
        
        l.addWidget(tools_card)
        
        # Connect signals
        self.src_btn.clicked.connect(self._select_source)
        self.dst_btn.clicked.connect(self._select_destination)
        self.scan_btn.clicked.connect(self.scan_source)
        self.eac3to_btn.clicked.connect(self._select_eac3to)
        self.log_folder_btn.clicked.connect(self._select_log_folder)
        
        # Initialize folder displays with existing config values
        if self.config.source:
            self.src_folder_display.setText(os.path.basename(self.config.source))
        if self.config.destination:
            self.dst_folder_display.setText(os.path.basename(self.config.destination))

        self.tabs.addTab(tab, "Source")

    def _create_card(self, title):
        """Create a modern card widget with title."""
        card = QWidget()
        card.setStyleSheet("""
            QWidget {
                background-color: #1a1a1a;
                border: 1px solid #555555;
                border-radius: 8px;
            }
        """)
        
        # Create layout with title
        main_layout = QVBoxLayout(card)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Title header (smaller)
        title_widget = QWidget()
        title_widget.setStyleSheet("""
            QWidget {
                background-color: #2d2d2d;
                border-bottom: 1px solid #555555;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
            }
        """)
        title_layout = QHBoxLayout(title_widget)
        title_layout.setContentsMargins(12, 8, 12, 8)  # Reduced padding
        
        title_label = QLabel(title)
        title_label.setStyleSheet("""
            QLabel { 
                font-size: 10pt; 
                font-weight: 600; 
                color: #ffffff; 
                background: transparent; 
                border: none; 
            }
        """)
        title_layout.addWidget(title_label)
        title_layout.addStretch()
        
        main_layout.addWidget(title_widget)
        
        # Content area
        content_widget = QWidget()
        content_widget.setStyleSheet("""
            QWidget {
                background-color: #1a1a1a;
                border: none;
                border-bottom-left-radius: 8px;
                border-bottom-right-radius: 8px;
            }
        """)
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(12, 12, 12, 12)  # Reduced padding
        
        main_layout.addWidget(content_widget)
        
        # Return both the card and the content layout
        return card, content_layout

    def _make_tracks_tab(self):
        tab = QWidget()
        main_layout = QVBoxLayout(tab)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)
        
        # Create splitter for resizable panels
        splitter = QSplitter(Qt.Horizontal)
        splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #555555;
                width: 3px;
            }
            QSplitter::handle:hover {
                background-color: #666666;
            }
        """)
        
        # Left panel - Track table and operations
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)  # Reduced spacing for better space utilization
        
        # Track table card
        table_card, table_layout = self._create_card("Track Information")
        
        # Table setup
        self.table = QTableView()
        self.table.setMinimumHeight(400)  # Ensure table has good minimum height
        self.track_model = TrackTableModel([])
        self.table.setModel(self.track_model)
        
        # Modern table styling and behavior
        self._setup_modern_table()
        
        # Set up track deletion functionality
        self._setup_track_deletion()
        
        # Set up context menu for advanced operations
        self._setup_table_context_menu()
        
        # Set up delegates for editable columns
        from src.views.delegates import ComboBoxDelegate
        
        # Language delegate (column 4)
        language_options = ["Eng", "Jpn", "Fra", "Ger", "Spa", "Ita", "Rus", "Chi", "Kor"]
        lang_delegate = ComboBoxDelegate(language_options)
        self.table.setItemDelegateForColumn(4, lang_delegate)
        
        # Extension delegate (column 6)
        extension_options = [".264", ".265", ".wav", ".flac", ".dts", ".ac3", ".thd", ".sup", ".txt"]
        ext_delegate = ComboBoxDelegate(extension_options)
        self.table.setItemDelegateForColumn(6, ext_delegate)
        
        # Target channels delegate (column 7) - shifted from column 8
        channels_options = ["", "mono", "stereo", "2.0", "5.1", "7.1", "original"]
        target_channels_delegate = ComboBoxDelegate(channels_options)
        self.table.setItemDelegateForColumn(7, target_channels_delegate)
        
        # Target bitrate delegate (column 8) - shifted from column 9
        bitrate_options = ["", "128k", "192k", "256k", "320k", "384k", "448k", "512k", "640k", "768k", "1024k", "1536k"]
        target_bitrate_delegate = ComboBoxDelegate(bitrate_options)
        self.table.setItemDelegateForColumn(8, target_bitrate_delegate)
        
        table_layout.addWidget(self.table)
        left_layout.addWidget(table_card)
        
        # Compact batch operations
        batch_card, batch_layout = self._create_card("Batch Operations")
        batch_layout.setSpacing(6)  # Reduce spacing
        
        # Filename operations row
        filename_row = QHBoxLayout()
        filename_row.setSpacing(6)  # Reduce spacing
        filename_row.addWidget(QLabel("Prefix:"))
        self.batch_prefix = QLineEdit()
        self.batch_prefix.setPlaceholderText("e.g. MyShow_Episode")
        self.batch_prefix.setMaximumWidth(180)  # Slightly smaller
        self.batch_apply_btn = QPushButton("Apply to All")
        self.batch_apply_btn.setMaximumWidth(100)  # Make buttons more compact
        self.batch_reset_btn = QPushButton("Reset Names")
        self.batch_reset_btn.setMaximumWidth(100)  # Make buttons more compact
        
        # Style the batch buttons
        self.batch_apply_btn.setStyleSheet("""
            QPushButton {
                background-color: #404040;
                border: 1px solid #666666;
                color: #ffffff;
                font-weight: 500;
                padding: 6px 12px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #505050;
                border-color: #777777;
            }
        """)
        
        self.batch_reset_btn.setStyleSheet("""
            QPushButton {
                background-color: #333333;
                border: 1px solid #555555;
                color: #ffffff;
                font-weight: 500;
                padding: 6px 12px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #444444;
                border-color: #666666;
            }
        """)
        
        filename_row.addWidget(self.batch_prefix)
        filename_row.addWidget(self.batch_apply_btn)
        filename_row.addWidget(self.batch_reset_btn)
        filename_row.addStretch()
        batch_layout.addLayout(filename_row)
        
        # Format operations row
        format_row = QHBoxLayout()
        format_row.setSpacing(6)  # Reduce spacing
        format_row.addWidget(QLabel("Video:"))
        self.batch_video_format = QComboBox()
        self.batch_video_format.addItems([".264", ".265", ".vc1", ".m2v"])
        self.batch_video_format.setCurrentText(".264")
        self.batch_video_format.setMaximumWidth(80)
        self.batch_video_apply_btn = QPushButton("Apply")
        self.batch_video_apply_btn.setMaximumWidth(60)
        self.batch_video_apply_btn.setStyleSheet("""
            QPushButton {
                background-color: #404040;
                border: 1px solid #666666;
                color: #ffffff;
                font-weight: 500;
                padding: 4px 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #505050;
                border-color: #777777;
            }
        """)
        
        format_row.addWidget(self.batch_video_format)
        format_row.addWidget(self.batch_video_apply_btn)
        format_row.addWidget(QLabel("Audio:"))
        
        self.batch_audio_format = QComboBox()
        self.batch_audio_format.addItems([".wav", ".flac", ".dts", ".ac3", ".thd"])
        self.batch_audio_format.setCurrentText(".flac")
        self.batch_audio_format.setMaximumWidth(80)
        self.batch_audio_apply_btn = QPushButton("Apply")
        self.batch_audio_apply_btn.setMaximumWidth(60)
        self.batch_audio_apply_btn.setStyleSheet("""
            QPushButton {
                background-color: #404040;
                border: 1px solid #666666;
                color: #ffffff;
                font-weight: 500;
                padding: 4px 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #505050;
                border-color: #777777;
            }
        """)
        
        format_row.addWidget(self.batch_audio_format)
        format_row.addWidget(self.batch_audio_apply_btn)
        
        self.batch_format_reset_btn = QPushButton("Reset All Formats")
        self.batch_format_reset_btn.setStyleSheet("""
            QPushButton {
                background-color: #555555;
                border: 1px solid #777777;
                color: #ffffff;
                font-weight: 500;
                padding: 6px 12px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #666666;
                border-color: #888888;
            }
        """)
        format_row.addWidget(self.batch_format_reset_btn)
        format_row.addStretch()
        
        batch_layout.addLayout(format_row)
        left_layout.addWidget(batch_card)
        
        # Processing options compact
        options_card, options_layout = self._create_card("Processing Options")
        
        # Track selection controls
        selection_row = QHBoxLayout()
        selection_row.addWidget(QLabel("Track Selection:"))
        
        self.select_all_btn = QPushButton("Enable All")
        self.select_none_btn = QPushButton("Disable All")
        self.select_video_btn = QPushButton("Video Only")
        self.select_audio_btn = QPushButton("Audio Only")
        
        # Style the selection buttons
        for btn in [self.select_all_btn, self.select_none_btn, self.select_video_btn, self.select_audio_btn]:
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #2d2d2d;
                    border: 1px solid #555555;
                    color: #ffffff;
                    font-weight: 500;
                    font-size: 9pt;
                    padding: 4px 8px;
                    border-radius: 4px;
                    min-width: 60px;
                }
                QPushButton:hover {
                    background-color: #404040;
                    border-color: #666666;
                }
            """)
        
        selection_row.addWidget(self.select_all_btn)
        selection_row.addWidget(self.select_none_btn)
        selection_row.addWidget(self.select_video_btn)
        selection_row.addWidget(self.select_audio_btn)
        selection_row.addStretch()
        
        options_layout.addLayout(selection_row)
        
        # Processing options
        options_row1 = QHBoxLayout()
        self.skip_first = QCheckBox("Skip first m2ts")
        self.skip_last = QCheckBox("Skip last m2ts")
        self.adv_fast = QCheckBox("Fast mode")
        self.adv_keep_dialnorm = QCheckBox("Keep dialnorm")

        options_row1.addWidget(self.skip_first)
        options_row1.addWidget(self.skip_last)
        options_row1.addWidget(self.adv_fast)
        options_row1.addWidget(self.adv_keep_dialnorm)
        options_row1.addStretch()
        
        options_layout.addLayout(options_row1)
        left_layout.addWidget(options_card)
        
        # Right panel - Console output
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)  # Reduced spacing for better space utilization
        
        # Console output card
        console_card, console_layout = self._create_card("Console Output")
        
        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setMinimumHeight(300)  # Ensure console is always big enough
        self.console.setStyleSheet("""
            QTextEdit {
                background-color: #0d1117;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 6px;
                font-family: 'Consolas', 'Monaco', 'monospace';
                font-size: 9pt;
                padding: 8px;
                line-height: 1.4;
            }
            QTextEdit:focus {
                border: 1px solid #777777;
            }
        """)
        console_layout.addWidget(self.console)
        right_layout.addWidget(console_card)
        
        # Add panels to splitter
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        
        # Set initial splitter sizes (75% left for track table, 25% right for console)
        # With increased window size, this gives more space to both panels
        splitter.setSizes([880, 365])  # Adjusted for new window width of 1470
        
        # Add splitter to main layout
        main_layout.addWidget(splitter)
        
        # Connect signals
        self.batch_apply_btn.clicked.connect(self._apply_batch_rename)
        self.batch_reset_btn.clicked.connect(self._reset_to_auto_names)
        self.batch_video_apply_btn.clicked.connect(self._apply_batch_video_format)
        self.batch_audio_apply_btn.clicked.connect(self._apply_batch_audio_format)
        self.batch_format_reset_btn.clicked.connect(self._reset_formats_to_auto)
        
        # Connect track selection signals
        self.select_all_btn.clicked.connect(self._enable_all_tracks)
        self.select_none_btn.clicked.connect(self._disable_all_tracks)
        self.select_video_btn.clicked.connect(self._enable_video_only)
        self.select_audio_btn.clicked.connect(self._enable_audio_only)

        self.tabs.addTab(tab, "Tracks")

    def _make_preview_tab(self):
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(16, 16, 16, 16)
        l.setSpacing(16)
        
        # Action controls card
        action_card, action_layout = self._create_card("Processing Actions")
        
        # Primary actions
        main_actions = QHBoxLayout()
        self.dryrun_checkbox = QCheckBox("Dry-run mode (preview only)")
        self.dryrun_checkbox.setStyleSheet("font-size: 11pt; font-weight: 500;")
        main_actions.addWidget(self.dryrun_checkbox)
        main_actions.addStretch()
        
        self.demux_btn = QPushButton("Preview")
        self.demux_btn.setStyleSheet("""
            QPushButton { 
                background-color: #1a472a; 
                border: 2px solid #2ea043;
                color: #ffffff;
                font-size: 10pt; 
                font-weight: 600; 
                min-height: 32px;
                padding: 4px 12px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #2ea043;
                border-color: #46954a;
            }
            QPushButton:pressed {
                background-color: #1a7f37;
                border-color: #238636;
            }
        """)
        self.start_jobs_btn = QPushButton("Start")
        self.start_jobs_btn.setEnabled(False)
        self.start_jobs_btn.setStyleSheet("""
            QPushButton { 
                background-color: #3d1a78;
                border: 2px solid #8a63d2;
                color: #ffffff;
                font-size: 10pt; 
                font-weight: 600; 
                min-height: 32px;
                padding: 4px 12px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #8a63d2;
                border-color: #9a6dd7;
            }
            QPushButton:disabled {
                background-color: #2d2d2d;
                border-color: #555555;
                color: #888888;
            }
        """)
        
        main_actions.addWidget(self.demux_btn)
        main_actions.addWidget(self.start_jobs_btn)
        action_layout.addLayout(main_actions)
        
        # Conflict handling
        conflict_section = QHBoxLayout()
        conflict_label = QLabel("File Conflict Resolution:")
        conflict_label.setStyleSheet("font-weight: 600; color: #ffffff; background: transparent; border: none;")
        conflict_section.addWidget(conflict_label)
        conflict_section.addStretch()
        
        self.conflict_pref = QComboBox()
        self.conflict_pref.addItems(["Ask user", "Overwrite existing", "Auto-rename new files"])
        self.conflict_pref.setStyleSheet("""
            QComboBox {
                min-width: 180px;
                background-color: #2d2d2d;
                border: 2px solid #666666;
                border-radius: 6px;
                padding: 6px 12px;
                color: #ffffff;
                font-weight: 500;
            }
            QComboBox:focus {
                border-color: #888888;
                background-color: #404040;
            }
            QComboBox::drop-down {
                border: none;
                background-color: #505050;
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
                width: 20px;
            }
            QComboBox QAbstractItemView {
                border: 2px solid #666666;
                background-color: #404040;
                color: #ffffff;
                selection-background-color: #555555;
                selection-color: #ffffff;
            }
        """)
        conflict_section.addWidget(self.conflict_pref)
        action_layout.addLayout(conflict_section)
        
        l.addWidget(action_card)
        
        # Connect signals
        self.demux_btn.clicked.connect(self.start_demux)
        self.start_jobs_btn.clicked.connect(self.start_jobs)

        # Preview list card
        preview_card, preview_layout = self._create_card("Command Preview")
        
        preview_info = QLabel("Preview of eac3to commands that will be executed:")
        preview_info.setStyleSheet("color: #cccccc; font-size: 10pt; background: transparent; border: none;")
        preview_layout.addWidget(preview_info)
        
        self.preview_list = QListWidget()
        self.preview_list.setMinimumHeight(200)  # Ensure good minimum height for commands
        self.preview_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.preview_list.setWordWrap(True)  # Enable word wrapping
        self.preview_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # Disable horizontal scrolling
        self.preview_list.setStyleSheet("""
            QListWidget {
                background-color: #0d1117;
                border: 1px solid #404040;
                border-radius: 6px;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 9pt;
                color: #ffffff;
                min-height: 300px;
            }
            QListWidget::item {
                padding: 8px 12px;
                border-bottom: 1px solid #333333;
                background: transparent;
                color: #ffffff;
                word-wrap: break-word;
                white-space: pre-wrap;
            }
            QListWidget::item:hover {
                background-color: #2d2d2d;
                color: #ffffff;
            }
        """)
        preview_layout.addWidget(self.preview_list)
        
        # Create a custom resize handler for proper text wrapping
        def on_preview_resize():
            """Update item size hints when preview list is resized."""
            if hasattr(self, 'preview_list'):
                for i in range(self.preview_list.count()):
                    item = self.preview_list.item(i)
                    if item:
                        # Force item to recalculate size for proper wrapping
                        self.preview_list.update(self.preview_list.indexFromItem(item))
        
        # Connect resize event 
        old_resize = self.preview_list.resizeEvent
        def new_resize(event):
            old_resize(event)
            on_preview_resize()
        self.preview_list.resizeEvent = new_resize
        
        l.addWidget(preview_card)

        self.tabs.addTab(tab, "Preview")

    def _make_jobs_tab(self):
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(16, 16, 16, 16)
        l.setSpacing(16)
        
        # Queue status header
        status_card, status_layout = self._create_card("Job Queue Status")
        
        # Status bar with queue info
        status_info = QHBoxLayout()
        
        self.queue_status_label = QLabel("Queue: Empty")
        self.queue_status_label.setStyleSheet("color: #ffffff; font-size: 12pt; font-weight: 600; background: transparent; border: none;")
        
        self.current_job_label = QLabel("Current: None")
        self.current_job_label.setStyleSheet("color: #2ea043; font-size: 10pt; font-weight: 500; background: transparent; border: none;")
        
        self.queue_progress = QProgressBar()
        self.queue_progress.setRange(0, 100)
        self.queue_progress.setValue(0)
        self.queue_progress.setStyleSheet("""
            QProgressBar {
                border: 2px solid #555555;
                border-radius: 8px;
                text-align: center;
                background-color: #1a1a1a;
                color: #ffffff;
                font-size: 10pt;
                font-weight: 600;
                min-height: 24px;
                padding: 2px;
            }
            QProgressBar::chunk {
                background-color: #2ea043;
                border-radius: 6px;
            }
        """)
        self.queue_progress.setMinimumWidth(200)
        
        status_info.addWidget(self.queue_status_label)
        status_info.addStretch()
        status_info.addWidget(self.current_job_label)
        status_info.addWidget(self.queue_progress)
        
        status_layout.addLayout(status_info)
        l.addWidget(status_card)
        
        # Job list with improved styling
        jobs_card, jobs_layout = self._create_card("Processing Jobs")
        
        jobs_info = QLabel("Individual job progress and status:")
        jobs_info.setStyleSheet("color: #cccccc; font-size: 10pt; background: transparent; border: none;")
        jobs_layout.addWidget(jobs_info)
        
        # Scroll area for job widgets
        self.jobs_scroll = QScrollArea()
        self.jobs_scroll.setWidgetResizable(True)
        self.jobs_scroll.setStyleSheet("""
            QScrollArea {
                border: 1px solid #555555;
                border-radius: 6px;
                background-color: #1a1a1a;
                min-height: 400px;
            }
            QScrollBar:vertical {
                background-color: #2d2d2d;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #555555;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #666666;
            }
        """)
        
        # Container widget for job widgets
        self.jobs_container = QWidget()
        self.jobs_layout = QVBoxLayout(self.jobs_container)
        self.jobs_layout.setContentsMargins(8, 8, 8, 8)
        self.jobs_layout.setSpacing(8)
        self.jobs_layout.addStretch()  # Push jobs to top
        
        self.jobs_scroll.setWidget(self.jobs_container)
        jobs_layout.addWidget(self.jobs_scroll)
        
        # Control buttons
        control_layout = QHBoxLayout()
        
        self.pause_queue_btn = QPushButton("Pause Queue")
        self.pause_queue_btn.setStyleSheet("""
            QPushButton {
                background-color: #7c3aed;
                border: 2px solid #8b5cf6;
                color: #ffffff;
                font-size: 10pt;
                font-weight: 600;
                padding: 8px 16px;
                border-radius: 6px;
                min-height: 32px;
            }
            QPushButton:hover {
                background-color: #8b5cf6;
                border-color: #a78bfa;
            }
            QPushButton:disabled {
                background-color: #2d2d2d;
                border-color: #555555;
                color: #888888;
            }
        """)
        self.pause_queue_btn.setEnabled(False)
        
        self.clear_completed_btn = QPushButton("Clear Completed")
        self.clear_completed_btn.setStyleSheet("""
            QPushButton {
                background-color: #1f2937;
                border: 2px solid #4b5563;
                color: #ffffff;
                font-size: 10pt;
                font-weight: 600;
                padding: 8px 16px;
                border-radius: 6px;
                min-height: 32px;
            }
            QPushButton:hover {
                background-color: #374151;
                border-color: #6b7280;
            }
        """)
        
        control_layout.addWidget(self.pause_queue_btn)
        control_layout.addWidget(self.clear_completed_btn)
        control_layout.addStretch()
        
        jobs_layout.addLayout(control_layout)
        l.addWidget(jobs_card)
        
        # Connect button signals
        self.pause_queue_btn.clicked.connect(self._toggle_queue_pause)
        self.clear_completed_btn.clicked.connect(self._clear_completed_jobs)
        
        self.tabs.addTab(tab, "Jobs")

    def _make_settings_tab(self):
        tab = QWidget()
        l = QVBoxLayout(tab)
        l.setContentsMargins(16, 16, 16, 16)
        l.setSpacing(16)
        
        # Reference documentation card
        ref_card, ref_layout = self._create_card("eac3to Command Reference")
        
        ref_info = QLabel("Advanced eac3to command line flags and options reference:")
        ref_info.setStyleSheet("color: #cccccc; font-size: 10pt; background: transparent; border: none;")
        ref_layout.addWidget(ref_info)
        
        self.settings_ref = QTextEdit()
        self.settings_ref.setReadOnly(True)
        self.settings_ref.setStyleSheet("""
            QTextEdit {
                background-color: #0d1117;
                border: 1px solid #404040;
                border-radius: 6px;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 9pt;
                color: #ffffff;
                padding: 12px;
                min-height: 200px;
                selection-background-color: #404040;
                selection-color: #ffffff;
            }
        """)
        self.settings_ref.setPlainText(
            """Common eac3to Command Line Flags Reference:

-progressnumbers       : Output one progress line per percent/step (GUI-friendly)
-keepDialnorm          : Don't remove dialog normalization (preserve Dialnorm metadata)
-core                  : Extract DTS core from DTS-HD or AC3 core from TrueHD
-fast                  : Faster, lower-accuracy decoding when supported
-slowMode              : Slower, higher-accuracy decoding
-useBitExact           : Use bit-exact processing for lossless operations
-lowPriority           : Run with lower process priority
-log                   : Create detailed log files
-debug                 : Enable debug output
-processTitle          : Set process title
-processDescription    : Set process description

Codec-specific:
-wavFormat             : Specify WAV format details
-flacCompression       : Set FLAC compression level (0-8)
-dtsHdFormat           : DTS-HD output format options
-ac3Mode               : AC3 encoding mode settings
-thd                   : TrueHD specific options

For complete documentation, refer to the official eac3to documentation."""
        )
        ref_layout.addWidget(self.settings_ref)
        l.addWidget(ref_card)
        
        # Custom flags card
        custom_card, custom_layout = self._create_card("Custom Command Flags")
        
        custom_info = QLabel("Add custom flags that will be appended to all eac3to commands:")
        custom_info.setStyleSheet("color: #cccccc; font-size: 10pt; background: transparent; border: none;")
        custom_layout.addWidget(custom_info)
        
        flags_layout = QHBoxLayout()
        flags_label = QLabel("Custom Flags:")
        flags_label.setStyleSheet("font-weight: 600; color: #ffffff; background: transparent; border: none; min-width: 100px;")
        flags_layout.addWidget(flags_label)
        
        self.adv_custom_flags = QLineEdit(self.config.adv_custom_flags or "")
        self.adv_custom_flags.setPlaceholderText("e.g. -keepDialnorm -progressnumbers -lowPriority")
        self.adv_custom_flags.setStyleSheet("font-family: 'Consolas', 'Monaco', monospace; background-color: #1a1a1a; color: #ffffff; border: 1px solid #555555;")
        flags_layout.addWidget(self.adv_custom_flags)
        
        custom_layout.addLayout(flags_layout)
        
        # Add examples
        examples_layout = QVBoxLayout()
        examples_layout.setContentsMargins(0, 8, 0, 0)
        
        examples_label = QLabel("Common combinations:")
        examples_label.setStyleSheet("font-weight: 600; color: #ffffff; background: transparent; border: none; font-size: 10pt;")
        examples_layout.addWidget(examples_label)
        
        example1 = QLabel("• GUI-friendly: -progressnumbers -lowPriority")
        example1.setStyleSheet("color: #ffffff; font-size: 10pt; font-weight: 500; background: transparent; border: none;")
        examples_layout.addWidget(example1)
        
        example2 = QLabel("• Preserve metadata: -keepDialnorm -log")
        example2.setStyleSheet("color: #ffffff; font-size: 10pt; font-weight: 500; background: transparent; border: none;")
        examples_layout.addWidget(example2)
        
        example3 = QLabel("• High quality: -slowMode -useBitExact")
        example3.setStyleSheet("color: #ffffff; font-size: 10pt; font-weight: 500; background: transparent; border: none;")
        examples_layout.addWidget(example3)
        
        custom_layout.addLayout(examples_layout)
        l.addWidget(custom_card)
        
        self.tabs.addTab(tab, "Settings")

    def _append_console(self, text: str):
        """Append text to console with auto-scroll functionality like Windows command prompt."""
        if hasattr(self, "console"):
            # Store current scroll position
            scrollbar = self.console.verticalScrollBar()
            was_at_bottom = scrollbar.value() == scrollbar.maximum()
            
            # Append the text
            self.console.append(text)
            
            # Auto-scroll to bottom if user was already at bottom (like cmd.exe behavior)
            if was_at_bottom:
                scrollbar.setValue(scrollbar.maximum())
            
            # Process events to ensure UI updates immediately
            QApplication.processEvents()

    def _select_source(self):
        p = QFileDialog.getExistingDirectory(self, "Select Source folder or playlist", self.config.source or os.path.expanduser("~"))
        if p:
            self.config.source = p
            # Update folder display
            if hasattr(self, 'src_folder_display'):
                self.src_folder_display.setText(os.path.basename(p))
            self._append_console(f"Selected source: {self.config.source}")
            try:
                self.config.save()
            except Exception:
                pass
            # Automatically scan and detect tracks when source is selected
            self.scan_source()
            # Auto-select first playlist if available
            if self.playlist_list.count() > 0:
                self.playlist_list.setCurrentRow(0)
                self._on_playlist_selected()

    def _select_destination(self):
        p = QFileDialog.getExistingDirectory(self, "Select Destination folder", self.config.destination or os.path.expanduser("~"))
        if p:
            self.config.destination = p
            # Update folder display
            if hasattr(self, 'dst_folder_display'):
                self.dst_folder_display.setText(os.path.basename(p))
            self._append_console(f"Selected destination: {self.config.destination}")
            try:
                self.config.save()
            except Exception:
                pass

    def _select_log_folder(self):
        p = QFileDialog.getExistingDirectory(self, "Select Log folder", self.config.log_folder or os.path.expanduser("~"))
        if p:
            self.config.log_folder = p
            try:
                self.log_folder_edit.setText(p)
            except Exception:
                pass
            try:
                self.config.save()
            except Exception:
                pass
            self._append_console(f"Selected log folder: {p}")

    def _select_eac3to(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select eac3to.exe", self.config.eac3to_path or "", "Executable files (*.exe)")
        if p:
            self.config.eac3to_path = p
            try:
                self.eac3to_edit.setText(p)
            except Exception:
                pass
            try:
                self.config.save()
            except Exception:
                pass
            # Update runners with new path
            self.runner = Eac3toRunner(self.config.eac3to_path, mock=self.mock)
            self.job_manager = JobManager(self.config.eac3to_path, mock=self.mock)
            self._append_console(f"Selected eac3to: {p}")

    def _on_playlist_selected(self):
        """Handle playlist selection with debouncing to prevent rapid-fire changes."""
        try:
            # Get current selection
            selected_items = self.playlist_list.selectedItems()
            if not selected_items:
                self._pending_selection = None
                if self._selection_timer.isActive():
                    self._selection_timer.stop()
                return
            
            # Store the current selection and start/restart the timer
            self._pending_selection = selected_items
            self._selection_timer.stop()  # Stop any existing timer
            self._selection_timer.start(300)  # Wait 300ms before processing
            
            print(f"DEBUG: Selection queued for processing ({len(selected_items)} items)")
            
        except Exception as e:
            print(f"DEBUG: Exception in _on_playlist_selected: {e}")
            import traceback
            traceback.print_exc()

    def _process_delayed_selection(self):
        """Process the selection after debounce delay."""
        try:
            # Prevent overlapping selection processing
            if self._processing_selection:
                self._append_console("Selection change ignored (processing in progress)")
                print("DEBUG: Selection change ignored - already processing")
                return
                
            if not self._pending_selection:
                return
                
            self._processing_selection = True
            selected_items = self._pending_selection
            self._pending_selection = None
            
            print("DEBUG: _process_delayed_selection called")
            
            print(f"DEBUG: Found {len(selected_items)} selected items")
            
            if not selected_items:
                print("DEBUG: No items selected, clearing tracks")
                # Clear tracks when no selection
                if hasattr(self, 'track_model') and self.track_model:
                    self.track_model.setTracks([])
                if hasattr(self, 'selection_status'):
                    self.selection_status.setVisible(False)
                return
            
            print("DEBUG: Processing selected items")
            # Handle multiple selections
            selected_paths = []
            for item in selected_items:
                try:
                    data = item.data(Qt.UserRole)
                    print(f"DEBUG: Item data: {data}")
                    
                    # Check if this is new playlist format (dict) or legacy format (path string)
                    if isinstance(data, dict) and 'source_folder' in data:
                        # New playlist format - use the source folder path
                        path = data['source_folder']
                        if path and os.path.exists(path):
                            selected_paths.append(data)  # Store the playlist info, not just path
                            print(f"DEBUG: Added valid playlist data for: {path}")
                        else:
                            self._append_console(f"Warning: Source folder not found: {path}")
                            print(f"DEBUG: Source folder not found: {path}")
                    else:
                        # Legacy format - direct path
                        path = data or self.config.source
                        if path and os.path.exists(path):
                            selected_paths.append(path)
                            print(f"DEBUG: Added valid path: {path}")
                        elif path:
                            self._append_console(f"Warning: File not found: {path}")
                            print(f"DEBUG: File not found: {path}")
                except Exception as e:
                    self._append_console(f"Error processing item: {e}")
                    print(f"DEBUG: Error processing item: {e}")
                    continue
            
            if not selected_paths:
                self._append_console("No valid files selected.")
                print("DEBUG: No valid files selected")
                return
                
            print(f"DEBUG: Processing {len(selected_paths)} valid paths")
            # Store selection - handle both old format (paths) and new format (playlist info)
            if len(selected_items) == 1:
                item_data = selected_items[0].data(Qt.UserRole)
                if isinstance(item_data, dict) and 'number' in item_data:
                    # Store the playlist info for the new format
                    self.selected_playlist = item_data
                else:
                    # Store the path list for legacy format
                    self.selected_playlist = selected_paths
            else:
                # Multiple selection - store path list
                self.selected_playlist = selected_paths
            
            # Check if we have playlist data (new format) or paths (legacy format)
            first_item = selected_paths[0] if selected_paths else None
            if isinstance(first_item, dict) and 'number' in first_item:
                # New playlist number format
                print("DEBUG: Processing as playlist number")
                self._append_console(f"Selected: Playlist {first_item['number']}")
                self._run_eac3to_playlist_analysis(first_item)
            elif len(selected_paths) == 1 and isinstance(first_item, str):
                path = first_item
                if path.lower().endswith('.m2ts'):
                    print("DEBUG: Processing as m2ts file")
                    # Handle single m2ts file directly using multiple file logic
                    self._run_multiple_eac3to([path])
                else:
                    print("DEBUG: Processing as legacy playlist file")
                    # Handle legacy playlist file
                    self._append_console(f"Selected: {os.path.basename(path)}")
                    self._run_eac3to_list(path)
            else:
                # Multiple paths or mixed format
                path_list = [item if isinstance(item, str) else item.get('source_folder', '') for item in selected_paths]
                path_list = [p for p in path_list if p]  # Filter out empty paths
                
                if path_list:
                    self._append_console(f"Selected {len(path_list)} files:")
                    for path in path_list:
                        self._append_console(f"  - {os.path.basename(path)}")
                    print(f"DEBUG: Multiple files selected: {path_list}")
                    self._run_multiple_eac3to(path_list)
                
            print("DEBUG: _process_delayed_selection completed successfully")
            
        except Exception as e:
            self._append_console(f"Error in playlist selection: {e}")
            print(f"DEBUG: Exception in _process_delayed_selection: {e}")
            import traceback
            traceback_str = traceback.format_exc()
            self._append_console(f"Traceback: {traceback_str}")
            print(f"DEBUG: Traceback: {traceback_str}")
        finally:
            # Always reset the processing flag
            self._processing_selection = False

    def _cancel_active_detections(self):
        """Cancel any active eac3to detection processes."""
        if hasattr(self, '_active_detections') and self._active_detections:
            self._append_console(f"Cancelling {len(self._active_detections)} active detection processes...")
            for detection_controller in self._active_detections[:]:  # Copy list to avoid modification during iteration
                try:
                    if hasattr(detection_controller, 'cancel'):
                        detection_controller.cancel()
                    self._active_detections.remove(detection_controller)
                except Exception as e:
                    self._append_console(f"Error cancelling detection: {e}")
            self._active_detections.clear()

    def scan_source(self):
        source = self.config.source
        if not source:
            self._append_console("No source selected to scan.")
            return
        self._append_console(f"Scanning: {source}")

        # If the selected folder looks like a disc root containing BDMV/PLAYLIST,
        # run eac3to on the BDMV folder to get playlist listing with track info
        bdmv_playlist_dir = os.path.join(source, 'BDMV', 'PLAYLIST')
        if os.path.isdir(bdmv_playlist_dir):
            self._append_console("Found BDMV structure - analyzing playlists with eac3to...")
            self._run_eac3to_playlist_scan(source)
            return

        # If the user selected a STREAM or STREAMS folder, list .m2ts directly from it
        basename = os.path.basename(os.path.normpath(source)).lower()
        if basename in ("stream", "streams"):
            found = []
            try:
                for fn in os.listdir(source):
                    if fn.lower().endswith('.m2ts'):
                        found.append(os.path.join(source, fn))
            except Exception:
                found = []
            found = natsorted(sorted(set(found)))
            self.playlist_list.clear()
            for p in found:
                it = QListWidgetItem(os.path.basename(p))
                it.setData(Qt.UserRole, p)
                self.playlist_list.addItem(it)
            self._append_console(f"Found {len(found)} stream(s) in {basename}")
            return

        # Fall back: prefer playlists found recursively; if none, show m2ts files found recursively
        playlists: List[str] = []
        m2ts: List[str] = []
        for root, _, files in os.walk(source):
            for fn in files:
                lower = fn.lower()
                if lower.endswith('.mpls'):
                    playlists.append(os.path.join(root, fn))
                elif lower.endswith('.m2ts'):
                    m2ts.append(os.path.join(root, fn))

        if playlists:
            found = natsorted(sorted(set(playlists)))
            self.playlist_list.clear()
            for p in found:
                it = QListWidgetItem(os.path.basename(p))
                it.setData(Qt.UserRole, p)
                self.playlist_list.addItem(it)
            self._append_console(f"Found {len(found)} playlist(s)")
            return

        if m2ts:
            found = natsorted(sorted(set(m2ts)))
            self.playlist_list.clear()
            for p in found:
                it = QListWidgetItem(os.path.basename(p))
                it.setData(Qt.UserRole, p)
                self.playlist_list.addItem(it)
            self._append_console(f"Found {len(found)} stream(s)")
            return

        self.playlist_list.clear()
        self._append_console("No playlists or streams found under the selected source.")

    def _run_eac3to_playlist_scan(self, source_folder: str):
        """Run eac3to on BDMV folder to get playlist listing with track information."""
        try:
            # Run eac3to on the source folder (BDMV root) to get playlist listing
            cmd = f'eac3to "{source_folder}"'
            self._append_console(f"Analyzing BDMV structure: {cmd}")
            
            # Clear console safely
            try:
                if hasattr(self, 'console') and self.console:
                    self.console.clear()
            except Exception as e:
                self._append_console(f"Warning: Could not clear console: {e}")

            buf: List[str] = []

            def on_out(line: str):
                try:
                    buf.append(line)
                    self._append_console(line.rstrip())
                except Exception as e:
                    print(f"Error in on_out: {e}")

            def on_err(line: str):
                try:
                    buf.append(line)
                    self._append_console(line.rstrip())
                except Exception as e:
                    print(f"Error in on_err: {e}")

            def on_exit(rc: int):
                try:
                    self._append_console(f"eac3to playlist scan completed: {rc}")
                    console_text = "\n".join(buf)
                    
                    print(f"DEBUG: Console text length: {len(console_text)}")
                    print(f"DEBUG: Console text sample: {console_text[:200]}...")

                    # Parse playlist listing output
                    from src.utils.eac3to_parser import parse_eac3to_output
                    parsed = parse_eac3to_output(console_text)
                    files = parsed.get('files', [])
                    
                    print(f"DEBUG: Parsed {len(files)} files from output")
                    
                    if not files:
                        self._append_console("No playlists found in BDMV structure.")
                        return

                    # Filter playlists to show only main content (high track count, reasonable duration)
                    main_playlists = self._filter_main_playlists(files, source_folder)
                    
                    print(f"DEBUG: Filtered to {len(main_playlists)} main playlists")
                    
                    # Populate playlist list with the filtered main playlists
                    self.playlist_list.clear()
                    for playlist_info in main_playlists:
                        item_text = f"Playlist {playlist_info['number']}: {playlist_info['name']}"
                        if playlist_info.get('duration'):
                            item_text += f" ({playlist_info['duration']})"
                        if playlist_info.get('track_count'):
                            item_text += f" - {playlist_info['track_count']} tracks"
                        
                        print(f"DEBUG: Adding playlist item: {item_text}")
                        
                        item = QListWidgetItem(item_text)
                        # Store the playlist info in the item data
                        item.setData(Qt.UserRole, playlist_info)
                        self.playlist_list.addItem(item)
                    
                    self._append_console(f"Found {len(main_playlists)} main playlist(s)")
                    
                except Exception as e:
                    self._append_console(f"Error in playlist scan callback: {e}")
                    import traceback
                    self._append_console(f"Traceback: {traceback.format_exc()}")
                    print(f"DEBUG: Exception in callback: {e}")
                    traceback.print_exc()

            # Run with runner if available
            if hasattr(self, 'runner') and self.runner:
                self.runner.run(cmd, on_out, on_err, on_exit, log_dir=self.config.log_folder, log_basename=self.config.log_basename)
            else:
                self._append_console("Error: Runner not initialized")
                
        except Exception as e:
            self._append_console(f"Error in _run_eac3to_playlist_scan: {e}")
            import traceback
            self._append_console(f"Traceback: {traceback.format_exc()}")

    def _filter_main_playlists(self, files: List[dict], source_folder: str) -> List[dict]:
        """Filter playlist listing to show only main content playlists."""
        main_playlists = []
        
        for i, file_info in enumerate(files, 1):
            playlist_path = file_info.get('path', '')
            tracks = file_info.get('tracks', [])
            track_count = len(tracks)
            
            # Filter criteria for main playlists:
            # 1. Must have reasonable track count (typically 3+ for main content)
            # 2. Must have at least one video track
            # 3. Must have at least one audio track
            video_tracks = [t for t in tracks if t.get('type', '').lower() == 'video']
            audio_tracks = [t for t in tracks if t.get('type', '').lower() == 'audio']
            
            # Basic filtering: must have video and audio
            if len(video_tracks) >= 1 and len(audio_tracks) >= 1 and track_count >= 3:
                # Extract duration if available from the playlist name/path
                duration = self._extract_duration_from_output(playlist_path)
                
                playlist_info = {
                    'number': i,
                    'name': os.path.basename(playlist_path) if playlist_path else f"Playlist {i}",
                    'path': playlist_path,
                    'source_folder': source_folder,
                    'track_count': track_count,
                    'duration': duration,
                    'tracks': tracks
                }
                main_playlists.append(playlist_info)
        
        # Sort by track count (descending) to put main content first
        main_playlists.sort(key=lambda x: x['track_count'], reverse=True)
        
        return main_playlists

    def _extract_duration_from_output(self, text: str) -> Optional[str]:
        """Extract duration information from eac3to output text."""
        import re
        # Look for duration patterns like "2:13:40" or "1:34:48"
        duration_match = re.search(r'\b(\d{1,2}:\d{2}:\d{2})\b', text)
        if duration_match:
            return duration_match.group(1)
        return None

    def _run_eac3to_list(self, path: str):
        """Run eac3to to list playlist contents with improved error handling."""
        try:
            # Simple, robust runner invocation: buffer stdout/stderr and parse on exit.
            cmd = f'eac3to "{path}"'
            self._append_console(f"Running: {cmd}")
            
            # Clear console safely
            try:
                if hasattr(self, 'console') and self.console:
                    self.console.clear()
            except Exception as e:
                self._append_console(f"Warning: Could not clear console: {e}")

            buf: List[str] = []

            def on_out(line: str):
                try:
                    buf.append(line)
                    self._append_console(line.rstrip())
                except Exception as e:
                    print(f"Error in on_out: {e}")

            def on_err(line: str):
                try:
                    buf.append(line)
                    self._append_console(line.rstrip())
                except Exception as e:
                    print(f"Error in on_err: {e}")

            def on_exit(rc: int):
                try:
                    self._append_console(f"eac3to exited: {rc}")
                    console_text = "\n".join(buf)

                    # Parse listing output and build Track objects
                    parsed = parse_eac3to_output(console_text)
                    files = parsed.get('files', [])
                    if not files:
                        self._append_console("No files parsed from eac3to output.")
                        if hasattr(self, 'track_model') and self.track_model:
                            self.track_model.setTracks([])
                        self.resolved_m2ts = None
                        return

                    # Extract all m2ts files 
                    all_m2ts = []
                    for file_entry in files:
                        file_path = file_entry.get('path', '')
                        if file_path.lower().endswith('.m2ts'):
                            # If this is a relative path, make it absolute based on the source location
                            if not os.path.isabs(file_path):
                                # Try to construct full path - look for BDMV/STREAMS structure
                                source_dir = os.path.dirname(path)
                                full_path = os.path.join(source_dir, file_path)
                                if os.path.exists(full_path):
                                    all_m2ts.append(full_path)
                                else:
                                    # Try looking for STREAMS folder
                                    streams_path = os.path.join(source_dir, 'BDMV', 'STREAMS', os.path.basename(file_path))
                                    if os.path.exists(streams_path):
                                        all_m2ts.append(streams_path)
                                    else:
                                        all_m2ts.append(file_path)
                            else:
                                all_m2ts.append(file_path)

                    self.resolved_m2ts = all_m2ts if all_m2ts else None
                    
                    # Update UI safely
                    try:
                        if self.resolved_m2ts and hasattr(self, 'selection_status'):
                            self._append_console(f"Resolved {len(self.resolved_m2ts)} m2ts files")
                            self.selection_status.setText(f"Found {len(self.resolved_m2ts)} files")
                            self.selection_status.setVisible(True)
                        elif hasattr(self, 'selection_status'):
                            self.selection_status.setVisible(False)
                    except Exception as e:
                        self._append_console(f"Warning: Could not update selection status: {e}")

                    # Process tracks from playlist structure
                    tracks: List[Track] = []
                    try:
                        self._process_playlist_tracks(files, path, tracks)
                    except Exception as e:
                        self._append_console(f"Error processing playlist tracks: {e}")

                    # Set model safely with sorting
                    try:
                        if hasattr(self, 'track_model') and self.track_model:
                            # Sort tracks by source filename before setting
                            sorted_tracks = self._sort_tracks_by_source(tracks)
                            self.track_model.setTracks(sorted_tracks)
                        else:
                            self._append_console("Warning: Track model not available")
                    except Exception as e:
                        self._append_console(f"Error setting tracks: {e}")
                        
                except Exception as e:
                    self._append_console(f"Error in on_exit callback: {e}")
                    import traceback
                    self._append_console(f"Traceback: {traceback.format_exc()}")

            # Run with runner if available
            if hasattr(self, 'runner') and self.runner:
                self.runner.run(cmd, on_out, on_err, on_exit, log_dir=self.config.log_folder, log_basename=self.config.log_basename)
            else:
                self._append_console("Error: Runner not initialized")
                
        except Exception as e:
            self._append_console(f"Error in _run_eac3to_list: {e}")
            import traceback
            self._append_console(f"Traceback: {traceback.format_exc()}")

    def _run_eac3to_playlist_analysis(self, playlist_info: dict):
        """Run eac3to to analyze a specific playlist using playlist number format."""
        try:
            source_folder = playlist_info['source_folder']
            playlist_number = playlist_info['number']
            
            # Use the new playlist number format: eac3to "source_folder" 1)
            cmd = f'eac3to "{source_folder}" {playlist_number})'
            self._append_console(f"Analyzing playlist {playlist_number}: {cmd}")
            
            # Clear console safely
            try:
                if hasattr(self, 'console') and self.console:
                    self.console.clear()
            except Exception as e:
                self._append_console(f"Warning: Could not clear console: {e}")

            buf: List[str] = []

            def on_out(line: str):
                try:
                    buf.append(line)
                    self._append_console(line.rstrip())
                except Exception as e:
                    print(f"Error in on_out: {e}")

            def on_err(line: str):
                try:
                    buf.append(line)
                    self._append_console(line.rstrip())
                except Exception as e:
                    print(f"Error in on_err: {e}")

            def on_exit(rc: int):
                try:
                    self._append_console(f"eac3to playlist analysis completed: {rc}")
                    console_text = "\n".join(buf)
                    print(f"DEBUG: Console text for playlist analysis: {repr(console_text[:500])}")

                    # Parse individual playlist analysis output (numbered track format)
                    from src.utils.eac3to_parser import parse_eac3to_output
                    parsed = parse_eac3to_output(console_text)
                    files = parsed.get('files', [])
                    print(f"DEBUG: Parsed {len(files)} files from playlist analysis output")
                    
                    if not files:
                        self._append_console("No tracks found in playlist analysis.")
                        if hasattr(self, 'track_model') and self.track_model:
                            self.track_model.setTracks([])
                        return

                    # Process tracks from the analysis
                    tracks: List[Track] = []
                    self._process_playlist_number_tracks(files, playlist_info, tracks)
                    print(f"DEBUG: Generated {len(tracks)} tracks from analysis")

                    # Set model safely with sorting
                    try:
                        if hasattr(self, 'track_model') and self.track_model:
                            # Sort tracks by track number/index
                            sorted_tracks = sorted(tracks, key=lambda t: t.index)
                            print(f"DEBUG: Setting {len(sorted_tracks)} tracks in model")
                            self.track_model.setTracks(sorted_tracks)
                            print(f"DEBUG: Model now has {len(self.track_model.tracks())} tracks")
                            self._append_console(f"Loaded {len(sorted_tracks)} tracks from playlist {playlist_number}")
                        else:
                            self._append_console("Warning: Track model not available")
                            print("DEBUG: Track model not available")
                    except Exception as e:
                        self._append_console(f"Error setting tracks: {e}")
                        print(f"DEBUG: Error setting tracks: {e}")
                        import traceback
                        print(f"DEBUG: Traceback: {traceback.format_exc()}")
                        
                except Exception as e:
                    self._append_console(f"Error in playlist analysis callback: {e}")
                    import traceback
                    self._append_console(f"Traceback: {traceback.format_exc()}")

            # Run with runner if available
            if hasattr(self, 'runner') and self.runner:
                self.runner.run(cmd, on_out, on_err, on_exit, log_dir=self.config.log_folder, log_basename=self.config.log_basename)
            else:
                self._append_console("Error: Runner not initialized")
                
        except Exception as e:
            self._append_console(f"Error in _run_eac3to_playlist_analysis: {e}")
            import traceback
            self._append_console(f"Traceback: {traceback.format_exc()}")

    def _process_playlist_number_tracks(self, files: List[dict], playlist_info: dict, tracks: List[Track]):
        """Process tracks from playlist number analysis format."""
        print(f"DEBUG: Processing tracks from {len(files)} files")
        if not files:
            print("DEBUG: No files to process")
            return
            
        # Get the main file entry (should be one for playlist analysis)
        file_entry = files[0]
        parsed_tracks = file_entry.get('tracks', [])
        print(f"DEBUG: Found {len(parsed_tracks)} parsed tracks in file entry")
        
        # Convert parsed tracks to Track objects
        for i, track_info in enumerate(parsed_tracks, 1):
            track_type = track_info.get('type', 'Unknown')
            codec = track_info.get('codec', '')
            language = track_info.get('language', '')
            channels = track_info.get('channels', '')
            bitrate = track_info.get('bitrate', '')
            sample_rate = track_info.get('sample_rate', '')
            
            # Handle None values that might come from the parser
            if track_type is None:
                track_type = 'Unknown'
            if codec is None:
                codec = ''
            if language is None:
                language = ''
            if channels is None:
                channels = ''
            if bitrate is None:
                bitrate = ''
            if sample_rate is None:
                sample_rate = ''
            
            print(f"DEBUG: Processing track {i}: {track_type} - {codec} ({language}) [Channels: {channels}]")
            
            # Generate appropriate filename and extension
            base_filename = playlist_info.get('name', f"Playlist{playlist_info['number']}")
            base_filename = os.path.splitext(base_filename)[0]  # Remove .mpls extension
            
            # Safely handle string operations with proper None checks
            track_type_lower = track_type.lower() if track_type else 'unknown'
            
            if track_type_lower == 'video':
                suggested_filename = f"{base_filename}_video"
                # Choose extension based on codec
                if 'h265' in codec.lower() or 'hevc' in codec.lower():
                    extension = ".265"
                elif 'vc-1' in codec.lower() or 'vc1' in codec.lower():
                    extension = ".vc1"
                elif 'mpeg' in codec.lower():
                    extension = ".m2v"
                else:
                    extension = ".264"  # Default for h264/AVC
            elif track_type_lower == 'audio':
                lang_suffix = f"_{language.lower()[:3]}" if language else ""
                suggested_filename = f"{base_filename}_audio{lang_suffix}"
                # Choose extension based on codec
                codec_lower = codec.lower() if codec else ''
                if 'truehd' in codec_lower or 'thd' in codec_lower:
                    extension = ".thd"
                elif 'dts' in codec_lower:
                    extension = ".dts"
                elif 'ac3' in codec_lower or 'eac3' in codec_lower or 'e-ac3' in codec_lower:
                    extension = ".ac3"
                elif 'pcm' in codec_lower or 'wav' in codec_lower:
                    extension = ".wav"
                else:
                    extension = ".flac"  # Default fallback
            elif track_type_lower == 'subtitle':
                lang_suffix = f"_{language.lower()[:3]}" if language else ""
                suggested_filename = f"{base_filename}_subtitle{lang_suffix}"
                extension = ".sup"
            elif track_type_lower in ['chapters', 'chapter']:
                suggested_filename = f"{base_filename}_chapters"
                extension = ".txt"
            else:
                suggested_filename = f"{base_filename}_track{i}"
                extension = ".txt"
            
            track = Track(
                index=i,
                type=track_type,
                codec=codec,
                language=language,
                source_file=playlist_info.get('path', f"playlist_{playlist_info['number']}"),  # Use actual playlist path
                suggested_filename=suggested_filename,
                selected_filename=None,
                extension=extension,
                enabled=True,
                channels=channels,
                bitrate=bitrate,
                sample_rate=sample_rate
            )
            tracks.append(track)
            print(f"DEBUG: Created track: {track.suggested_filename} ({track.type}) - {track.extension}")
            
        print(f"DEBUG: Processed {len(tracks)} tracks from playlist {playlist_info['number']}")
        self._append_console(f"Processed {len(tracks)} tracks from playlist {playlist_info['number']}")
        
    def _get_format_extension(self, format_name: str) -> str:
        """Get file extension based on format name."""
        format_lower = format_name.lower() if format_name else ""
        
        # Audio format mappings
        if "truehd" in format_lower or "thd" in format_lower:
            return ".thd"
        elif "dts-hd" in format_lower or "dts" in format_lower:
            return ".dts"
        elif "ac3" in format_lower or "e-ac3" in format_lower:
            return ".ac3"
        elif "pcm" in format_lower:
            return ".wav"
        elif "flac" in format_lower:
            return ".flac"
        else:
            return ".audio"  # Generic fallback

    def _run_multiple_eac3to(self, paths: List[str]):
        """Run eac3to on multiple selected files and generate tracks for each."""
        try:
            # Cancel any previous detection operations
            self._cancel_active_detections()
            
            self._append_console(f"Processing {len(paths)} selected files...")
            
            # Clear console safely
            try:
                if hasattr(self, 'console') and self.console:
                    self.console.clear()
            except Exception:
                pass
            
            tracks: List[Track] = []
            self.resolved_m2ts = []
            
            # Ensure track_model exists
            if not hasattr(self, 'track_model') or not self.track_model:
                self._append_console("Warning: Track model not initialized")
                return
            
            for file_idx, path in enumerate(paths, start=1):
                try:
                    if not os.path.exists(path):
                        self._append_console(f"Warning: File not found: {path}")
                        continue
                        
                    self._append_console(f"Processing file {file_idx}: {os.path.basename(path)}")
                    
                    # Generate base filename from the source file
                    base_filename = self._generate_base_filename(path, file_idx)
                    
                    # If it's an m2ts file, add it to resolved list and create standard tracks
                    if path.lower().endswith('.m2ts'):
                        self.resolved_m2ts.append(path)
                        self._create_m2ts_tracks(path, base_filename, tracks)
                    else:
                        # For playlist files, create placeholder tracks
                        self._create_placeholder_tracks(path, base_filename, tracks)
                        
                except Exception as e:
                    self._append_console(f"Error processing file {os.path.basename(path)}: {e}")
                    continue
            
            # Update UI safely
            try:
                if self.resolved_m2ts and hasattr(self, 'selection_status'):
                    self.selection_status.setText(f"Selected {len(self.resolved_m2ts)} files")
                    self.selection_status.setVisible(True)
                elif hasattr(self, 'selection_status'):
                    self.selection_status.setVisible(False)
            except Exception as e:
                self._append_console(f"Warning: Could not update selection status: {e}")
            
            # Set the tracks in the model safely with sorting
            try:
                # Sort tracks by source filename before setting
                sorted_tracks = self._sort_tracks_by_source(tracks)
                self.track_model.setTracks(sorted_tracks)
                self._append_console(f"Generated {len(sorted_tracks)} tracks from {len(paths)} files (sorted by source)")
            except Exception as e:
                self._append_console(f"Error setting tracks in model: {e}")
            
        except Exception as e:
            self._append_console(f"Error in _run_multiple_eac3to: {e}")
            import traceback
            self._append_console(f"Traceback: {traceback.format_exc()}")

    def _generate_base_filename(self, path: str, file_idx: int) -> str:
        """Generate base filename for a selected file."""
        basename = os.path.splitext(os.path.basename(path))[0]
        
        # Extract number from filename if it exists
        import re
        number_match = re.search(r'(\d+)', basename)
        
        if number_match:
            # If file has a number, use it
            base_num = int(number_match.group(1))
            return f"Episode{base_num:02d}"
        else:
            # If no number, use sequential numbering
            return f"Episode{file_idx:02d}"

    def _create_m2ts_tracks(self, m2ts_path: str, base_filename: str, tracks: List[Track]):
        """Create tracks for an m2ts file by actually running eac3to to detect what tracks exist."""
        self._append_console(f"Analyzing tracks in {os.path.basename(m2ts_path)}...")
        
        # Check if tracks for this file already exist to prevent duplicates
        existing_tracks_for_file = [t for t in tracks if t.source_file == m2ts_path]
        if existing_tracks_for_file:
            self._append_console(f"Tracks already exist for {os.path.basename(m2ts_path)}, skipping...")
            return
        
        # Run eac3to to detect actual tracks
        cmd = f'eac3to "{m2ts_path}"'
        self._append_console(f"Running: {cmd}")
        
        # For now in mock mode, we'll simulate the detection
        # In real mode, this would actually run eac3to and parse the output
        if self.mock:
            self._create_mock_m2ts_tracks(m2ts_path, base_filename, tracks)
        else:
            self._run_real_eac3to_detection(m2ts_path, base_filename, tracks)
    
    def _create_mock_m2ts_tracks(self, m2ts_path: str, base_filename: str, tracks: List[Track]):
        """Create mock tracks for testing - simulates typical anime disc structure with all track types."""
        # Check if tracks for this file already exist to prevent duplicates
        existing_tracks_for_file = [t for t in tracks if t.source_file == m2ts_path]
        if existing_tracks_for_file:
            self._append_console(f"Mock tracks already exist for {os.path.basename(m2ts_path)}, skipping...")
            return
            
        # Simulate typical anime disc: video + audio + subtitles + chapters
        
        # Track 1: Video (always present)
        tracks.append(Track(
            index=1,
            type="Video",
            codec="h264/AVC",
            language="",
            source_file=m2ts_path,
            suggested_filename=f"{base_filename}_video",
            selected_filename=None,
            extension=".264",
            enabled=True,
        ))
        
        # Track 2: Audio (always present)
        tracks.append(Track(
            index=2,
            type="Audio",
            codec="RAW/PCM",
            language="Japanese",
            source_file=m2ts_path,
            suggested_filename=f"{base_filename}_audio",
            selected_filename=None,
            extension=".wav",
            enabled=True,
        ))
        
        # Track 3: Subtitle (Japanese)
        tracks.append(Track(
            index=3,
            type="Subtitle",
            codec="PGS",
            language="Japanese",
            source_file=m2ts_path,
            suggested_filename=f"{base_filename}_subtitle_jp",
            selected_filename=None,
            extension=".sup",
            enabled=True,
        ))
        
        # Track 4: Subtitle (English) - sometimes present
        tracks.append(Track(
            index=4,
            type="Subtitle",
            codec="PGS",
            language="English",
            source_file=m2ts_path,
            suggested_filename=f"{base_filename}_subtitle_en",
            selected_filename=None,
            extension=".sup",
            enabled=True,
        ))
        
        # Track 5: Chapters
        tracks.append(Track(
            index=5,
            type="Chapters",
            codec="",
            language="",
            source_file=m2ts_path,
            suggested_filename=f"{base_filename}_chapters",
            selected_filename=None,
            extension=".txt",
            enabled=True,
        ))
        
        self._append_console(f"Mock detection: Found 5 tracks (video + audio + 2 subtitles + chapters) in {os.path.basename(m2ts_path)}")
        
        # Update the track model immediately for mock tracks
        try:
            current_tracks = self.track_model.tracks() + [t for t in tracks if t not in self.track_model.tracks()]
            # Sort tracks by source filename before setting
            sorted_tracks = self._sort_tracks_by_source(current_tracks)
            self.track_model.setTracks(sorted_tracks)
            self._append_console(f"Track model updated with mock tracks: now showing {len(sorted_tracks)} total tracks")
        except Exception as e:
            self._append_console(f"Error updating track model with mock tracks: {e}")
    
    def _run_real_eac3to_detection(self, m2ts_path: str, base_filename: str, tracks: List[Track]):
        """Run actual eac3to detection and parse the results."""
        self._append_console(f"Detecting actual tracks for {os.path.basename(m2ts_path)}...")
        
        cmd = f'eac3to "{m2ts_path}"'
        detection_complete = False
        detected_tracks = []
        has_added_tracks = False  # Flag to prevent duplicate track addition
        
        def on_detection_output(line: str):
            nonlocal detected_tracks
            line = line.strip()
            
            # Parse eac3to output for track information
            # Example: "1: h264/AVC, 1080p24/1.001 (16:9)"
            # Example: "2: RAW/PCM, Japanese, 2.0 channels, 24 bits, 48kHz, dialnorm: 0dB"
            
            if ':' in line and line[0].isdigit():
                try:
                    parts = line.split(':', 1)
                    if len(parts) == 2:
                        track_index = int(parts[0].strip())
                        track_info = parts[1].strip()
                        
                        # Determine track type and codec
                        track_type, codec, language, extension = self._parse_track_info(track_info)
                        
                        if track_type:  # Only add if we successfully parsed the track
                            detected_tracks.append({
                                'index': track_index,
                                'type': track_type,
                                'codec': codec,
                                'language': language,
                                'extension': extension
                            })
                            self._append_console(f"  Found track {track_index}: {track_type} ({codec})")
                
                except (ValueError, IndexError) as e:
                    self._append_console(f"  Could not parse track line: {line}")
        
        def on_detection_error(line: str):
            self._append_console(f"eac3to error: {line.strip()}")
        
        # Create a wrapper for the exit callback that includes cleanup
        def on_detection_exit_with_cleanup(rc: int):
            nonlocal detection_complete, has_added_tracks
            
            try:
                if has_added_tracks:  # Prevent duplicate processing
                    return
                    
                detection_complete = True
                self._append_console(f"Track detection completed with code {rc}")
                
                # Convert detected tracks to Track objects
                if detected_tracks and rc == 0:
                    for detected in detected_tracks:
                        track_type = detected['type'].lower()
                        if track_type == 'video':
                            suggested_name = f"{base_filename}_video"
                        elif track_type == 'audio':
                            suggested_name = f"{base_filename}_audio"
                        elif track_type.startswith('chap'):
                            suggested_name = f"{base_filename}_chapters"
                        elif track_type.startswith('subtitle'):
                            suggested_name = f"{base_filename}_subtitle"
                        else:
                            suggested_name = f"{base_filename}_{track_type}"
                        
                        tracks.append(Track(
                            index=detected['index'],
                            type=detected['type'],
                            codec=detected['codec'],
                            language=detected['language'],
                            source_file=m2ts_path,
                            suggested_filename=suggested_name,
                            selected_filename=None,
                            extension=detected['extension'],
                            enabled=True,
                        ))
                    
                    has_added_tracks = True
                    self._append_console(f"Added {len(detected_tracks)} actual tracks from {os.path.basename(m2ts_path)}")
                    
                    # Update the track model with all current tracks
                    try:
                        current_tracks = self.track_model.tracks() + [t for t in tracks if t not in self.track_model.tracks()]
                        # Sort tracks by source filename before setting
                        sorted_tracks = self._sort_tracks_by_source(current_tracks)
                        self.track_model.setTracks(sorted_tracks)
                        self._append_console(f"Track model updated: now showing {len(sorted_tracks)} total tracks")
                    except Exception as e:
                        self._append_console(f"Error updating track model: {e}")
                        
                else:
                    if not has_added_tracks:  # Only fallback if we haven't added tracks yet
                        self._append_console("Real detection failed, falling back to mock detection")
                        self._create_mock_m2ts_tracks(m2ts_path, base_filename, tracks)
                        has_added_tracks = True
                        
                        # Update the track model with fallback tracks too
                        try:
                            current_tracks = self.track_model.tracks() + [t for t in tracks if t not in self.track_model.tracks()]
                            # Sort tracks by source filename before setting
                            sorted_tracks = self._sort_tracks_by_source(current_tracks)
                            self.track_model.setTracks(sorted_tracks)
                            self._append_console(f"Track model updated with fallback: now showing {len(sorted_tracks)} total tracks")
                        except Exception as e:
                            self._append_console(f"Error updating track model with fallback: {e}")
            finally:
                # Remove this controller from active detections when done
                if controller and controller in self._active_detections:
                    self._active_detections.remove(controller)

        # Run the detection
        controller = None
        try:
            controller = self.runner.run(cmd, on_detection_output, on_detection_error, on_detection_exit_with_cleanup, 
                          log_dir=self.config.log_folder, log_basename=self.config.log_basename)
            # Track this detection so it can be cancelled if needed
            self._active_detections.append(controller)
            
        except Exception as e:
            if not has_added_tracks:  # Only fallback if we haven't added tracks yet
                self._append_console(f"Error running eac3to detection: {e}")
                self._append_console("Falling back to mock detection")
                self._create_mock_m2ts_tracks(m2ts_path, base_filename, tracks)
                has_added_tracks = True
    
    def _parse_track_info(self, track_info: str) -> tuple:
        """Parse eac3to track information to determine type, codec, language, and extension."""
        track_info_lower = track_info.lower()
        
        # Determine track type and codec
        if 'h264' in track_info_lower or 'avc' in track_info_lower:
            return ('Video', 'h264/AVC', '', '.264')
        elif 'h265' in track_info_lower or 'hevc' in track_info_lower:
            return ('Video', 'h265/HEVC', '', '.265')
        elif 'vc1' in track_info_lower:
            return ('Video', 'VC1', '', '.vc1')
        elif 'mpeg2' in track_info_lower or 'mpeg-2' in track_info_lower:
            return ('Video', 'MPEG2', '', '.m2v')
        elif 'raw/pcm' in track_info_lower or 'pcm' in track_info_lower:
            # Extract language if present
            language = self._extract_language(track_info)
            return ('Audio', 'RAW/PCM', language, '.wav')
        elif 'truehd' in track_info_lower or 'thd' in track_info_lower:
            language = self._extract_language(track_info)
            return ('Audio', 'TrueHD', language, '.thd')
        elif 'dts-hd' in track_info_lower or 'dts-ma' in track_info_lower:
            language = self._extract_language(track_info)
            return ('Audio', 'DTS-HD', language, '.dts')
        elif 'dts' in track_info_lower:
            language = self._extract_language(track_info)
            return ('Audio', 'DTS', language, '.dts')
        elif 'ac3' in track_info_lower and 'eac3' not in track_info_lower:
            language = self._extract_language(track_info)
            return ('Audio', 'AC3', language, '.ac3')
        elif 'eac3' in track_info_lower or 'e-ac3' in track_info_lower:
            language = self._extract_language(track_info)
            return ('Audio', 'E-AC3', language, '.ac3')
        elif 'subtitle' in track_info_lower or 'pgs' in track_info_lower:
            language = self._extract_language(track_info)
            return ('Subtitle', 'PGS', language, '.sup')
        elif 'chapter' in track_info_lower:
            return ('Chapter', '', '', '.txt')
        else:
            # Unknown track type
            return ('Unknown', track_info.split(',')[0].strip(), '', '.bin')
    
    def _extract_language(self, track_info: str) -> str:
        """Extract language information from track info."""
        # Common language indicators
        languages = ['japanese', 'english', 'french', 'german', 'spanish', 'italian', 'chinese', 'korean']
        
        track_info_lower = track_info.lower()
        for lang in languages:
            if lang in track_info_lower:
                return lang.capitalize()
        
        return ''  # No language detected

    def _create_placeholder_tracks(self, path: str, base_filename: str, tracks: List[Track]):
        """Create placeholder tracks for non-m2ts files."""
        # For playlist files, create basic tracks
        tracks.append(Track(
            index=1,
            type="Video",
            codec="h264/AVC",
            language="",
            source_file=path,
            suggested_filename=f"{base_filename}_video",
            selected_filename=None,
            extension=".264",
        ))
        
        tracks.append(Track(
            index=2,
            type="Audio",
            codec="Audio",
            language="",
            source_file=path,
            suggested_filename=f"{base_filename}_audio",
            selected_filename=None,
            extension=".wav",
        ))

    def _process_playlist_tracks(self, files, path, tracks):
        """Process tracks from playlist structure (normal mode) with improved error handling."""
        try:
            if not files:
                self._append_console("No files to process for tracks")
                return
                
            # Normal mode: use the first file for track building (this represents the structure)
            f0 = files[0]
            source_file_for_tracks = path
            
            file_tracks = f0.get('tracks', [])
            if not file_tracks:
                self._append_console("No tracks found in first file")
                return
                
            for i, t in enumerate(file_tracks, start=1):
                try:
                    ttype = t.get('type', 'Unknown')
                    codec_str = (t.get('codec') or '').lower()
                    suggested = None
                    ext = '.bin'

                    if ttype and ttype.lower().startswith('video'):
                        suggested = 'video'
                        if 'h264' in codec_str or 'avc' in codec_str:
                            ext = '.264'
                        elif 'hevc' in codec_str or 'h265' in codec_str or 'h.265' in codec_str:
                            ext = '.265'
                        else:
                            ext = '.264'
                    elif ttype and ttype.lower().startswith('audio'):
                        suggested = t.get('language') or 'audio'
                        if 'pcm' in codec_str or 'raw' in codec_str:
                            ext = '.wav'
                        elif 'flac' in codec_str:
                            ext = '.flac'
                        elif 'dts' in codec_str:
                            ext = '.dts'
                        elif 'ac3' in codec_str and 'eac3' not in codec_str:
                            ext = '.ac3'
                        elif 'eac3' in codec_str or 'dolby' in codec_str:
                            ext = '.ac3'
                        elif 'truehd' in codec_str or 'thd' in codec_str or 'mlp' in codec_str:
                            ext = '.thd'
                        else:
                            ext = '.wav'
                    elif ttype and ttype.lower().startswith('chap'):
                        suggested = 'chapters'
                        ext = '.txt'
                    elif ttype and ttype.lower().startswith('subtitle'):
                        suggested = t.get('language') or 'subtitle'
                        ext = '.sup'
                    else:
                        suggested = t.get('language') or ttype or 'track'

                    tr = Track(
                        index=i,
                        type=ttype,
                        codec=t.get('codec'),
                        language=t.get('language'),
                        source_file=source_file_for_tracks,
                        suggested_filename=suggested,
                        selected_filename=None,
                        extension=ext,
                        enabled=True,
                    )
                    tracks.append(tr)
                    
                except Exception as e:
                    self._append_console(f"Error processing track {i}: {e}")
                    continue
                    
        except Exception as e:
            self._append_console(f"Error in _process_playlist_tracks: {e}")
            import traceback
            self._append_console(f"Traceback: {traceback.format_exc()}")

    def _sort_tracks_by_source(self, tracks: List[Track]) -> List[Track]:
        """Sort tracks by source filename for consistent ordering."""
        try:
            # Use natsorted for natural sorting (00003, 00004, 00005, etc.)
            from natsort import natsorted
            
            # Sort by source file name, maintaining track index order within each file
            def sort_key(track):
                source_name = os.path.basename(track.source_file) if track.source_file else "zzz_unknown"
                return (source_name, track.index)
            
            sorted_tracks = sorted(tracks, key=sort_key)
            return sorted_tracks
        except Exception as e:
            self._append_console(f"Error sorting tracks: {e}")
            return tracks  # Return unsorted if sorting fails

    def _apply_batch_rename(self):
        """Apply batch renaming to all tracks."""
        prefix = self.batch_prefix.text().strip()
        if not prefix:
            self._append_console("Please enter a prefix for batch renaming.")
            return
            
        tracks = self.track_model.tracks()
        if not tracks:
            self._append_console("No tracks to rename.")
            return
            
        # Check if we have multiple files selected
        if isinstance(self.selected_playlist, list) and len(self.selected_playlist) > 1:
            # Multiple files mode: group by source file and use file-based numbering
            file_groups = {}
            for track in tracks:
                source = track.source_file
                if source not in file_groups:
                    file_groups[source] = []
                file_groups[source].append(track)
            
            file_idx = 1
            for source_file in sorted(file_groups.keys()):
                # Generate file number based on filename
                file_base = self._generate_batch_file_name(prefix, source_file, file_idx)
                
                for track in file_groups[source_file]:
                    if track.type and track.type.lower().startswith('video'):
                        track.selected_filename = file_base
                    elif track.type and track.type.lower().startswith('audio'):
                        track.selected_filename = f"{file_base}_audio"
                    elif track.type and track.type.lower().startswith('subtitle'):
                        track.selected_filename = f"{file_base}_subtitle"
                    elif track.type and track.type.lower().startswith('chap'):
                        track.selected_filename = f"{file_base}_chapters"
                    else:
                        track.selected_filename = f"{file_base}_track"
                
                file_idx += 1
        else:
            # Single file mode
            for track in tracks:
                track_type = (track.type or '').lower()
                
                if track_type.startswith('video'):
                    track.selected_filename = f"{prefix}_video"
                elif track_type.startswith('audio'):
                    lang = track.language or 'audio'
                    track.selected_filename = f"{prefix}_{lang}"
                elif track_type.startswith('subtitle'):
                    lang = track.language or 'subtitle'
                    track.selected_filename = f"{prefix}_{lang}"
                elif track_type.startswith('chap'):
                    track.selected_filename = f"{prefix}_chapters"
                else:
                    track.selected_filename = f"{prefix}_{track.type or 'track'}"
        
        # Refresh the model to show changes
        self.track_model.dataChanged.emit(
            self.track_model.index(0, 0),
            self.track_model.index(len(tracks) - 1, self.track_model.columnCount() - 1)
        )
        self._append_console(f"Applied batch rename with prefix '{prefix}' to {len(tracks)} tracks")

    def _generate_batch_file_name(self, prefix: str, source_file: str, fallback_file_num: int) -> str:
        """Generate file name for batch renaming based on source filename."""
        import re
        
        # Extract filename without extension
        basename = os.path.splitext(os.path.basename(source_file))[0]
        
        # Check if prefix already has a number at the end
        prefix_match = re.search(r'(\d+)$', prefix)
        if prefix_match:
            # Prefix has a number, use it as starting point
            base_prefix = prefix[:prefix_match.start()]
            start_num = int(prefix_match.group(1))
            # For numbered prefix, use sequential numbering based on fallback
            file_num = start_num + (fallback_file_num - 1)
            return f"{base_prefix}{file_num:02d}"
        else:
            # No number in prefix, check if source file has a number
            basename_match = re.search(r'(\d+)', basename)
            if basename_match:
                # Use number from source filename
                file_num = int(basename_match.group(1))
                return f"{prefix}{file_num:02d}"
            else:
                # No number anywhere, use sequential numbering
                return f"{prefix}{fallback_file_num:02d}"

    def _reset_to_auto_names(self):
        """Reset all tracks to their auto-generated names."""
        tracks = self.track_model.tracks()
        for track in tracks:
            track.selected_filename = None  # This will make it use suggested_filename
        
        # Refresh the table to show updated names
        self.track_model.beginResetModel()
        self.track_model.endResetModel()
        self._append_console("Reset all tracks to auto-generated names.")

    def _apply_batch_video_format(self):
        """Apply selected format to all video tracks."""
        format_ext = self.batch_video_format.currentText()
        tracks = self.track_model.tracks()
        
        video_count = 0
        modified_rows = []
        
        for i, track in enumerate(tracks):
            if track.type and track.type.lower().startswith('video'):
                track.extension = format_ext
                video_count += 1
                modified_rows.append(i)
        
        if video_count > 0:
            # Emit dataChanged signals for the Format/Ext column (column 6) only
            for row in modified_rows:
                index = self.track_model.index(row, 6)
                self.track_model.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
            
            self._append_console(f"Applied {format_ext} format to {video_count} video tracks")
        else:
            self._append_console("No video tracks found to change format")

    def _apply_batch_audio_format(self):
        """Apply selected format to all audio tracks."""
        format_ext = self.batch_audio_format.currentText()
        tracks = self.track_model.tracks()
        
        audio_count = 0
        modified_rows = []
        
        for i, track in enumerate(tracks):
            if track.type and track.type.lower().startswith('audio'):
                track.extension = format_ext
                audio_count += 1
                modified_rows.append(i)
        
        if audio_count > 0:
            # Emit dataChanged signals for the Format/Ext column (column 6) only
            for row in modified_rows:
                index = self.track_model.index(row, 6)
                self.track_model.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
            
            self._append_console(f"Applied {format_ext} format to {audio_count} audio tracks")
        else:
            self._append_console("No audio tracks found to change format")

    def _reset_formats_to_auto(self):
        """Reset all track formats to their auto-detected formats."""
        tracks = self.track_model.tracks()
        
        reset_count = 0
        modified_rows = []
        
        for i, track in enumerate(tracks):
            # Reset to original extension based on codec
            original_ext = self._get_default_extension_for_codec(track.codec, track.type)
            if original_ext and track.extension != original_ext:
                track.extension = original_ext
                reset_count += 1
                modified_rows.append(i)
        
        if reset_count > 0:
            # Force immediate refresh using beginResetModel/endResetModel for reliable update
            self.track_model.beginResetModel()
            self.track_model.endResetModel()
            
            # Also emit specific dataChanged signals for the Format/Ext column (column 6)
            for row in modified_rows:
                index = self.track_model.index(row, 6)
                self.track_model.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
            
            self._append_console(f"Reset {reset_count} tracks to auto-detected formats")
        else:
            self._append_console("All tracks already have auto-detected formats")

    def _get_default_extension_for_codec(self, codec: str, track_type: str) -> str:
        """Get the default file extension based on codec and track type."""
        if not codec:
            return ""
        
        codec_lower = codec.lower()
        type_lower = (track_type or "").lower()
        
        # Video codecs
        if type_lower.startswith('video'):
            if 'h264' in codec_lower or 'avc' in codec_lower:
                return '.264'
            elif 'h265' in codec_lower or 'hevc' in codec_lower:
                return '.265'
            elif 'vc1' in codec_lower:
                return '.vc1'
            elif 'mpeg2' in codec_lower:
                return '.m2v'
        
        # Audio codecs
        elif type_lower.startswith('audio'):
            if 'pcm' in codec_lower or 'raw' in codec_lower:
                return '.wav'
            elif 'truehd' in codec_lower or 'thd' in codec_lower:
                return '.thd'
            elif 'dts' in codec_lower:
                return '.dts'
            elif 'ac3' in codec_lower and 'eac3' not in codec_lower:
                return '.ac3'
            elif 'eac3' in codec_lower or 'e-ac3' in codec_lower:
                return '.ac3'
            elif 'flac' in codec_lower:
                return '.flac'
        
        # Subtitle tracks
        elif type_lower.startswith('subtitle'):
            return '.sup'
        
        # Chapter tracks
        elif type_lower.startswith('chap'):
            return '.txt'
        
        return ""

    def _toggle_queue_pause(self):
        """Toggle pause/resume of the job queue."""
        # TODO: Implement queue pause functionality
        if self.pause_queue_btn.text() == "Pause Queue":
            self.pause_queue_btn.setText("Resume Queue")
            self._append_console("Job queue paused")
        else:
            self.pause_queue_btn.setText("Pause Queue")
            self._append_console("Job queue resumed")

    def _clear_completed_jobs(self):
        """Remove completed jobs from the UI."""
        jobs_to_remove = []
        for job_id, widgets in self._job_widgets.items():
            status_label = widgets['status']
            if status_label.text() in ['Done', 'Failed', 'Cancelled']:
                jobs_to_remove.append(job_id)
        
        for job_id in jobs_to_remove:
            self._remove_job_widget(job_id)
        
        self._append_console(f"Cleared {len(jobs_to_remove)} completed jobs")

    def _update_queue_status(self):
        """Update the queue status display."""
        total_jobs = len(self._job_queue) + (1 if self._current_job else 0)
        completed_jobs = len([j for j in self._job_widgets.values() 
                             if j['status'].text() in ['Done', 'Failed', 'Cancelled']])
        
        if total_jobs == 0:
            self.queue_status_label.setText("Queue: Empty")
            self.queue_progress.setValue(0)
        else:
            remaining = total_jobs - completed_jobs
            self.queue_status_label.setText(f"Queue: {remaining}/{total_jobs} remaining")
            progress = int((completed_jobs / total_jobs) * 100) if total_jobs > 0 else 0
            self.queue_progress.setValue(progress)
        
        if self._current_job:
            self.current_job_label.setText(f"Current: {self._current_job['display_name']}")
        else:
            self.current_job_label.setText("Current: None")

    def _create_job_widget(self, job_id: int, display_name: str, command: str) -> Dict:
        """Create a new job widget for the improved UI."""
        # Main container widget
        job_widget = QWidget()
        job_widget.setStyleSheet("""
            QWidget {
                background-color: #2d2d2d;
                border: 2px solid #444444;
                border-radius: 8px;
                padding: 12px;
                margin: 4px;
            }
        """)
        
        layout = QVBoxLayout(job_widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        
        # Header row with job name and status
        header_layout = QHBoxLayout()
        
        # Job name with better visibility
        name_label = QLabel(display_name)
        name_label.setStyleSheet("""
            QLabel {
                color: #ffffff;
                font-weight: 700;
                font-size: 12pt;
                background: transparent;
                border: none;
                padding: 4px 0px;
            }
        """)
        name_label.setMinimumWidth(200)
        
        # Status label with colored indicator
        status_label = QLabel("Queued")
        status_label.setStyleSheet("""
            QLabel {
                color: #ffa500;
                font-weight: 600;
                font-size: 10pt;
                background-color: #3d2914;
                border: 1px solid #ffa500;
                border-radius: 4px;
                padding: 4px 8px;
                min-width: 80px;
            }
        """)
        
        # Cancel button
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #d73a49;
                border: 2px solid #d73a49;
                color: #ffffff;
                font-size: 9pt;
                font-weight: 600;
                padding: 6px 12px;
                border-radius: 4px;
                min-height: 24px;
            }
            QPushButton:hover {
                background-color: #cb2431;
                border-color: #cb2431;
            }
        """)
        cancel_btn.clicked.connect(lambda: self._cancel_job(job_id))
        
        header_layout.addWidget(name_label)
        header_layout.addStretch()
        header_layout.addWidget(status_label)
        header_layout.addWidget(cancel_btn)
        
        layout.addLayout(header_layout)
        
        # Progress bar with better styling
        progress_bar = QProgressBar()
        progress_bar.setRange(0, 100)
        progress_bar.setValue(0)
        progress_bar.setStyleSheet("""
            QProgressBar {
                border: 2px solid #555555;
                border-radius: 6px;
                text-align: center;
                background-color: #1a1a1a;
                color: #ffffff;
                font-size: 10pt;
                font-weight: 600;
                min-height: 24px;
                padding: 2px;
            }
            QProgressBar::chunk {
                background-color: #2ea043;
                border-radius: 4px;
            }
        """)
        
        layout.addWidget(progress_bar)
        
        # Command preview (truncated)
        command_preview = QLabel(f"Command: {command[:80]}{'...' if len(command) > 80 else ''}")
        command_preview.setStyleSheet("""
            QLabel {
                color: #8b949e;
                font-size: 9pt;
                font-family: 'Consolas', 'Monaco', monospace;
                background: transparent;
                border: none;
                padding: 4px 0px;
            }
        """)
        command_preview.setWordWrap(True)
        
        layout.addWidget(command_preview)
        
        # Insert at the top of the jobs container (before the stretch)
        self.jobs_layout.insertWidget(0, job_widget)
        
        # Store widget references
        widgets = {
            'container': job_widget,
            'name': name_label,
            'status': status_label,
            'progress': progress_bar,
            'cancel_btn': cancel_btn,
            'command_preview': command_preview
        }
        
        self._job_widgets[job_id] = widgets
        return widgets

    def _remove_job_widget(self, job_id: int):
        """Remove a job widget from the UI."""
        if job_id in self._job_widgets:
            widgets = self._job_widgets[job_id]
            self.jobs_layout.removeWidget(widgets['container'])
            widgets['container'].deleteLater()
            del self._job_widgets[job_id]

    def _cancel_job(self, job_id: int):
        """Cancel a specific job."""
        # Remove from queue if not started
        self._job_queue = [job for job in self._job_queue if job['id'] != job_id]
        
        # Cancel if currently running
        if self._current_job and self._current_job['id'] == job_id:
            if 'controller' in self._current_job:
                self._current_job['controller'].cancel()
            self._current_job = None
            self._process_next_job()
        
        # Update UI
        if job_id in self._job_widgets:
            widgets = self._job_widgets[job_id]
            widgets['status'].setText("Cancelled")
            widgets['status'].setStyleSheet("""
                QLabel {
                    color: #d73a49;
                    font-weight: 600;
                    font-size: 10pt;
                    background-color: #3d1418;
                    border: 1px solid #d73a49;
                    border-radius: 4px;
                    padding: 4px 8px;
                    min-width: 80px;
                }
            """)
            widgets['cancel_btn'].setEnabled(False)
        
        self._update_queue_status()
        self._append_console(f"Cancelled job {job_id}")

    def _on_job_stdout(self, line: str):
        """Thread-safe handler for job stdout."""
        try:
            self._append_console(line.rstrip())
        except Exception as e:
            print(f"Error in _on_job_stdout: {e}")
    
    def _on_job_stderr(self, line: str):
        """Thread-safe handler for job stderr."""
        try:
            self._append_console(f"ERROR: {line.rstrip()}")
        except Exception as e:
            print(f"Error in _on_job_stderr: {e}")
    
    def _on_job_progress(self, job_id: int, percent: int):
        """Thread-safe handler for job progress updates."""
        try:
            if job_id in self._job_widgets:
                widgets = self._job_widgets[job_id]
                widgets['progress'].setValue(percent)
        except Exception as e:
            print(f"Error in _on_job_progress: {e}")
    
    def _on_job_completed(self, job_id: int, return_code: int):
        """Thread-safe handler for job completion."""
        try:
            self._job_completed(job_id, return_code)
        except Exception as e:
            print(f"Error in _on_job_completed: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")

    def _add_job_row(self, display_name: str, controller_holder: Dict):
        item = QListWidgetItem()
        widget = QWidget()
        widget.setStyleSheet("""
            QWidget {
                background-color: #2d2d2d;
                border: 1px solid #444444;
                border-radius: 6px;
                padding: 8px;
                margin: 2px;
            }
        """)
        
        row = QHBoxLayout()
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(12)
        
        label = QLabel(display_name)
        label.setStyleSheet("color: #ffffff; font-weight: 500; font-size: 10pt; background: transparent; border: none;")
        label.setMinimumWidth(200)
        
        state = QLabel("Queued")
        state.setStyleSheet("color: #ffa500; font-weight: 600; font-size: 9pt; background: transparent; border: none;")
        state.setMinimumWidth(80)
        
        progress = QProgressBar()
        progress.setRange(0, 100)
        progress.setValue(0)
        progress.setStyleSheet("""
            QProgressBar {
                border: 1px solid #555555;
                border-radius: 4px;
                text-align: center;
                background-color: #1a1a1a;
                color: #ffffff;
                font-size: 9pt;
                min-height: 20px;
            }
            QProgressBar::chunk {
                background-color: #2ea043;
                border-radius: 3px;
            }
        """)
        progress.setMinimumWidth(150)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #d73a49;
                border: 1px solid #d73a49;
                color: #ffffff;
                font-size: 9pt;
                font-weight: 500;
                border-radius: 4px;
                padding: 4px 12px;
                min-height: 24px;
                min-width: 60px;
            }
            QPushButton:hover {
                background-color: #cb2431;
                border-color: #cb2431;
            }
            QPushButton:pressed {
                background-color: #be1f2c;
                border-color: #be1f2c;
            }
        """)
        
        row.addWidget(label)
        row.addWidget(state)
        row.addWidget(progress)
        row.addWidget(cancel_btn)
        row.addStretch()  # Push everything to the left
        
        widget.setLayout(row)
        item.setSizeHint(widget.sizeHint())
        self.jobs_list.addItem(item)
        self.jobs_list.setItemWidget(item, widget)

        def _cancel():
            ctrl = controller_holder.get('controller')
            if ctrl:
                try:
                    ctrl.cancel()
                    state.setText("Cancelled")
                    state.setStyleSheet("color: #d73a49; font-weight: 600; font-size: 9pt; background: transparent; border: none;")
                    self._append_console(f"Cancelled job: {display_name}")
                except Exception as e:
                    self._append_console(f"Cancel failed: {e}")

        cancel_btn.clicked.connect(_cancel)
        return progress, item, state

    def _unique_name(self, dest_dir: Optional[str], name: str, taken: set) -> str:
        base, ext = split_ext_keep(name)
        candidate = f"{base}{ext}"
        i = 1
        while candidate in taken:
            candidate = f"{base}_{i}{ext}"
            i += 1
        taken.add(candidate)
        return candidate

    def _build_eac3to_commands(self, output_names=None):
        """Build the actual eac3to commands that will be executed (only for enabled tracks)."""
        all_tracks = self.track_model.tracks()
        if not all_tracks:
            return []

        # Filter to only enabled tracks
        tracks = self.track_model.enabled_tracks()
        if not tracks:
            self._append_console("No enabled tracks to process. Please enable some tracks for demuxing.")
            return []

        self._append_console(f"Building commands for {len(tracks)} enabled tracks (out of {len(all_tracks)} total)")

        # Sort tracks by source filename to ensure consistent command order
        tracks = self._sort_tracks_by_source(tracks)

        # Use provided output names or generate defaults
        if output_names is None:
            outputs = []
            for t in tracks:
                out_base = t.selected_filename or t.suggested_filename or "out"
                
                # Use the extension directly from the Format/Ext column
                ext = t.extension or ""
                    
                outputs.append(f"{out_base}{ext}")

            existing = set()
            if self.config.destination:
                try:
                    for fn in os.listdir(self.config.destination):
                        existing.add(fn)
                except Exception:
                    existing = set()

            taken = set(existing)
            output_names = [self._unique_name(self.config.destination, n, taken) for n in outputs]

        commands = []

        # Check if we have multiple selected files  
        if isinstance(self.selected_playlist, list) and len(self.selected_playlist) > 1:
            # Group tracks by their source file
            groups = {}
            for track in tracks:
                source = track.source_file
                if source not in groups:
                    groups[source] = []
                groups[source].append(track)

            # Process each file separately
            output_idx = 0
            for source_file in sorted(groups.keys()):
                group_tracks = groups[source_file]
                if not group_tracks:
                    continue

                # Build mappings for this file
                mappings = []
                for track in group_tracks:
                    if output_idx < len(output_names):
                        outname = output_names[output_idx]
                        if self.config.destination:
                            out_path = os.path.join(self.config.destination, outname)
                        else:
                            out_path = outname
                        
                        # Build track mapping with optional bitrate parameter
                        track_mapping = f'{track.index}: "{out_path}"'
                        
                        # Add bitrate parameter if specified for audio tracks
                        if (hasattr(track, 'target_bitrate') and track.target_bitrate and 
                            hasattr(track, 'type') and track.type and 
                            track.type.lower().startswith('audio')):
                            track_mapping += f' -bitrate {track.target_bitrate}'
                        
                        mappings.append(track_mapping)
                        output_idx += 1

                if not mappings:
                    continue

                # Build command: eac3to "path/to/file" 1: output1 2: output2 etc.
                cmd = f'eac3to "{source_file}" ' + ' '.join(mappings)
                
                # Add advanced flags
                adv_flags = []
                if hasattr(self, 'adv_fast') and self.adv_fast.isChecked():
                    adv_flags.append("-fast")
                if hasattr(self, 'adv_keep_dialnorm') and self.adv_keep_dialnorm.isChecked():
                    adv_flags.append("-keepdialnorm")
                if hasattr(self, 'adv_custom_flags') and self.adv_custom_flags.text().strip():
                    adv_flags.extend(self.adv_custom_flags.text().strip().split())
                if adv_flags:
                    cmd = cmd + ' ' + ' '.join(adv_flags)

                # Add log file parameter to have eac3to create its own log
                if self.config.destination:
                    try:
                        # Use the first output filename (without extension) for the log
                        if mappings and group_tracks:
                            # Get the first output filename from the group
                            first_output_idx = output_idx - len(group_tracks)
                            if first_output_idx >= 0 and first_output_idx < len(output_names):
                                first_output = output_names[first_output_idx]
                                # Remove extension from output filename for log
                                log_base = os.path.splitext(first_output)[0]
                                log_filename = f"{log_base}_log.txt"
                                log_path = os.path.join(self.config.destination, log_filename)
                                cmd = cmd + f' -log="{log_path}"'
                    except Exception:
                        pass

                commands.append(cmd)

            return commands

        # Regular playlist mode
        if self.selected_playlist:
            # Handle new playlist info format
            if isinstance(self.selected_playlist, dict) and 'number' in self.selected_playlist:
                # New playlist number format
                playlist_info = self.selected_playlist
                source_folder = playlist_info['source_folder']
                playlist_number = playlist_info['number']
                
                index_to_out = {}
                for i, t in enumerate(tracks, start=1):
                    if i - 1 >= len(output_names):
                        break
                    display_name = output_names[i - 1]
                    if self.config.destination:
                        out_path = os.path.join(self.config.destination, display_name)
                    else:
                        out_path = display_name
                    index_to_out[t.index] = out_path

                def is_chapter(t):
                    return (t.type or "").lower().startswith("chap")

                def is_video(t):
                    return (t.type or "").lower().startswith("video")

                def is_audio(t):
                    return (t.type or "").lower().startswith("audio")

                def is_sub(t):
                    return (t.type or "").lower().startswith("subtitle")

                ordered_tracks = []
                ordered_tracks.extend([t for t in tracks if is_chapter(t)])
                ordered_tracks.extend([t for t in tracks if is_video(t)])
                ordered_tracks.extend([t for t in tracks if is_audio(t)])
                ordered_tracks.extend([t for t in tracks if is_sub(t)])
                ordered_tracks.extend([t for t in tracks if t not in ordered_tracks])

                mappings = []
                for t in ordered_tracks:
                    outname = index_to_out.get(t.index)
                    if not outname:
                        continue
                    
                    # Build track mapping with optional bitrate parameter
                    track_mapping = f'{t.index}: "{outname}"'
                    
                    # Add bitrate parameter if specified for audio tracks
                    if (hasattr(t, 'target_bitrate') and t.target_bitrate and 
                        hasattr(t, 'type') and t.type and 
                        t.type.lower().startswith('audio')):
                        track_mapping += f' -bitrate {t.target_bitrate}'
                    
                    mappings.append(track_mapping)

                # Use the new playlist number format: eac3to "source_folder" 1)
                combined_cmd = f'eac3to "{source_folder}" {playlist_number}) ' + ' '.join(mappings)
                
                # Add advanced flags
                adv_flags = []
                if hasattr(self, 'adv_fast') and self.adv_fast.isChecked():
                    adv_flags.append("-fast")
                if hasattr(self, 'adv_keep_dialnorm') and self.adv_keep_dialnorm.isChecked():
                    adv_flags.append("-keepdialnorm")
                if hasattr(self, 'adv_custom_flags') and self.adv_custom_flags.text().strip():
                    adv_flags.extend(self.adv_custom_flags.text().strip().split())
                if adv_flags:
                    combined_cmd = combined_cmd + ' ' + ' '.join(adv_flags)

                # Add log file parameter to have eac3to create its own log
                if self.config.destination:
                    try:
                        # Use the first output filename (without extension) for the log
                        if mappings and output_names:
                            # Get the first output filename
                            first_output = output_names[0]
                            # Remove extension from output filename for log
                            log_base = os.path.splitext(first_output)[0]
                            log_filename = f"{log_base}_log.txt"
                            log_path = os.path.join(self.config.destination, log_filename)
                            combined_cmd = combined_cmd + f' -log="{log_path}"'
                    except Exception:
                        pass

                commands.append(combined_cmd)
                return commands
                
            # Legacy playlist format handling
            sp = self.selected_playlist
            bdmv = sp.get('bdmv') if isinstance(sp, dict) else None
            playlist_index = 1

            index_to_out = {}
            for i, t in enumerate(tracks, start=1):
                if i - 1 >= len(output_names):
                    break
                display_name = output_names[i - 1]
                if self.config.destination:
                    out_path = os.path.join(self.config.destination, display_name)
                else:
                    out_path = display_name
                index_to_out[t.index] = out_path

            def is_chapter(t):
                return (t.type or "").lower().startswith("chap")

            def is_video(t):
                return (t.type or "").lower().startswith("video")

            def is_audio(t):
                return (t.type or "").lower().startswith("audio")

            def is_sub(t):
                return (t.type or "").lower().startswith("subtitle")

            ordered_tracks = []
            ordered_tracks.extend([t for t in tracks if is_chapter(t)])
            ordered_tracks.extend([t for t in tracks if is_video(t)])
            ordered_tracks.extend([t for t in tracks if is_audio(t)])
            ordered_tracks.extend([t for t in tracks if is_sub(t)])
            ordered_tracks.extend([t for t in tracks if t not in ordered_tracks])

            mappings = []
            for t in ordered_tracks:
                outname = index_to_out.get(t.index)
                if not outname:
                    continue
                mappings.append(f'{t.index}: "{outname}"')

            if not bdmv:
                if isinstance(self.selected_playlist, str) and self.selected_playlist.lower().endswith('.mpls'):
                    bdmv = os.path.dirname(self.selected_playlist)
                else:
                    bdmv = os.getcwd()

            combined_cmd = f'eac3to "{bdmv}" {playlist_index}) ' + ' '.join(mappings)
            
            # Add advanced flags
            adv_flags = []
            if hasattr(self, 'adv_fast') and self.adv_fast.isChecked():
                adv_flags.append("-fast")
            if hasattr(self, 'adv_keep_dialnorm') and self.adv_keep_dialnorm.isChecked():
                adv_flags.append("-keepdialnorm")
            if hasattr(self, 'adv_custom_flags') and self.adv_custom_flags.text().strip():
                adv_flags.extend(self.adv_custom_flags.text().strip().split())
            if adv_flags:
                combined_cmd = combined_cmd + ' ' + ' '.join(adv_flags)

            # Add log file parameter to have eac3to create its own log
            if self.config.destination:
                try:
                    # Use the first output filename (without extension) for the log
                    if mappings and output_names:
                        # Get the first output filename
                        first_output = output_names[0]
                        # Remove extension from output filename for log
                        log_base = os.path.splitext(first_output)[0]
                        log_filename = f"{log_base}_log.txt"
                        log_path = os.path.join(self.config.destination, log_filename)
                        combined_cmd = combined_cmd + f' -log="{log_path}"'
                except Exception:
                    pass

            commands.append(combined_cmd)
            return commands

        # Per-track jobs mode
        for idx, t in enumerate(tracks, start=1):
            if idx - 1 >= len(output_names):
                break
            display_name = output_names[idx - 1]
            if self.config.destination:
                outpath = os.path.join(self.config.destination, display_name)
            else:
                outpath = display_name
            cmd = f'eac3to "{t.source_file}" {t.index}: "{outpath}"'
            
            # Add advanced flags
            adv_flags = []
            if hasattr(self, 'adv_fast') and self.adv_fast.isChecked():
                adv_flags.append("-fast")
            if hasattr(self, 'adv_keep_dialnorm') and self.adv_keep_dialnorm.isChecked():
                adv_flags.append("-keepdialnorm")
            if hasattr(self, 'adv_custom_flags') and self.adv_custom_flags.text().strip():
                adv_flags.extend(self.adv_custom_flags.text().strip().split())
            if adv_flags:
                cmd = cmd + ' ' + ' '.join(adv_flags)

            commands.append(cmd)

        return commands

    def start_demux(self):
        all_tracks = self.track_model.tracks()
        enabled_tracks = self.track_model.enabled_tracks()
        
        if not all_tracks:
            self._append_console("No tracks to demux.")
            return
        
        if not enabled_tracks:
            self._append_console(f"No enabled tracks to demux. Found {len(all_tracks)} total tracks, but none are enabled.")
            self._append_console("Please check the 'Enabled' column for tracks you want to process.")
            return

        self._append_console(f"Preparing to demux {len(enabled_tracks)} enabled tracks (out of {len(all_tracks)} total)")

        # Build the actual eac3to commands that will be executed
        commands = self._build_eac3to_commands()

        if not commands:
            self._append_console("No commands generated. Check that enabled tracks have valid settings.")
            return

        self.preview_list.clear()
        
        # Store original commands for execution (without wrapping)
        self._original_commands = commands[:]
        
        for cmd in commands:
            item = QListWidgetItem(cmd)
            item.setFlags(item.flags() | Qt.ItemIsEditable)
            
            # Set word wrap properties for proper display
            item.setToolTip(cmd)  # Show full command on hover
            
            # Add the item to preview list
            self.preview_list.addItem(item)
            
        self.start_jobs_btn.setEnabled(True)
        self._append_console(f"Generated {len(commands)} command(s) for enabled tracks. Review in Preview tab.")

    def start_jobs(self):
        """Start processing jobs sequentially to prevent high CPU/disk usage."""
        try:
            # Switch to Jobs tab immediately
            if hasattr(self, 'tabs'):
                for i in range(self.tabs.count()):
                    if self.tabs.tabText(i) == "Jobs":
                        self.tabs.setCurrentIndex(i)
                        break

            # Validate configuration before starting
            if not self.config.destination:
                self._append_console("ERROR: No destination folder selected. Please select an output folder first.")
                return

            # Get the edited commands from the preview list
            edited_commands = []
            original_commands = getattr(self, '_original_commands', [])

            for i in range(self.preview_list.count()):
                item = self.preview_list.item(i)
                if item:
                    edited_text = item.text()
                    single_line_cmd = ' '.join(edited_text.split())
                    edited_commands.append(single_line_cmd)

            # Fall back to original commands if preview list is empty
            if not edited_commands and original_commands:
                edited_commands = original_commands[:]

            if not edited_commands:
                self._append_console("ERROR: No commands to execute. Please select files and generate commands first.")
                return

            self._append_console(f"Adding {len(edited_commands)} jobs to sequential processing queue")

            out_location = self.config.destination or os.getcwd()
            self._append_console(f"Outputs will be written to: {out_location}")
            self._append_console(f"Sequential processing will prevent CPU/disk overload")
            self._append_console(f"Log files will be created by eac3to in the destination folder")

            # Clear existing queue and add all jobs
            self._job_queue.clear()
            
            for cmd_idx, cmd in enumerate(edited_commands):
                if not cmd.strip():
                    continue

                # Extract display name from command
                display_name = f"Job {cmd_idx + 1}"
                try:
                    if '"' in cmd:
                        start = cmd.find('"')
                        if start != -1:
                            end = cmd.find('"', start + 1)
                            if end != -1:
                                path = cmd[start + 1:end]
                                display_name = os.path.basename(path)
                except Exception:
                    pass

                # Create job object (no longer need log_location/log_name since eac3to handles logging)
                job = {
                    'id': self._next_job_id,
                    'command': cmd,
                    'display_name': display_name,
                    'dry_run': self.dryrun_checkbox.isChecked()
                }
                
                self._job_queue.append(job)
                
                # Create UI widget for this job
                self._create_job_widget(self._next_job_id, display_name, cmd)
                
                self._next_job_id += 1

            # Update UI and start processing
            self._update_queue_status()
            self.pause_queue_btn.setEnabled(True)
            
            # Start processing the first job
            self._process_next_job()
            
        except Exception as e:
            self._append_console(f"CRITICAL ERROR in start_jobs: {e}")
            import traceback
            self._append_console(f"Traceback: {traceback.format_exc()}")

    def _process_next_job(self):
        """Process the next job in the queue sequentially."""
        try:
            # If there's already a job running, don't start another
            if self._current_job is not None:
                return
            
            # Check if queue is paused
            if self.pause_queue_btn.text() == "Resume Queue":
                return
            
            # Get next job from queue
            if not self._job_queue:
                self._append_console("✅ All jobs completed!")
                self.pause_queue_btn.setEnabled(False)
                self._update_queue_status()
                return
            
            # Start next job
            job = self._job_queue.pop(0)
            self._current_job = job
            
            self._append_console(f"🚀 Starting job {job['id']}: {job['display_name']}")
            
            # Update job UI to "Running"
            if job['id'] in self._job_widgets:
                widgets = self._job_widgets[job['id']]
                widgets['status'].setText("Running")
                widgets['status'].setStyleSheet("""
                    QLabel {
                        color: #2ea043;
                        font-weight: 600;
                        font-size: 10pt;
                        background-color: #1a2e1a;
                        border: 1px solid #2ea043;
                        border-radius: 4px;
                        padding: 4px 8px;
                        min-width: 80px;
                    }
                """)
            
            # Callback functions for this job - thread-safe via signals
            def on_stdout(line: str):
                self._job_signals.stdout_received.emit(line)
            
            def on_stderr(line: str):
                self._job_signals.stderr_received.emit(line)
            
            def on_progress(percent: int):
                self._job_signals.progress_updated.emit(job['id'], percent)
            
            def on_exit(return_code: int):
                self._job_signals.job_completed.emit(job['id'], return_code)
            
            # Start the job
            try:
                # Note: No longer passing log_dir and log_basename since eac3to 
                # now handles its own logging via -log= parameter in the command
                controller = self.job_manager.run_job(
                    job['command'],
                    on_stdout,
                    on_stderr,
                    on_exit,
                    dry_run=job['dry_run'],
                    log_dir=None,  # Let eac3to handle its own logging
                    log_basename=None,  # Let eac3to handle its own logging
                    on_progress=on_progress
                )
                
                # Store controller for cancellation
                job['controller'] = controller
                if controller:
                    self.active_jobs.append(controller)
                
            except Exception as e:
                self._append_console(f"ERROR: Failed to start job {job['id']}: {e}")
                self._job_completed(job['id'], 1)  # Mark as failed
                
        except Exception as e:
            self._append_console(f"ERROR in _process_next_job: {e}")
            import traceback
            self._append_console(f"Traceback: {traceback.format_exc()}")

    def _job_completed(self, job_id: int, return_code: int):
        """Handle job completion and start the next job."""
        try:
            print(f"Job {job_id} completed with return code {return_code}")
            
            # Update UI safely
            if job_id in self._job_widgets:
                try:
                    widgets = self._job_widgets[job_id]
                    
                    if return_code == 0:
                        status_text = "Done"
                        color = "#2ea043"
                        bg_color = "#1a2e1a"
                        self._append_console(f"✅ Job {job_id} completed successfully")
                    else:
                        status_text = "Failed"
                        color = "#d73a49" 
                        bg_color = "#3d1418"
                        self._append_console(f"❌ Job {job_id} failed with code {return_code}")
                    
                    widgets['status'].setText(status_text)
                    widgets['status'].setStyleSheet(f"""
                        QLabel {{
                            color: {color};
                            font-weight: 600;
                            font-size: 10pt;
                            background-color: {bg_color};
                            border: 1px solid {color};
                            border-radius: 4px;
                            padding: 4px 8px;
                            min-width: 80px;
                        }}
                    """)
                    widgets['progress'].setValue(100 if return_code == 0 else 0)
                    widgets['cancel_btn'].setEnabled(False)
                except Exception as e:
                    print(f"Error updating job {job_id} UI: {e}")
            
            # Clean up current job safely
            if self._current_job and self._current_job.get('id') == job_id:
                try:
                    controller = self._current_job.get('controller')
                    if controller and hasattr(self, 'active_jobs') and controller in self.active_jobs:
                        self.active_jobs.remove(controller)
                    self._current_job = None
                    print(f"Job {job_id} cleaned up from current job")
                except Exception as e:
                    print(f"Error cleaning up current job {job_id}: {e}")
                    self._current_job = None  # Force reset
            
            # Update queue status safely
            try:
                self._update_queue_status()
            except Exception as e:
                print(f"Error updating queue status: {e}")
            
            # Start next job safely
            try:
                self._process_next_job()
            except Exception as e:
                print(f"Error starting next job: {e}")
                import traceback
                print(f"Next job traceback: {traceback.format_exc()}")
            
        except Exception as e:
            print(f"CRITICAL ERROR in _job_completed: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            # Try to reset state on critical error
            try:
                self._current_job = None
                self._update_queue_status()
            except Exception:
                pass

    def save_config(self):
        try:
            self.config.log_basename = self.log_basename_edit.text() or self.config.log_basename
        except Exception:
            pass
        try:
            self.config.adv_custom_flags = self.adv_custom_flags.text().strip()
        except Exception:
            pass
        try:
            self.config.save()
        except Exception:
            pass
        self._append_console("Config saved.")

    def reset_config(self):
        self.config = Config()
        try:
            self.config.save()
        except Exception:
            pass
        self._append_console("Config reset to defaults.")

    def _setup_modern_table(self):
        """Setup modern, user-friendly table with fully adjustable columns."""
        # Enable alternating row colors for better readability
        self.table.setAlternatingRowColors(True)
        
        # Set selection behavior to select entire rows
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        
        # Enable sorting
        self.table.setSortingEnabled(True)
        
        # Show grid lines for clarity
        self.table.setShowGrid(True)
        
        # Set word wrap for cells with long content
        self.table.setWordWrap(True)
        
        # Setup fully adjustable columns
        header = self.table.horizontalHeader()
        
        # Allow manual resizing of all columns (this fixes the resize issue)
        for i in range(12):  # We now have 12 columns (removed Target Format)
            header.setSectionResizeMode(i, QHeaderView.Interactive)
        
        # Set intelligent default column widths
        # ["Enabled", "Type", "Codec", "Channels", "Language", "Filename", "Format/Ext", "Target Channels", "Target Bitrate", "Source File", "Full Path", "Encoding Options"]
        self.table.setColumnWidth(0, 70)   # Enabled
        self.table.setColumnWidth(1, 80)   # Type  
        self.table.setColumnWidth(2, 140)  # Codec (wider for dual format display)
        self.table.setColumnWidth(3, 120)  # Channels
        self.table.setColumnWidth(4, 80)   # Language
        self.table.setColumnWidth(5, 200)  # Filename - larger for editing
        self.table.setColumnWidth(6, 80)   # Format/Ext
        self.table.setColumnWidth(7, 120)  # Target Channels
        self.table.setColumnWidth(8, 100)  # Target Bitrate
        self.table.setColumnWidth(9, 120)  # Source File
        self.table.setColumnWidth(10, 200) # Full Path
        self.table.setColumnWidth(11, 150) # Encoding Options
        
        # Enable column movement and manual resizing
        header.setSectionsMovable(True)
        header.setSectionsClickable(True)
        header.setStretchLastSection(False)
        
        # Set vertical header to show row numbers clearly
        self.table.verticalHeader().setVisible(True)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(32)  # Compact row height
        
        # Enable tooltips for full content viewing
        self.table.setMouseTracking(True)
        
        # Set modern dark styling
        self.table.setStyleSheet("""
            QTableView {
                background-color: #1a1a1a;
                alternate-background-color: #2d2d2d;
                selection-background-color: #404040;
                selection-color: #ffffff;
                border: 1px solid #555555;
                border-radius: 6px;
                gridline-color: #555555;
                font-size: 10pt;
                color: #ffffff;
            }
            
            QTableView::item {
                padding: 8px 10px;
                border: none;
                color: #ffffff;
                background: transparent;
            }
            
            QTableView::item:selected {
                background-color: #555555;
                color: #ffffff;
            }
            
            QTableView::item:hover {
                background-color: #333333;
                color: #ffffff;
            }
            
            QTableView::item:selected:hover {
                background-color: #666666;
                color: #ffffff;
            }
            
            QHeaderView::section {
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-left: none;
                padding: 10px 12px;
                font-weight: 600;
                font-size: 10pt;
                color: #ffffff;
            }
            
            QHeaderView::section:first {
                border-left: 1px solid #555555;
                border-top-left-radius: 6px;
            }
            
            QHeaderView::section:last {
                border-top-right-radius: 6px;
            }
            
            QHeaderView::section:hover {
                background-color: #404040;
            }
            
            QHeaderView::section:pressed {
                background-color: #555555;
                color: #ffffff;
            }
            
            /* Vertical header styling */
            QHeaderView::section:vertical {
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-top: none;
                text-align: center;
                min-width: 45px;
                color: #cccccc;
                font-size: 9pt;
            }
        """)
        
        # Connect model reset signal to auto-resize
        self.track_model.modelReset.connect(self._auto_resize_table)
        self.track_model.dataChanged.connect(self._auto_resize_table)
        
    def _setup_track_deletion(self):
        """Setup track deletion functionality with keyboard shortcuts and context menu."""
        from PySide6.QtWidgets import QMenu
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeySequence, QShortcut
        
        # Add Delete key shortcut
        delete_shortcut = QShortcut(QKeySequence.Delete, self.table)
        delete_shortcut.activated.connect(self._delete_selected_tracks)
        
        # Enable context menu
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_track_context_menu)
    
    def _show_track_context_menu(self, position):
        """Show context menu for track operations."""
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QAction
        
        if not self.table.indexAt(position).isValid():
            return
        
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-radius: 4px;
                color: #ffffff;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 12px;
                border-radius: 2px;
            }
            QMenu::item:selected {
                background-color: #404040;
            }
        """)
        
        # Delete action
        delete_action = QAction("Delete Selected Tracks", self)
        delete_action.triggered.connect(self._delete_selected_tracks)
        menu.addAction(delete_action)
        
        # Toggle enabled/disabled action
        selected_rows = self._get_selected_track_rows()
        if selected_rows:
            # Check if selected tracks are enabled or disabled
            enabled_count = 0
            for row in selected_rows:
                track = self.track_model.tracks()[row]
                if getattr(track, 'enabled', True):
                    enabled_count += 1
            
            if enabled_count == len(selected_rows):
                # All selected tracks are enabled
                toggle_action = QAction("Disable Selected Tracks", self)
                toggle_action.triggered.connect(lambda: self._toggle_tracks_enabled(selected_rows, False))
            elif enabled_count == 0:
                # All selected tracks are disabled
                toggle_action = QAction("Enable Selected Tracks", self)
                toggle_action.triggered.connect(lambda: self._toggle_tracks_enabled(selected_rows, True))
            else:
                # Mixed selection
                toggle_action = QAction("Toggle Selected Tracks", self)
                toggle_action.triggered.connect(lambda: self._toggle_tracks_enabled(selected_rows, None))
            
            menu.addAction(toggle_action)
        
        menu.exec(self.table.mapToGlobal(position))
    
    def _get_selected_track_rows(self):
        """Get list of selected row indices."""
        selection_model = self.table.selectionModel()
        if not selection_model:
            return []
        
        selected_rows = []
        for index in selection_model.selectedRows():
            selected_rows.append(index.row())
        
        return sorted(selected_rows)
    
    def _delete_selected_tracks(self):
        """Delete selected tracks from the model."""
        selected_rows = self._get_selected_track_rows()
        if not selected_rows:
            self._append_console("No tracks selected for deletion.")
            return
        
        # Confirm deletion
        from PySide6.QtWidgets import QMessageBox
        
        msg = QMessageBox(self)
        msg.setWindowTitle("Confirm Deletion")
        msg.setText(f"Are you sure you want to delete {len(selected_rows)} selected track(s)?")
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.setDefaultButton(QMessageBox.No)
        msg.setIcon(QMessageBox.Question)
        
        # Style the message box
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #2d2d2d;
                color: #ffffff;
                border: 1px solid #555555;
                border-radius: 6px;
            }
            QMessageBox QLabel {
                color: #ffffff;
                background: transparent;
            }
            QMessageBox QPushButton {
                background-color: #404040;
                border: 1px solid #666666;
                border-radius: 4px;
                padding: 6px 12px;
                color: #ffffff;
                min-width: 60px;
            }
            QMessageBox QPushButton:hover {
                background-color: #505050;
                border-color: #777777;
            }
        """)
        
        result = msg.exec()
        if result == QMessageBox.Yes:
            # Remove tracks
            if self.track_model.removeSelectedTracks(selected_rows):
                self._append_console(f"Deleted {len(selected_rows)} track(s).")
            else:
                self._append_console("Failed to delete selected tracks.")
    
    def _toggle_tracks_enabled(self, rows, enable_state):
        """Toggle enabled state for specified track rows."""
        if not rows:
            return
        
        for row in rows:
            if 0 <= row < len(self.track_model.tracks()):
                track = self.track_model.tracks()[row]
                if enable_state is None:
                    # Toggle current state
                    track.enabled = not getattr(track, 'enabled', True)
                else:
                    # Set specific state
                    track.enabled = enable_state
                
                # Emit data change for checkbox column
                index = self.track_model.index(row, 0)
                self.track_model.dataChanged.emit(index, index, [Qt.CheckStateRole])
        
        action = "toggled" if enable_state is None else ("enabled" if enable_state else "disabled")
        self._append_console(f"Track(s) {action}: {len(rows)} track(s) affected.")

    def _enable_all_tracks(self):
        """Enable all tracks for demuxing."""
        tracks = self.track_model.tracks()
        if not tracks:
            self._append_console("No tracks to enable.")
            return
        
        for track in tracks:
            track.enabled = True
        
        # Update the entire enabled column
        self.track_model.dataChanged.emit(
            self.track_model.index(0, 0),
            self.track_model.index(len(tracks) - 1, 0),
            [Qt.CheckStateRole]
        )
        
        self._append_console(f"Enabled all {len(tracks)} tracks for demuxing.")

    def _disable_all_tracks(self):
        """Disable all tracks from demuxing."""
        tracks = self.track_model.tracks()
        if not tracks:
            self._append_console("No tracks to disable.")
            return
        
        for track in tracks:
            track.enabled = False
        
        # Update the entire enabled column
        self.track_model.dataChanged.emit(
            self.track_model.index(0, 0),
            self.track_model.index(len(tracks) - 1, 0),
            [Qt.CheckStateRole]
        )
        
        self._append_console(f"Disabled all {len(tracks)} tracks from demuxing.")

    def _enable_video_only(self):
        """Enable only video tracks, disable all others."""
        tracks = self.track_model.tracks()
        if not tracks:
            self._append_console("No tracks available.")
            return
        
        video_count = 0
        for track in tracks:
            track_type = (track.type or "").lower()
            if track_type.startswith("video"):
                track.enabled = True
                video_count += 1
            else:
                track.enabled = False
        
        # Update the entire enabled column
        self.track_model.dataChanged.emit(
            self.track_model.index(0, 0),
            self.track_model.index(len(tracks) - 1, 0),
            [Qt.CheckStateRole]
        )
        
        self._append_console(f"Enabled {video_count} video track(s), disabled {len(tracks) - video_count} other track(s).")

    def _enable_audio_only(self):
        """Enable only audio tracks, disable all others."""
        tracks = self.track_model.tracks()
        if not tracks:
            self._append_console("No tracks available.")
            return
        
        audio_count = 0
        for track in tracks:
            track_type = (track.type or "").lower()
            if track_type.startswith("audio"):
                track.enabled = True
                audio_count += 1
            else:
                track.enabled = False
        
        # Update the entire enabled column
        self.track_model.dataChanged.emit(
            self.track_model.index(0, 0),
            self.track_model.index(len(tracks) - 1, 0),
            [Qt.CheckStateRole]
        )
        
        self._append_console(f"Enabled {audio_count} audio track(s), disabled {len(tracks) - audio_count} other track(s).")
        
    def _auto_resize_table(self):
        """Auto-resize table after data changes."""
        # Small delay to ensure data is fully updated
        QTimer.singleShot(10, self._do_resize_table)
        
    def _do_resize_table(self):
        """Perform the actual table resizing."""
        if hasattr(self, 'table') and self.table.model():
            # Resize columns that need content-based sizing
            self.table.resizeColumnToContents(0)  # Enabled
            self.table.resizeColumnToContents(1)  # Type
            self.table.resizeColumnToContents(3)  # Format
            self.table.resizeColumnToContents(4)  # Language
            self.table.resizeColumnToContents(5)  # Source File
            self.table.resizeColumnToContents(7)  # Info
            
            # Ensure minimum widths are maintained
            if self.table.columnWidth(0) < 70:
                self.table.setColumnWidth(0, 70)
            if self.table.columnWidth(1) < 80:
                self.table.setColumnWidth(1, 80)
            if self.table.columnWidth(3) < 80:
                self.table.setColumnWidth(3, 80)  
            if self.table.columnWidth(4) < 80:
                self.table.setColumnWidth(4, 80)
            if self.table.columnWidth(5) < 120:
                self.table.setColumnWidth(5, 120)
            if self.table.columnWidth(7) < 80:
                self.table.setColumnWidth(7, 80)

    def closeEvent(self, event):
        """Handle application close event and cleanup background processes."""
        print("Application closing - cleaning up background processes...")
        
        try:
            # Stop any pending job queue processing
            if hasattr(self, '_current_job') and self._current_job:
                print("Stopping current job...")
                try:
                    if 'controller' in self._current_job:
                        self._current_job['controller'].cancel()
                except Exception as e:
                    print(f"Error stopping current job: {e}")
                self._current_job = None
            
            # Clear job queue
            if hasattr(self, '_job_queue'):
                self._job_queue.clear()
            
            # Cancel all active jobs with timeout
            if hasattr(self, 'active_jobs') and self.active_jobs:
                print(f"Cancelling {len(self.active_jobs)} active jobs...")
                import time
                
                # Send cancel signal to all jobs
                for controller in self.active_jobs[:]:
                    try:
                        controller.cancel()
                        print("Job cancel signal sent")
                    except Exception as e:
                        print(f"Error sending cancel signal: {e}")
                
                # Wait briefly for graceful shutdown
                time.sleep(0.5)
                
                # Force cleanup any remaining jobs
                self.active_jobs.clear()
                print("All jobs cleaned up")
            
            # Disconnect job signals to prevent late callbacks
            if hasattr(self, '_job_signals'):
                try:
                    self._job_signals.stdout_received.disconnect()
                    self._job_signals.stderr_received.disconnect()
                    self._job_signals.progress_updated.disconnect()
                    self._job_signals.job_completed.disconnect()
                    print("Job signals disconnected")
                except Exception as e:
                    print(f"Error disconnecting signals: {e}")
            
            # Save configuration
            try:
                self.save_config()
                print("Configuration saved")
            except Exception as e:
                print(f"Error saving config: {e}")
                
        except Exception as e:
            print(f"Error during cleanup: {e}")
            import traceback
            print(f"Cleanup traceback: {traceback.format_exc()}")
        
        print("Cleanup complete - accepting close event")
        # Accept the close event
        event.accept()
        super().closeEvent(event)
        
    def _setup_table_context_menu(self):
        """Setup context menu for table with advanced track operations."""
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_table_context_menu)
        
    def _show_table_context_menu(self, position):
        """Show context menu for table operations."""
        from PySide6.QtWidgets import QMenu
        
        index = self.table.indexAt(position)
        if not index.isValid():
            return
            
        menu = QMenu(self)
        
        # Get selected track
        track_row = index.row()
        if track_row >= len(self.track_model.tracks()):
            return
            
        track = self.track_model.tracks()[track_row]
        
        # Duplicate track action
        duplicate_action = menu.addAction("Duplicate Track")
        duplicate_action.triggered.connect(lambda: self._duplicate_track(track_row))
        
        # Audio conversion options for audio tracks
        if track.type and track.type.lower() == 'audio':
            menu.addSeparator()
            
            # Channel conversion submenu
            channels_menu = menu.addMenu("Convert Channels")
            for channels in ["mono", "stereo", "2.0", "5.1", "7.1"]:
                action = channels_menu.addAction(f"To {channels}")
                action.triggered.connect(lambda checked, ch=channels: self._set_target_channels(track_row, ch))
            
            # Format conversion submenu  
            format_menu = menu.addMenu("Convert Format")
            for fmt in ["wav", "flac", "ac3", "dts", "aac"]:
                action = format_menu.addAction(f"To .{fmt}")
                action.triggered.connect(lambda checked, f=fmt: self._set_target_format(track_row, f))
        
        menu.addSeparator()
        
        # Delete track action
        delete_action = menu.addAction("Delete Track")
        delete_action.triggered.connect(lambda: self._delete_track(track_row))
        
        # Show menu
        menu.exec(self.table.mapToGlobal(position))
        
    def _set_target_channels(self, row: int, channels: str):
        """Set target channel layout for a track."""
        tracks = self.track_model.tracks()
        if 0 <= row < len(tracks):
            track = tracks[row]
            if not hasattr(track, 'target_channels'):
                track.target_channels = None
            track.target_channels = channels
            
            # Update display
            index = self.track_model.index(row, 8)  # Target Channels column
            self.track_model.dataChanged.emit(index, index)
            self._append_console(f"Set target channels to {channels} for track {row + 1}")
            
    def _set_target_format(self, row: int, format_name: str):
        """Set target format for a track."""
        tracks = self.track_model.tracks()
        if 0 <= row < len(tracks):
            track = tracks[row]
            if not hasattr(track, 'target_format'):
                track.target_format = None
            track.target_format = format_name
            
            # Update display
            index = self.track_model.index(row, 7)  # Target Format column
            self.track_model.dataChanged.emit(index, index)
            self._append_console(f"Set target format to {format_name} for track {row + 1}")
            
    def _delete_track(self, row: int):
        """Delete a track from the table."""
        if 0 <= row < len(self.track_model.tracks()):
            self.track_model.removeTrack(row)
            self._append_console(f"Deleted track {row + 1}")

