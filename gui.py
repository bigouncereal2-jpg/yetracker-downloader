import ctypes
import hashlib
import os
import re
import subprocess
import sys
import threading
import traceback

from PyQt6.QtCore import Qt, QObject, pyqtSignal, QSize, QTimer
from PyQt6.QtGui import QFont, QColor, QPixmap, QBrush
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QComboBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QFileDialog, QMessageBox, QPlainTextEdit,
    QFrame, QDialog, QSizePolicy,
)

import app_paths
import cover_art
import downloader
import library_sync
import tracker
from audio_tagger import (
    SUPPORTED_AUDIO_EXTENSIONS,
    WMP_INCOMPATIBLE_EXTENSIONS,
    SUPPORTED_IMAGE_EXTENSIONS,
    ROMAN_NUMERALS,
    IGNORED_RELEASE_TAGS,
    get_ffmpeg_executable,
    ensure_writable,
    extract_metadata_dict,
    convert_audio_to_mp3,
    clean_word_boundaries,
    extract_tokens,
    score_match,
    load_and_prepare_image,
    update_mp3,
    update_flac,
    update_mp4,
    update_ogg_opus,
    update_wav,
    update_aiff,
    process_single_song_tag,
    sync_folder_artwork,
    build_images_catalog,
    find_best_cover_match,
    scan_music_directory,
)
from era_themes import EraTheme, DEFAULT_BRASS_THEME, resolve_era_theme
from studio_widgets import (
    asset_path,
    make_rounded_cover_icon,
    SmoothBrassButton,
    SmoothComboBox,
    StudioIconFactory,
    ObsidianSidebarWidget,
    StudioCanvasWidget,
    MachinedStudioCard,
    VinylSleeveWidget,
    BrassPillSwitch,
    BrassSegmentedBar,
    AnimatedNavRail,
    AnimatedStudioStack,
    CollapsibleLogPanel,
    SmoothTableWidget,
    StudioProgressBar,
)


def _apply_windows_dark_titlebar(hwnd: int) -> None:
    try:
        dwmapi = ctypes.windll.dwmapi
        use_dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(use_dark), ctypes.sizeof(use_dark))
        caption_bgr = ctypes.c_int(0x000A0B0C)
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_bgr), ctypes.sizeof(caption_bgr))
        border_bgr = ctypes.c_int(0x00202528)
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border_bgr), ctypes.sizeof(border_bgr))
    except Exception:
        pass


BTN_BRASS_PRIMARY = """
    QPushButton {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #cfa049, stop:1 #9c7227);
        color: #120f0a;
        border: 1px solid #e6be6c;
        border-radius: 7px;
        padding: 0 16px;
        font-family: 'Segoe UI', sans-serif;
        font-size: 12.5px;
        font-weight: 700;
    }
    QPushButton:hover {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #dfb15a, stop:1 #b08230);
    }
    QPushButton:pressed {
        background-color: #8c6622;
    }
    QPushButton:disabled {
        background-color: #26231d;
        color: #666057;
        border-color: #312d25;
    }
"""

BTN_SECONDARY = """
    QPushButton {
        background-color: #1c1a17;
        color: #dfd8cc;
        border: 1px solid #332e27;
        border-radius: 6px;
        padding: 0 12px;
        font-family: 'Segoe UI', sans-serif;
        font-size: 12px;
        font-weight: 500;
    }
    QPushButton:hover {
        background-color: #29241c;
        color: #fff8eb;
        border-color: #6b532b;
    }
    QPushButton:pressed {
        background-color: #161411;
    }
    QPushButton:disabled {
        background-color: #161513;
        color: #5b564e;
        border-color: #24211d;
    }
"""

BTN_STOP = """
    QPushButton {
        background-color: #36191b;
        color: #fca5a5;
        border: 1px solid #6b2c31;
        border-radius: 7px;
        padding: 0 14px;
        font-family: 'Segoe UI', sans-serif;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton:hover {
        background-color: #4a2023;
        color: #ffffff;
    }
    QPushButton:disabled {
        background-color: #191615;
        color: #574e4d;
        border-color: #282321;
    }
"""

INPUT_DARK = """
    QLineEdit {
        background-color: #100f0d;
        color: #f3ede2;
        border: 1px solid #2d2923;
        border-radius: 6px;
        padding: 0 10px;
        font-family: 'Segoe UI', sans-serif;
        font-size: 12px;
    }
    QLineEdit:focus {
        border-color: #c99a44;
    }
"""

_CHEVRON_URL = asset_path("chevron_down.png").replace("\\", "/")

COMBO_DARK = f"""
    QComboBox {{
        combobox-popup: 0;
        background-color: #141210;
        color: #f4eee3;
        border: 1px solid #302b24;
        border-radius: 6px;
        padding: 0 28px 0 10px;
        font-family: 'Segoe UI', sans-serif;
        font-size: 12.5px;
        font-weight: 600;
    }}
    QComboBox:hover {{
        border-color: #6b532b;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 28px;
        border-left: 1px solid #28241e;
    }}
    QComboBox::down-arrow {{
        image: url({_CHEVRON_URL});
        width: 11px;
        height: 7px;
    }}
    QComboBox QAbstractItemView {{
        background-color: #151310;
        color: #f0e9dc;
        border: 1px solid #473a25;
        border-radius: 7px;
        padding: 4px;
        selection-background-color: #362814;
        selection-color: #fff6e3;
        outline: none;
        font-family: 'Segoe UI', sans-serif;
        font-size: 12px;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 28px;
        padding: 3px 8px;
        border-radius: 5px;
    }}
    QComboBox QAbstractItemView QScrollBar:vertical {{
        background: #1a1712;
        width: 9px;
        margin: 4px 2px 4px 0px;
        border-radius: 4px;
    }}
    QComboBox QAbstractItemView QScrollBar::handle:vertical {{
        background: #614d2c;
        border-radius: 4px;
        min-height: 28px;
    }}
    QComboBox QAbstractItemView QScrollBar::handle:vertical:hover {{
        background: #9c7a3e;
    }}
    QComboBox QAbstractItemView QScrollBar::add-line:vertical,
    QComboBox QAbstractItemView QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
"""

TABLE_DARK = """
    QTableWidget {
        background-color: #100f0d;
        alternate-background-color: #141310;
        color: #ebe5da;
        border: 1px solid #26231e;
        border-radius: 8px;
        gridline-color: #1e1c18;
        selection-background-color: #332714;
        selection-color: #fff7e6;
        outline: none;
        font-family: 'Segoe UI', sans-serif;
        font-size: 12px;
    }
    QTableWidget::item {
        padding: 4px 8px;
        border-bottom: 1px solid #1b1916;
    }
    QHeaderView::section {
        background-color: #171512;
        color: #8f887d;
        border: none;
        border-bottom: 1px solid #2c2821;
        padding: 6px 8px;
        font-family: 'Cascadia Mono', Consolas, monospace;
        font-size: 10.5px;
        font-weight: 600;
    }
    QScrollBar:vertical {
        background: #100f0d;
        width: 9px;
        margin: 2px;
    }
    QScrollBar::handle:vertical {
        background: #332e27;
        border-radius: 4px;
        min-height: 24px;
    }
    QScrollBar::handle:vertical:hover {
        background: #5c4b2e;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
    }
"""


class StudioSignals(QObject):
    catalogs_loaded = pyqtSignal(dict, dict, dict)
    catalog_error = pyqtSignal(str)
    cover_thumb_ready = pyqtSignal(str, str, str, str)
    library_scanned = pyqtSignal(int, list, int)
    album_sync_ready = pyqtSignal(int, object)
    library_sync_ready = pyqtSignal(int, dict)
    auto_cover_progress = pyqtSignal(int, int, str, str, str, str)
    auto_cover_done = pyqtSignal(int, int)
    dl_progress = pyqtSignal(float, int, int, str, str, str)
    dl_status = pyqtSignal(str)
    dl_finished = pyqtSignal(str, int, int, str, bool)
    tag_progress = pyqtSignal(float, str)
    tag_log = pyqtSignal(str)
    tag_finished = pyqtSignal(int, int)


class SpotifyGuideDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Spotify Local Files Guide")
        self.setFixedSize(520, 390)
        self.setStyleSheet("QDialog { background-color: #100f0d; color: #f3ede2; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        hdr = QLabel("Play Ye Tracker Albums in Spotify")
        hdr.setFont(QFont("Segoe UI", 14, QFont.Weight.DemiBold))
        hdr.setStyleSheet("color: #f6ebd5;")
        layout.addWidget(hdr)

        sub = QLabel("Sync downloaded eras with full ID3 titles, Kanye West artist tags, and embedded 1000x1000 cover art.")
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #968e82; font-size: 12px;")
        layout.addWidget(sub)

        card = MachinedStudioCard(left_accent=True)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 12, 14, 12)
        cl.setSpacing(7)

        steps = [
            "1. Click 'Spotify Folder' in the Vault Downloader to save straight into Windows Music\\YeTracker.",
            "2. Open Spotify Desktop -> Profile -> Settings -> Local Files -> toggle 'Show Local Files' ON.",
            "3. Ensure the Windows 'Music' library folder is switched ON under Show Songs From.",
            "4. Open 'Your Library' -> 'Local Files': every downloaded album appears tagged with artwork.",
            "5. Press Ctrl+A -> Right-click -> Add to Playlist -> New Playlist.",
            "6. Mobile Sync: open Spotify Mobile on the same Wi-Fi and toggle Download on the playlist.",
        ]
        for s in steps:
            lbl = QLabel(s)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #dfd8cc; font-size: 12px; background: transparent;")
            cl.addWidget(lbl)
        layout.addWidget(card, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        ok = SmoothBrassButton("Got it", variant="primary", font_size=9, hpad=18)
        ok.setFixedSize(96, 34)
        ok.clicked.connect(self.accept)
        btn_row.addWidget(ok)
        layout.addLayout(btn_row)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _apply_windows_dark_titlebar(int(self.winId()))


class YeTrackerStudioWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YeTracker Studio")
        self.resize(1120, 790)
        self.setMinimumSize(940, 680)
        self.setWindowIcon(StudioIconFactory.create_app_icon())

        self.cache_dir = app_paths.cache_root()
        self.thumbs_dir = os.path.join(self.cache_dir, "thumbs")
        os.makedirs(self.thumbs_dir, exist_ok=True)
        self.default_downloads = os.path.join(os.path.expanduser("~"), "Downloads", "YeTracker")

        self.mode = "unreleased"
        self.track_filter_mode = "all"
        self.unreleased_catalog: dict = {}
        self.copies_catalog: dict = {}
        self.art_catalog: dict = {}
        self.current_album_name = ""
        self.current_tracks: list[dict] = []
        self.visible_tracks: list[dict] = []
        self.current_sync_report: library_sync.AlbumSyncReport | None = None
        self.library_sync_reports: dict[str, library_sync.AlbumSyncReport] = {}
        self._album_sync_gen = 0
        self._library_sync_gen = 0
        self._dismissed_sync_keys: set[str] = set()
        self._cross_alert_idx = 0
        self._active_banner_report: library_sync.AlbumSyncReport | None = None
        self._active_banner_is_current = True
        self._banner_completion_info: tuple[str, str, str] | None = None

        self.cancel_event = threading.Event()
        self.is_downloading = False
        self.is_tagging_busy = False
        self.last_download_folder: str | None = None
        self.dl_custom_cover_path: str | None = None
        self.discovered_albums: list[dict] = []
        self.manual_assignments: dict[str, str] = {}
        self.auto_matches: dict[str, str] = {}
        self.auto_match_meta: dict[str, tuple[str, str]] = {}
        self.auto_mode = "official"
        self._auto_fetch_gen = 0
        self._current_theme = DEFAULT_BRASS_THEME
        self._icon_cache: dict[str, object] = {}
        self._default_combo_icon = make_rounded_cover_icon(None, 22)
        self.ffmpeg_exe = get_ffmpeg_executable()
        self._active_page_idx = 0
        self._log_visible = True
        self._closing = False
        self._thumb_inflight: set[str] = set()
        self._scan_gen = 0
        self._pending_match_preview = False

        self._era_search_timer = QTimer(self)
        self._era_search_timer.setSingleShot(True)
        self._era_search_timer.setInterval(110)
        self._era_search_timer.timeout.connect(self._refresh_album_combo)

        self._track_search_timer = QTimer(self)
        self._track_search_timer.setSingleShot(True)
        self._track_search_timer.setInterval(110)
        self._track_search_timer.timeout.connect(self._populate_track_table)

        self.signals = StudioSignals()
        self.signals.catalogs_loaded.connect(self._on_catalogs_loaded)
        self.signals.catalog_error.connect(self._on_catalog_error)
        self.signals.cover_thumb_ready.connect(self._on_cover_thumb_ready)
        self.signals.library_scanned.connect(self._on_library_scanned)
        self.signals.album_sync_ready.connect(self._on_album_sync_ready)
        self.signals.library_sync_ready.connect(self._on_library_sync_ready)
        self.signals.auto_cover_progress.connect(self._on_auto_cover_progress)
        self.signals.auto_cover_done.connect(self._on_auto_cover_done)
        self.signals.dl_progress.connect(self._on_dl_progress)
        self.signals.dl_status.connect(self._on_dl_status)
        self.signals.dl_finished.connect(self._on_dl_finished)
        self.signals.tag_progress.connect(self._on_tag_progress)
        self.signals.tag_log.connect(self.append_log)
        self.signals.tag_finished.connect(self._on_tag_finished)

        self._init_ui()
        self._switch_page(0, animate=False)
        self.load_catalogs_async(force_refresh=False)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _apply_windows_dark_titlebar(int(self.winId()))
        QTimer.singleShot(0, self._sync_initial_pills)

    def _sync_initial_pills(self) -> None:
        if 0 <= self._active_page_idx < len(self.nav_buttons):
            self.nav_rail.set_active_button(self.nav_buttons[self._active_page_idx][0], animate=False)
        self.source_bar.select_index(0 if self.mode == "unreleased" else 1, emit_signal=False, animate=False)
        flt_idx = {"all": 0, "available": 1, "missing": 2}.get(self.track_filter_mode, 0)
        self.filter_bar.select_index(flt_idx, emit_signal=False, animate=False)
        self.auto_mode_bar.select_index(0 if self.auto_mode == "official" else 1, emit_signal=False, animate=False)

    def _init_ui(self) -> None:
        root = QWidget()
        root.setObjectName("YeRoot")
        root.setStyleSheet("""
            QWidget#YeRoot {
                background-color: #0c0b0a;
            }
            QLabel {
                font-family: 'Segoe UI', sans-serif;
                color: #f3ede2;
            }
            QFrame.hairline {
                background-color: #25221d;
                max-height: 1px;
                min-height: 1px;
            }
        """)

        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = self._build_sidebar()
        root_layout.addWidget(self.sidebar)

        self.canvas = StudioCanvasWidget()
        main_layout = QVBoxLayout(self.canvas)
        main_layout.setContentsMargins(24, 18, 24, 14)
        main_layout.setSpacing(12)

        main_layout.addLayout(self._build_top_bar())

        self.pages = AnimatedStudioStack()
        self.pages.addWidget(self._build_downloader_page())
        self.pages.addWidget(self._build_auto_page())
        self.pages.addWidget(self._build_manual_page())
        self.pages.addWidget(self._build_single_page())
        main_layout.addWidget(self.pages, 1)

        main_layout.addWidget(self._build_bottom_dock())

        root_layout.addWidget(self.canvas, 1)
        self.setCentralWidget(root)

    def _build_sidebar(self) -> ObsidianSidebarWidget:
        sidebar = ObsidianSidebarWidget()
        sidebar.setFixedWidth(216)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 18, 12, 14)
        layout.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 2, 4, 14)
        brand_row.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(StudioIconFactory.create_app_icon(32).pixmap(32, 32))
        icon_lbl.setStyleSheet("background: transparent;")
        brand_row.addWidget(icon_lbl)

        bt = QVBoxLayout()
        bt.setSpacing(1)
        b_title = QLabel("YeTracker")
        b_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        b_title.setStyleSheet("color: #f6efe2; background: transparent;")
        self.lbl_brand_sub = QLabel("Archival Vault Studio")
        self.lbl_brand_sub.setFont(QFont("Segoe UI", 8, QFont.Weight.Normal))
        self.lbl_brand_sub.setStyleSheet("color: #9e8a64; background: transparent;")
        bt.addWidget(b_title)
        bt.addWidget(self.lbl_brand_sub)
        brand_row.addLayout(bt)
        brand_row.addStretch()
        layout.addLayout(brand_row)

        self.nav_rail = AnimatedNavRail()
        nl = QVBoxLayout(self.nav_rail)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(4)

        self.nav_buttons: list[tuple[QPushButton, str]] = []
        nav_specs = [
            ("Vault Downloader", "vault", 0),
            ("Auto Cover Match", "matcher", 1),
            ("Cover Studio", "studio", 2),
            ("Folder Converter", "converter", 3),
        ]
        for label, icon_kind, idx in nav_specs:
            btn = QPushButton(f"  {label}")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(36)
            btn.setIconSize(QSize(15, 15))
            btn.clicked.connect(lambda checked=False, i=idx: self._switch_page(i, animate=True))
            self.nav_buttons.append((btn, icon_kind))
            nl.addWidget(btn)
            self.nav_rail.register_button(btn)

        layout.addWidget(self.nav_rail)
        layout.addStretch()

        btn_explorer = SmoothBrassButton("Open downloads", variant="ghost", font_size=9, align_left=True, hpad=10)
        btn_explorer.setFixedHeight(33)
        btn_explorer.setIcon(StudioIconFactory.create_nav_icon("folder", False))
        btn_explorer.setIconSize(QSize(15, 15))
        btn_explorer.clicked.connect(self.open_current_folder)
        layout.addWidget(btn_explorer)

        btn_spotify = SmoothBrassButton("Spotify guide", variant="ghost", font_size=9, align_left=True, hpad=10)
        btn_spotify.setFixedHeight(33)
        btn_spotify.setIcon(StudioIconFactory.create_nav_icon("spotify", False))
        btn_spotify.setIconSize(QSize(15, 15))
        btn_spotify.clicked.connect(self.show_spotify_instructions)
        layout.addWidget(btn_spotify)

        layout.addSpacing(8)

        status_card = MachinedStudioCard()
        sl = QVBoxLayout(status_card)
        sl.setContentsMargins(11, 10, 11, 10)
        sl.setSpacing(6)

        ff_color = "#4ade80" if self.ffmpeg_exe else "#ef4444"
        ff_val = "320k Ready" if self.ffmpeg_exe else "Missing"
        self.lbl_side_ffmpeg = self._add_stat_row(sl, ff_color, "FFmpeg", ff_val)
        self.lbl_side_catalog = self._add_stat_row(sl, "#d9a74a", "Catalog", "Loading...")
        self.lbl_side_library = self._add_stat_row(sl, "#93c5fd", "Library", "0 albums")
        self.lbl_side_sync = self._add_stat_row(sl, "#4ade80", "Local Sync", "Checking...")
        layout.addWidget(status_card)
        return sidebar

    @staticmethod
    def _style_util_btn(btn: QPushButton) -> None:
        btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #938c82;
                border: none;
                border-radius: 6px;
                padding: 0 10px;
                text-align: left;
                font-family: 'Segoe UI', sans-serif;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #1f1c17;
                color: #f5eee2;
            }
        """)

    @staticmethod
    def _add_stat_row(parent_layout: QVBoxLayout, dot_hex: str, label: str, initial_val: str) -> QLabel:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        dot = QFrame()
        dot.setFixedSize(6, 6)
        dot.setStyleSheet(f"background-color: {dot_hex}; border-radius: 3px; border: none;")
        row.addWidget(dot)

        name_lbl = QLabel(label)
        name_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Normal))
        name_lbl.setStyleSheet("color: #8f887d; background: transparent;")
        row.addWidget(name_lbl)
        row.addStretch()

        val_lbl = QLabel(initial_val)
        val_lbl.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        val_lbl.setStyleSheet("color: #ede6da; background: transparent;")
        row.addWidget(val_lbl)

        parent_layout.addLayout(row)
        return val_lbl

    def _build_top_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(12)

        self.lbl_page_title = QLabel("Vault Downloader")
        self.lbl_page_title.setFont(QFont("Segoe UI", 18, QFont.Weight.DemiBold))
        self.lbl_page_title.setStyleSheet("color: #f8f2e6;")
        bar.addWidget(self.lbl_page_title)

        bar.addStretch()

        self.source_bar = BrassSegmentedBar(["Unreleased Eras", "Album Copies"])
        self.source_bar.selection_changed.connect(self._on_source_changed)
        bar.addWidget(self.source_bar)

        self.btn_refresh = SmoothBrassButton("Refresh Sheet", variant="secondary", font_size=9, hpad=14)
        self.btn_refresh.setFixedHeight(34)
        self.btn_refresh.setIcon(StudioIconFactory.create_nav_icon("refresh", True, 14))
        self.btn_refresh.setIconSize(QSize(14, 14))
        self.btn_refresh.clicked.connect(self.on_refresh_data)
        bar.addWidget(self.btn_refresh)
        return bar

    def _build_downloader_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        picker_row = QHBoxLayout()
        picker_row.setSpacing(8)

        self.input_era_search = QLineEdit()
        self.input_era_search.setPlaceholderText("Filter eras / albums...")
        self.input_era_search.setFixedSize(210, 34)
        self.input_era_search.setStyleSheet(INPUT_DARK)
        self.input_era_search.textChanged.connect(lambda _t: self._era_search_timer.start())
        picker_row.addWidget(self.input_era_search)

        self.album_combo = SmoothComboBox(max_visible=10)
        self.album_combo.setFixedHeight(34)
        self.album_combo.setStyleSheet(COMBO_DARK)
        self.album_combo.currentTextChanged.connect(self._on_album_selected)
        picker_row.addWidget(self.album_combo, 1)

        self.lbl_catalog_stats = QLabel("Loading catalogue...")
        self.lbl_catalog_stats.setFont(QFont("Cascadia Mono", 9, QFont.Weight.DemiBold))
        self.lbl_catalog_stats.setStyleSheet(
            "color: #e4ba65; background-color: #191612; border: 1px solid #382e1e; border-radius: 6px; padding: 0 10px;"
        )
        self.lbl_catalog_stats.setFixedHeight(34)
        self.lbl_catalog_stats.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picker_row.addWidget(self.lbl_catalog_stats)
        layout.addLayout(picker_row)

        self.hero_deck = MachinedStudioCard(hero=True)
        hl = QHBoxLayout(self.hero_deck)
        hl.setContentsMargins(16, 14, 16, 14)
        hl.setSpacing(16)

        self.dl_vinyl = VinylSleeveWidget(sleeve_size=122, clickable=True)
        self.dl_vinyl.setToolTip("Click to select a custom cover image for this download")
        self.dl_vinyl.clicked.connect(self.on_pick_dl_custom_cover)
        hl.addWidget(self.dl_vinyl, 0, Qt.AlignmentFlag.AlignVCenter)

        mid = QVBoxLayout()
        mid.setSpacing(7)

        self.lbl_hero_album = QLabel("Select an Era")
        self.lbl_hero_album.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        self.lbl_hero_album.setStyleSheet("color: #fbf5e9; background: transparent;")
        mid.addWidget(self.lbl_hero_album)

        pills_row = QHBoxLayout()
        pills_row.setSpacing(6)
        self.pill_avail = self._make_meta_pill("0 AUDIO FILES", gold=True)
        self.pill_art = self._make_meta_pill("OFFICIAL ART", gold=False)
        self.pill_source = self._make_meta_pill("UNRELEASED ERA", gold=False)
        self.pill_local = self._make_meta_pill("", gold=False)
        self.pill_local.setVisible(False)
        pills_row.addWidget(self.pill_avail)
        pills_row.addWidget(self.pill_art)
        pills_row.addWidget(self.pill_source)
        pills_row.addWidget(self.pill_local)
        pills_row.addStretch()
        mid.addLayout(pills_row)

        dest_row = QHBoxLayout()
        dest_row.setSpacing(6)
        self.input_dest = QLineEdit(self.default_downloads)
        self.input_dest.setFixedHeight(30)
        self.input_dest.setStyleSheet(INPUT_DARK)
        self.input_dest.editingFinished.connect(self._on_dest_changed)
        dest_row.addWidget(self.input_dest, 1)

        btn_sp = SmoothBrassButton("Spotify Folder", variant="secondary", font_size=9, hpad=12)
        btn_sp.setFixedHeight(30)
        btn_sp.clicked.connect(self.on_set_spotify_folder)
        dest_row.addWidget(btn_sp)

        btn_br = SmoothBrassButton("Browse", variant="secondary", font_size=9, hpad=12)
        btn_br.setFixedHeight(30)
        btn_br.clicked.connect(self.on_browse_dest)
        dest_row.addWidget(btn_br)
        mid.addLayout(dest_row)

        art_row = QHBoxLayout()
        art_row.setSpacing(6)
        btn_custom_art = SmoothBrassButton("Custom Cover...", variant="secondary", font_size=9, hpad=12)
        btn_custom_art.setFixedHeight(27)
        btn_custom_art.clicked.connect(self.on_pick_dl_custom_cover)
        art_row.addWidget(btn_custom_art)

        btn_reset_art = SmoothBrassButton("Use Tracker Art", variant="secondary", font_size=9, hpad=12)
        btn_reset_art.setFixedHeight(27)
        btn_reset_art.clicked.connect(self.on_reset_dl_custom_cover)
        art_row.addWidget(btn_reset_art)
        art_row.addStretch()
        mid.addLayout(art_row)

        hl.addLayout(mid, 1)

        right_col = QVBoxLayout()
        right_col.setSpacing(7)
        right_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.btn_download_all = SmoothBrassButton("Download Album", variant="primary", font_size=9, hpad=16)
        self.btn_download_all.setFixedSize(164, 38)
        self.btn_download_all.clicked.connect(lambda: self.start_download(selected_only=False))
        right_col.addWidget(self.btn_download_all)

        self.btn_download_sel = SmoothBrassButton("Download Selected", variant="secondary", font_size=9, hpad=12)
        self.btn_download_sel.setFixedSize(164, 31)
        self.btn_download_sel.clicked.connect(lambda: self.start_download(selected_only=True))
        right_col.addWidget(self.btn_download_sel)

        self.btn_stop = SmoothBrassButton("Stop Transfer", variant="stop", font_size=9, hpad=14)
        self.btn_stop.setFixedSize(164, 30)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_download)
        right_col.addWidget(self.btn_stop)

        hl.addLayout(right_col)
        layout.addWidget(self.hero_deck)

        self.sync_banner = MachinedStudioCard(hero=False, left_accent=True)
        sb_l = QHBoxLayout(self.sync_banner)
        sb_l.setContentsMargins(14, 8, 12, 8)
        sb_l.setSpacing(10)

        sb_text = QVBoxLayout()
        sb_text.setSpacing(2)
        self.lbl_sync_head = QLabel("")
        self.lbl_sync_head.setFont(QFont("Cascadia Mono", 8, QFont.Weight.Bold))
        self.lbl_sync_head.setStyleSheet("color: #f3cf82; letter-spacing: 0.8px; background: transparent;")
        sb_text.addWidget(self.lbl_sync_head)

        self.lbl_sync_body = QLabel("")
        self.lbl_sync_body.setWordWrap(True)
        self.lbl_sync_body.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        self.lbl_sync_body.setStyleSheet("color: #f0ece4; background: transparent;")
        sb_text.addWidget(self.lbl_sync_body)
        sb_l.addLayout(sb_text, 1)

        self.btn_sync_primary = SmoothBrassButton("Download Missing", variant="primary", font_size=8, hpad=12)
        self.btn_sync_primary.setFixedHeight(30)
        self.btn_sync_primary.clicked.connect(self._on_sync_banner_primary)
        sb_l.addWidget(self.btn_sync_primary)

        self.btn_sync_secondary = SmoothBrassButton("Show Missing", variant="secondary", font_size=8, hpad=10)
        self.btn_sync_secondary.setFixedHeight(30)
        self.btn_sync_secondary.clicked.connect(self._on_sync_banner_secondary)
        sb_l.addWidget(self.btn_sync_secondary)

        self.btn_sync_next = SmoothBrassButton("Next", variant="ghost", font_size=8, hpad=8)
        self.btn_sync_next.setFixedHeight(30)
        self.btn_sync_next.setToolTip("Show next album with missing tracks")
        self.btn_sync_next.clicked.connect(self._on_sync_banner_next)
        self.btn_sync_next.setVisible(False)
        sb_l.addWidget(self.btn_sync_next)

        self.btn_sync_dismiss = SmoothBrassButton("×", variant="ghost", font_size=11, hpad=6)
        self.btn_sync_dismiss.setFixedSize(28, 28)
        self.btn_sync_dismiss.setToolTip("Dismiss notice")
        self.btn_sync_dismiss.clicked.connect(self._on_sync_banner_dismiss)
        sb_l.addWidget(self.btn_sync_dismiss)

        self.sync_banner.setVisible(False)
        layout.addWidget(self.sync_banner)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)

        lbl_tl = QLabel("TRACKLIST")
        lbl_tl.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        lbl_tl.setStyleSheet("color: #877f73; letter-spacing: 1px;")
        filter_row.addWidget(lbl_tl)

        self.input_track_search = QLineEdit()
        self.input_track_search.setPlaceholderText("Search tracks by title, quality, or notes...")
        self.input_track_search.setFixedHeight(30)
        self.input_track_search.setStyleSheet(INPUT_DARK)
        self.input_track_search.textChanged.connect(lambda _t: self._track_search_timer.start())
        filter_row.addWidget(self.input_track_search, 1)

        self.filter_bar = BrassSegmentedBar(["All Entries", "Available Only", "Missing Only"])
        self.filter_bar.setFixedHeight(30)
        self.filter_bar.selection_changed.connect(self._on_filter_changed)
        filter_row.addWidget(self.filter_bar)
        layout.addLayout(filter_row)

        self.dl_table = SmoothTableWidget(0, 6)
        self.dl_table.setHorizontalHeaderLabels(["#", "TRACK TITLE", "LENGTH", "QUALITY", "LEAK DATE", "STATUS"])
        self.dl_table.setStyleSheet(TABLE_DARK)
        self.dl_table.setAlternatingRowColors(True)
        self.dl_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.dl_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.dl_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.dl_table.verticalHeader().setVisible(False)
        self.dl_table.verticalHeader().setDefaultSectionSize(28)
        self.dl_table.setShowGrid(False)

        hdr = self.dl_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.dl_table.setColumnWidth(0, 44)
        self.dl_table.setColumnWidth(2, 74)
        self.dl_table.setColumnWidth(3, 108)
        self.dl_table.setColumnWidth(4, 118)
        self.dl_table.setColumnWidth(5, 114)

        layout.addWidget(self.dl_table, 1)
        return page

    @staticmethod
    def _make_meta_pill(text: str, gold: bool = False) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        if gold:
            lbl.setStyleSheet(
                "color: #f3cf82; background-color: #2b2112; border: 1px solid #634a22; border-radius: 5px; padding: 2px 8px;"
            )
        else:
            lbl.setStyleSheet(
                "color: #a8a094; background-color: #161411; border: 1px solid #2c2822; border-radius: 5px; padding: 2px 8px;"
            )
        return lbl

    def _build_auto_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        cfg_card = MachinedStudioCard()
        cl = QVBoxLayout(cfg_card)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.setSpacing(8)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        self.lbl_auto_source_hdr = QLabel("COVER SOURCE")
        self.lbl_auto_source_hdr.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        self.lbl_auto_source_hdr.setStyleSheet("color: #c89d4e; letter-spacing: 1px; background: transparent;")
        mode_row.addWidget(self.lbl_auto_source_hdr)

        self.auto_mode_bar = BrassSegmentedBar(["Official Auto-Fetch", "Local Covers Folder"])
        self.auto_mode_bar.setFixedHeight(30)
        self.auto_mode_bar.selection_changed.connect(self._on_auto_mode_changed)
        mode_row.addWidget(self.auto_mode_bar)
        mode_row.addStretch()

        self.btn_auto_find = SmoothBrassButton("Auto-Find All Covers", variant="primary", font_size=9, hpad=16)
        self.btn_auto_find.setFixedHeight(31)
        self.btn_auto_find.clicked.connect(self.run_match_preview)
        mode_row.addWidget(self.btn_auto_find)
        cl.addLayout(mode_row)

        r1 = QHBoxLayout()
        r1.setSpacing(8)
        l1 = QLabel("Music Library")
        l1.setFixedWidth(104)
        l1.setStyleSheet("color: #c9c1b4; font-weight: 600; background: transparent;")
        r1.addWidget(l1)
        self.input_songs_root = QLineEdit(self.default_downloads)
        self.input_songs_root.setFixedHeight(30)
        self.input_songs_root.setStyleSheet(INPUT_DARK)
        r1.addWidget(self.input_songs_root, 1)
        b_br1 = SmoothBrassButton("Browse", variant="secondary", font_size=9, hpad=12)
        b_br1.setFixedHeight(30)
        b_br1.clicked.connect(self.browse_songs_root)
        r1.addWidget(b_br1)
        b_scan = SmoothBrassButton("Scan Library", variant="secondary", font_size=9, hpad=12)
        b_scan.setFixedHeight(30)
        b_scan.clicked.connect(self.rescan_songs_root)
        r1.addWidget(b_scan)
        cl.addLayout(r1)

        self.local_covers_row_wrap = QWidget()
        self.local_covers_row_wrap.setStyleSheet("background: transparent;")
        r2 = QHBoxLayout(self.local_covers_row_wrap)
        r2.setContentsMargins(0, 0, 0, 0)
        r2.setSpacing(8)
        l2 = QLabel("Covers Folder")
        l2.setFixedWidth(104)
        l2.setStyleSheet("color: #c9c1b4; font-weight: 600; background: transparent;")
        r2.addWidget(l2)
        self.input_covers_dir = QLineEdit()
        self.input_covers_dir.setPlaceholderText("Folder containing album cover PNG / JPG artwork...")
        self.input_covers_dir.setFixedHeight(30)
        self.input_covers_dir.setStyleSheet(INPUT_DARK)
        r2.addWidget(self.input_covers_dir, 1)
        b_br2 = SmoothBrassButton("Browse", variant="secondary", font_size=9, hpad=12)
        b_br2.setFixedHeight(30)
        b_br2.clicked.connect(self.browse_covers_dir)
        r2.addWidget(b_br2)
        self.local_covers_row_wrap.setVisible(False)
        cl.addWidget(self.local_covers_row_wrap)

        opt_row = QHBoxLayout()
        opt_row.setSpacing(10)
        self.sw_auto_convert = BrassPillSwitch(checked=True)
        opt_row.addWidget(self.sw_auto_convert)
        opt_lbl = QLabel("Convert stubborn formats (.wav, .wma, .ogg, .opus) to 320k MP3 (WMP11 compatible)")
        opt_lbl.setStyleSheet("color: #b8b0a3; font-size: 12px; background: transparent;")
        opt_row.addWidget(opt_lbl)
        opt_row.addStretch()
        cl.addLayout(opt_row)
        layout.addWidget(cfg_card)

        body_row = QHBoxLayout()
        body_row.setSpacing(11)

        self.auto_table = SmoothTableWidget(0, 5)
        self.auto_table.setHorizontalHeaderLabels(["ALBUM FOLDER", "TRACKS", "MATCHED COVER ART", "SOURCE", "STATUS"])
        self.auto_table.setStyleSheet(TABLE_DARK)
        self.auto_table.setAlternatingRowColors(True)
        self.auto_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.auto_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.auto_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.auto_table.verticalHeader().setVisible(False)
        self.auto_table.verticalHeader().setDefaultSectionSize(28)
        self.auto_table.setShowGrid(False)
        ah = self.auto_table.horizontalHeader()
        ah.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        ah.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        ah.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        ah.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        ah.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.auto_table.setColumnWidth(1, 62)
        self.auto_table.setColumnWidth(3, 118)
        self.auto_table.setColumnWidth(4, 86)
        self.auto_table.itemSelectionChanged.connect(self._on_auto_row_selected)
        body_row.addWidget(self.auto_table, 1)

        preview_card = MachinedStudioCard(hero=True)
        preview_card.setFixedWidth(246)
        pl = QVBoxLayout(preview_card)
        pl.setContentsMargins(14, 14, 14, 14)
        pl.setSpacing(9)

        self.lbl_auto_preview_hdr = QLabel("AUTO COVER PREVIEW")
        self.lbl_auto_preview_hdr.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        self.lbl_auto_preview_hdr.setStyleSheet("color: #c89d4e; letter-spacing: 1px; background: transparent;")
        pl.addWidget(self.lbl_auto_preview_hdr)

        self.lbl_auto_album = QLabel("Select an album row")
        self.lbl_auto_album.setWordWrap(True)
        self.lbl_auto_album.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        self.lbl_auto_album.setStyleSheet("color: #f6efe2; background: transparent;")
        pl.addWidget(self.lbl_auto_album)

        av_wrap = QHBoxLayout()
        av_wrap.addStretch()
        self.auto_vinyl = VinylSleeveWidget(sleeve_size=132, clickable=False)
        av_wrap.addWidget(self.auto_vinyl)
        av_wrap.addStretch()
        pl.addLayout(av_wrap)

        self.lbl_auto_source = QLabel("Ye Tracker Official + iTunes HD")
        self.lbl_auto_source.setWordWrap(True)
        self.lbl_auto_source.setFont(QFont("Cascadia Mono", 8, QFont.Weight.Normal))
        self.lbl_auto_source.setStyleSheet("color: #a69e92; background: transparent;")
        pl.addWidget(self.lbl_auto_source)

        pl.addStretch()
        line = QFrame()
        line.setProperty("class", "hairline")
        pl.addWidget(line)

        btn_apply = SmoothBrassButton("Apply All Matched Covers", variant="primary", font_size=9, hpad=14)
        btn_apply.setFixedHeight(36)
        btn_apply.clicked.connect(self.apply_auto_matches)
        pl.addWidget(btn_apply)

        body_row.addWidget(preview_card)
        layout.addLayout(body_row, 1)
        return page

    def _build_manual_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        left_col = QVBoxLayout()
        left_col.setSpacing(8)

        lhdr = QHBoxLayout()
        lbl = QLabel("LOCAL ALBUM LIBRARY")
        lbl.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        lbl.setStyleSheet("color: #877f73; letter-spacing: 1px;")
        lhdr.addWidget(lbl)
        lhdr.addStretch()
        btn_rescan = SmoothBrassButton("Rescan Library", variant="secondary", font_size=9, hpad=12)
        btn_rescan.setFixedHeight(28)
        btn_rescan.clicked.connect(self.rescan_songs_root)
        lhdr.addWidget(btn_rescan)
        left_col.addLayout(lhdr)

        self.manual_table = SmoothTableWidget(0, 4)
        self.manual_table.setHorizontalHeaderLabels(["ALBUM FOLDER", "TRACKS", "ASSIGNED COVER", "STATUS"])
        self.manual_table.setStyleSheet(TABLE_DARK)
        self.manual_table.setAlternatingRowColors(True)
        self.manual_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.manual_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.manual_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.manual_table.verticalHeader().setVisible(False)
        self.manual_table.verticalHeader().setDefaultSectionSize(28)
        self.manual_table.setShowGrid(False)
        mh = self.manual_table.horizontalHeader()
        mh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        mh.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        mh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        mh.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.manual_table.setColumnWidth(1, 66)
        self.manual_table.setColumnWidth(3, 94)
        self.manual_table.itemSelectionChanged.connect(self.on_manual_album_selected)
        left_col.addWidget(self.manual_table, 1)

        layout.addLayout(left_col, 1)

        right_card = MachinedStudioCard(hero=True)
        right_card.setFixedWidth(280)
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(10)

        self.lbl_manual_preview_hdr = QLabel("COVER INSPECTOR")
        self.lbl_manual_preview_hdr.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        self.lbl_manual_preview_hdr.setStyleSheet("color: #c89d4e; letter-spacing: 1px; background: transparent;")
        rl.addWidget(self.lbl_manual_preview_hdr)

        self.lbl_manual_album = QLabel("No album selected")
        self.lbl_manual_album.setWordWrap(True)
        self.lbl_manual_album.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        self.lbl_manual_album.setStyleSheet("color: #f6efe2; background: transparent;")
        rl.addWidget(self.lbl_manual_album)

        vinyl_wrap = QHBoxLayout()
        vinyl_wrap.addStretch()
        self.manual_vinyl = VinylSleeveWidget(sleeve_size=156, clickable=True)
        self.manual_vinyl.clicked.connect(self.pick_cover_for_selected_album)
        vinyl_wrap.addWidget(self.manual_vinyl)
        vinyl_wrap.addStretch()
        rl.addLayout(vinyl_wrap)

        btn_pick = SmoothBrassButton("Select Cover Image...", variant="primary", font_size=9, hpad=14)
        btn_pick.setFixedHeight(34)
        btn_pick.clicked.connect(self.pick_cover_for_selected_album)
        rl.addWidget(btn_pick)

        btn_rm = SmoothBrassButton("Remove Assigned Cover", variant="secondary", font_size=9, hpad=12)
        btn_rm.setFixedHeight(30)
        btn_rm.clicked.connect(self.clear_cover_for_selected_album)
        rl.addWidget(btn_rm)

        btn_next = SmoothBrassButton("Next Album", variant="secondary", font_size=9, hpad=12)
        btn_next.setFixedHeight(30)
        btn_next.clicked.connect(self.select_next_album)
        rl.addWidget(btn_next)

        rl.addStretch()
        line = QFrame()
        line.setProperty("class", "hairline")
        rl.addWidget(line)

        btn_apply_m = SmoothBrassButton("Apply All Assigned Covers", variant="primary", font_size=9, hpad=14)
        btn_apply_m.setFixedHeight(36)
        btn_apply_m.clicked.connect(self.apply_manual_assignments)
        rl.addWidget(btn_apply_m)

        layout.addWidget(right_card)
        return page

    def _build_single_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        card = MachinedStudioCard(hero=True)
        cl = QHBoxLayout(card)
        cl.setContentsMargins(20, 18, 20, 18)
        cl.setSpacing(20)

        self.single_vinyl = VinylSleeveWidget(sleeve_size=132, clickable=True)
        self.single_vinyl.clicked.connect(self.browse_single_cover)
        cl.addWidget(self.single_vinyl, 0, Qt.AlignmentFlag.AlignTop)

        form = QVBoxLayout()
        form.setSpacing(10)

        hdr = QLabel("Single Folder Artwork & 320k WMP11 Converter")
        hdr.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        hdr.setStyleSheet("color: #f8f2e6; background: transparent;")
        form.addWidget(hdr)

        sub = QLabel("Embed high-res cover art into every audio track in a folder and repair/convert incompatible audio to 320kbps MP3.")
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #968e82; font-size: 12px; background: transparent;")
        form.addWidget(sub)

        r1 = QHBoxLayout()
        r1.setSpacing(8)
        l1 = QLabel("Target Folder")
        l1.setFixedWidth(96)
        l1.setStyleSheet("color: #cfc7ba; font-weight: 600; background: transparent;")
        r1.addWidget(l1)
        self.input_single_folder = QLineEdit()
        self.input_single_folder.setPlaceholderText("Select an album folder containing audio tracks...")
        self.input_single_folder.setFixedHeight(32)
        self.input_single_folder.setStyleSheet(INPUT_DARK)
        r1.addWidget(self.input_single_folder, 1)
        b1 = SmoothBrassButton("Browse", variant="secondary", font_size=9, hpad=12)
        b1.setFixedHeight(32)
        b1.clicked.connect(self.browse_single_folder)
        r1.addWidget(b1)
        form.addLayout(r1)

        r2 = QHBoxLayout()
        r2.setSpacing(8)
        l2 = QLabel("Cover Image")
        l2.setFixedWidth(96)
        l2.setStyleSheet("color: #cfc7ba; font-weight: 600; background: transparent;")
        r2.addWidget(l2)
        self.input_single_cover = QLineEdit()
        self.input_single_cover.setPlaceholderText("Select cover image (JPG, PNG, WEBP)...")
        self.input_single_cover.setFixedHeight(32)
        self.input_single_cover.setStyleSheet(INPUT_DARK)
        r2.addWidget(self.input_single_cover, 1)
        b2 = SmoothBrassButton("Browse", variant="secondary", font_size=9, hpad=12)
        b2.setFixedHeight(32)
        b2.clicked.connect(self.browse_single_cover)
        r2.addWidget(b2)
        form.addLayout(r2)

        opt = QHBoxLayout()
        opt.setSpacing(10)
        self.sw_single_convert = BrassPillSwitch(checked=True)
        self.sw_single_convert.toggled.connect(lambda c: self.sw_auto_convert.setChecked(c))
        self.sw_auto_convert.toggled.connect(lambda c: self.sw_single_convert.setChecked(c))
        opt.addWidget(self.sw_single_convert)
        ol = QLabel("Convert incompatible files (.wav, .wma, .ogg, .opus, corrupt audio) to 320k MP3")
        ol.setStyleSheet("color: #bfb7aa; font-size: 12px; background: transparent;")
        opt.addWidget(ol)
        opt.addStretch()
        form.addLayout(opt)

        act = QHBoxLayout()
        btn_go = SmoothBrassButton("Apply Artwork && Convert Folder", variant="primary", font_size=9, hpad=18)
        btn_go.setFixedHeight(38)
        btn_go.clicked.connect(self.apply_single_folder)
        act.addWidget(btn_go)
        act.addStretch()
        form.addLayout(act)

        cl.addLayout(form, 1)
        layout.addWidget(card)

        fmt_card = MachinedStudioCard(left_accent=True)
        fl = QHBoxLayout(fmt_card)
        fl.setContentsMargins(16, 12, 16, 12)
        fl.setSpacing(10)
        self.lbl_fmt_hdr = QLabel("SUPPORTED MASTERING FORMATS")
        self.lbl_fmt_hdr.setFont(QFont("Cascadia Mono", 8, QFont.Weight.DemiBold))
        self.lbl_fmt_hdr.setStyleSheet("color: #c89d4e; background: transparent;")
        fl.addWidget(self.lbl_fmt_hdr)
        fl.addStretch()
        fmts = QLabel("MP3  ·  FLAC  ·  M4A / ALAC  ·  WAV  ·  OGG  ·  OPUS  ·  AIFF  ·  WMA")
        fmts.setFont(QFont("Cascadia Mono", 8, QFont.Weight.Normal))
        fmts.setStyleSheet("color: #9f978b; background: transparent;")
        fl.addWidget(fmts)
        layout.addWidget(fmt_card)

        layout.addStretch()
        return page

    def _build_bottom_dock(self) -> MachinedStudioCard:
        dock = MachinedStudioCard()
        dl = QVBoxLayout(dock)
        dl.setContentsMargins(14, 10, 14, 10)
        dl.setSpacing(7)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.lbl_global_status = QLabel("Ready")
        self.lbl_global_status.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        self.lbl_global_status.setStyleSheet("color: #e4ddd1; background: transparent;")
        top.addWidget(self.lbl_global_status, 1)

        self.lbl_speed = QLabel("")
        self.lbl_speed.setMinimumWidth(86)
        self.lbl_speed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_speed.setFont(QFont("Cascadia Mono", 9, QFont.Weight.Bold))
        self.lbl_speed.setStyleSheet("color: #e5b85e; background: transparent;")
        top.addWidget(self.lbl_speed)

        self.btn_toggle_log = SmoothBrassButton("Hide Log", variant="secondary", font_size=8, hpad=10)
        self.btn_toggle_log.setFixedHeight(25)
        self.btn_toggle_log.clicked.connect(self._toggle_log_console)
        top.addWidget(self.btn_toggle_log)

        btn_clear = SmoothBrassButton("Clear", variant="secondary", font_size=8, hpad=10)
        btn_clear.setFixedHeight(25)
        btn_clear.clicked.connect(lambda: self.log_console.clear())
        top.addWidget(btn_clear)
        dl.addLayout(top)

        self.prog_bar = StudioProgressBar()
        dl.addWidget(self.prog_bar)

        self.log_console = QPlainTextEdit()
        self.log_console.setReadOnly(True)
        self.log_console.setFixedHeight(72)
        self.log_console.setStyleSheet("""
            QPlainTextEdit {
                background-color: #090807;
                color: #b7afa2;
                border: 1px solid #221f1a;
                border-radius: 6px;
                padding: 4px 8px;
                font-family: 'Cascadia Mono', Consolas, monospace;
                font-size: 10.5px;
            }
        """)
        self.log_panel = CollapsibleLogPanel(self.log_console, expanded_height=72)
        dl.addWidget(self.log_panel)
        return dock

    def _toggle_log_console(self) -> None:
        self._log_visible = not self._log_visible
        self.log_panel.set_expanded(self._log_visible, animate=True)
        self.btn_toggle_log.setText("Hide Log" if self._log_visible else "Show Log")

    def _switch_page(self, index: int, animate: bool = True) -> None:
        self._active_page_idx = index
        if animate:
            self.pages.set_current_index_animated(index)
        else:
            self.pages.setCurrentIndex(index)

        titles = ["Vault Downloader", "Auto Cover Match", "Cover Studio", "Folder Converter"]
        self.lbl_page_title.setText(titles[index])
        self.source_bar.setVisible(index == 0)
        self.btn_refresh.setVisible(index == 0)

        for i, (btn, icon_kind) in enumerate(self.nav_buttons):
            active = i == index
            btn.setChecked(active)
            btn.setIcon(StudioIconFactory.create_nav_icon(icon_kind, active, active_hex=self._current_theme.hex_accent_text()))
            if active:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        color: #ffffff;
                        border: none;
                        border-radius: 6px;
                        padding: 0 10px 0 12px;
                        text-align: left;
                        font-family: 'Segoe UI', sans-serif;
                        font-size: 12.5px;
                        font-weight: 600;
                    }
                """)
                self.nav_rail.set_active_button(btn, animate=animate)
            else:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        color: #8f8c88;
                        border: none;
                        border-radius: 6px;
                        padding: 0 10px 0 12px;
                        text-align: left;
                        font-family: 'Segoe UI', sans-serif;
                        font-size: 12.5px;
                    }
                    QPushButton:hover {
                        color: #f4f2ee;
                    }
                """)

        if index == 0 and self.current_album_name:
            self._apply_era_theme(self.current_album_name)

    def _apply_era_theme(self, album_name: str, pixmap: QPixmap | None = None) -> None:
        th = resolve_era_theme(album_name, pixmap)
        self._current_theme = th

        self.canvas.set_theme(th)
        self.sidebar.set_theme(th)
        self.nav_rail.set_theme(th)
        self.prog_bar.set_theme(th)
        self.album_combo.set_theme(th)

        for cls in (MachinedStudioCard, SmoothBrassButton, BrassSegmentedBar, BrassPillSwitch, VinylSleeveWidget, SmoothTableWidget):
            for w in self.findChildren(cls):
                w.set_theme(th)

        acc_txt = th.hex_accent_text()
        prim_hex = th.hex_primary()
        bd_sub = th.border_subtle().name()
        bd_acc = th.border_accent().name()
        pill_bg = th.dark_fill(0.24).name()
        sel_bg = th.dark_fill(0.32).name()
        surf_bg = th.surface_tint.name()
        card_top = th.dark_card_top().name()
        card_bot = th.dark_card_bot().name()

        self.lbl_brand_sub.setStyleSheet(f"color: {acc_txt}; background: transparent;")
        self.lbl_speed.setStyleSheet(f"color: {acc_txt}; background: transparent;")
        self.lbl_sync_head.setStyleSheet(f"color: {acc_txt}; letter-spacing: 0.8px; background: transparent;")
        self.lbl_auto_source_hdr.setStyleSheet(f"color: {acc_txt}; letter-spacing: 1px; background: transparent;")
        self.lbl_auto_preview_hdr.setStyleSheet(f"color: {acc_txt}; letter-spacing: 1px; background: transparent;")
        self.lbl_manual_preview_hdr.setStyleSheet(f"color: {acc_txt}; letter-spacing: 1px; background: transparent;")
        self.lbl_fmt_hdr.setStyleSheet(f"color: {acc_txt}; background: transparent;")

        self.pill_avail.setStyleSheet(
            f"color: {acc_txt}; background-color: {pill_bg}; border: 1px solid {bd_acc}; border-radius: 5px; padding: 2px 8px;"
        )
        self.lbl_catalog_stats.setStyleSheet(
            f"color: {acc_txt}; background-color: {pill_bg}; border: 1px solid {bd_acc}; border-radius: 6px; padding: 0 10px;"
        )

        input_qss = f"""
            QLineEdit {{
                background-color: {surf_bg};
                color: #f4f2ee;
                border: 1px solid {bd_sub};
                border-radius: 6px;
                padding: 0 10px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border-color: {prim_hex};
            }}
        """
        for le in (
            self.input_era_search,
            self.input_dest,
            self.input_track_search,
            self.input_songs_root,
            self.input_covers_dir,
            self.input_single_folder,
            self.input_single_cover,
        ):
            le.setStyleSheet(input_qss)

        self.album_combo.setStyleSheet(f"""
            QComboBox {{
                combobox-popup: 0;
                background-color: {card_bot};
                color: #f4f2ee;
                border: 1px solid {bd_sub};
                border-radius: 6px;
                padding: 0 28px 0 10px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 12.5px;
                font-weight: 600;
            }}
            QComboBox:hover {{
                border-color: {bd_acc};
            }}
            QComboBox::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 28px;
                border-left: 1px solid {bd_sub};
            }}
            QComboBox::down-arrow {{
                image: url({_CHEVRON_URL});
                width: 11px;
                height: 7px;
            }}
        """)

        table_qss = f"""
            QTableWidget {{
                background-color: {surf_bg};
                alternate-background-color: {card_bot};
                color: #eceae6;
                border: 1px solid {bd_sub};
                border-radius: 8px;
                gridline-color: {card_top};
                selection-background-color: {sel_bg};
                selection-color: #ffffff;
                outline: none;
                font-family: 'Segoe UI', sans-serif;
                font-size: 12px;
            }}
            QTableWidget::item {{
                padding: 4px 8px;
                border-bottom: 1px solid {card_top};
            }}
            QHeaderView::section {{
                background-color: {card_top};
                color: #969290;
                border: none;
                border-bottom: 1px solid {bd_sub};
                padding: 6px 8px;
                font-family: 'Cascadia Mono', Consolas, monospace;
                font-size: 10.5px;
                font-weight: 600;
            }}
            QScrollBar:vertical {{
                background: {surf_bg};
                width: 9px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical {{
                background: {bd_acc};
                border-radius: 4px;
                min-height: 24px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {prim_hex};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """
        for tbl in (self.dl_table, self.auto_table, self.manual_table):
            tbl.setStyleSheet(table_qss)

        for i, (btn, icon_kind) in enumerate(self.nav_buttons):
            active = (i == self._active_page_idx)
            btn.setIcon(StudioIconFactory.create_nav_icon(icon_kind, active, active_hex=acc_txt))
        self.btn_refresh.setIcon(StudioIconFactory.create_nav_icon("refresh", True, 14, active_hex=acc_txt))

        acc_brush = QBrush(th.accent_text())
        for row in range(self.dl_table.rowCount()):
            q_item = self.dl_table.item(row, 3)
            if q_item is not None:
                q_up = q_item.text().upper()
                if any(k in q_up for k in ("CDQ", "CD ", "LOSSLESS", "OG")):
                    q_item.setForeground(acc_brush)
            s_item = self.dl_table.item(row, 5)
            if s_item is not None and "Missing" in s_item.text():
                s_item.setForeground(acc_brush)
        self._update_local_pill()

    def append_log(self, msg: str) -> None:
        self.log_console.appendPlainText(msg)

    def _on_source_changed(self, idx: int) -> None:
        self.mode = "unreleased" if idx == 0 else "copies"
        self.pill_source.setText("UNRELEASED" if idx == 0 else "ALBUM COPY")
        self._refresh_album_combo()
        self._scan_library_sync_async()

    def _on_filter_changed(self, idx: int) -> None:
        self.track_filter_mode = {0: "all", 1: "available", 2: "missing"}.get(idx, "all")
        self._populate_track_table()
        self._refresh_sync_banner()

    def on_refresh_data(self) -> None:
        self._dismissed_sync_keys.clear()
        self.lbl_catalog_stats.setText("Refreshing...")
        self.load_catalogs_async(force_refresh=True)

    def load_catalogs_async(self, force_refresh: bool = False) -> None:
        self.lbl_global_status.setText("Loading Ye Tracker catalogue...")
        self.prog_bar.set_progress(0.18, True)

        def worker():
            try:
                unreleased = tracker.load_unreleased_catalog(self.cache_dir, force_refresh=force_refresh)
                copies = tracker.load_album_copies_catalog(self.cache_dir, force_refresh=force_refresh)
                art = cover_art.build_or_load_art_catalog(self.cache_dir, force_refresh=force_refresh)
                if not self._closing:
                    try:
                        self.signals.catalogs_loaded.emit(unreleased, copies, art)
                    except RuntimeError:
                        pass
            except Exception as exc:
                if not self._closing:
                    try:
                        self.signals.catalog_error.emit(str(exc))
                    except RuntimeError:
                        pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_catalogs_loaded(self, unreleased: dict, copies: dict, art: dict) -> None:
        self.unreleased_catalog = unreleased
        self.copies_catalog = copies
        self.art_catalog = art
        self.prog_bar.set_progress(0.0, False)

        u_cnt = sum(1 for v in unreleased.values() if any(t.get("is_downloadable") for t in v))
        c_cnt = sum(1 for v in copies.values() if any(t.get("is_downloadable") for t in v))
        self.lbl_side_catalog.setText(f"{u_cnt} eras · {c_cnt} zips")
        self.lbl_global_status.setText(f"Catalogue ready: {u_cnt} unreleased eras, {c_cnt} album copies loaded.")
        self.append_log(f"[STATUS] Loaded {u_cnt} unreleased eras & {c_cnt} album copies.")
        self._refresh_album_combo()
        self._prefetch_catalog_covers_async()
        self.rescan_songs_root()
        self._scan_library_sync_async()

    def _get_cover_icon(self, album_name: str):
        cache_p = cover_art.official_cover_cache_path(album_name, self.cache_dir)
        if cache_p in self._icon_cache:
            return self._icon_cache[cache_p]
        if os.path.isfile(cache_p) and os.path.getsize(cache_p) > 1200:
            icon = make_rounded_cover_icon(cache_p, 22)
            self._icon_cache[cache_p] = icon
            return icon
        return self._default_combo_icon

    def _refresh_combo_icon_for_album(self, album_name: str, cover_path: str) -> None:
        if not cover_path or not os.path.isfile(cover_path):
            return
        icon = make_rounded_cover_icon(cover_path, 22)
        self._icon_cache[cover_path] = icon
        target_era = album_name.split(" - ", 1)[0].strip().lower()
        for idx in range(self.album_combo.count()):
            txt = self.album_combo.itemText(idx)
            if txt == album_name or txt.split(" - ", 1)[0].strip().lower() == target_era:
                self.album_combo.setItemIcon(idx, icon)

    def _prefetch_catalog_covers_async(self) -> None:
        missing = []
        for album_name, tracks in self.unreleased_catalog.items():
            if not any(t.get("is_downloadable") for t in tracks):
                continue
            cp = cover_art.official_cover_cache_path(album_name, self.cache_dir)
            if not (os.path.isfile(cp) and os.path.getsize(cp) > 1200):
                missing.append(album_name)
        if not missing:
            return

        def worker():
            def on_each(_done, _total, name, path, label, src):
                if path and not self._closing:
                    try:
                        self.signals.cover_thumb_ready.emit(name, path, label, src)
                    except RuntimeError:
                        pass

            cover_art.prefetch_all_official_covers(missing, self.cache_dir, self.art_catalog, progress_callback=on_each, max_workers=6)

        threading.Thread(target=worker, daemon=True).start()

    def _on_catalog_error(self, err: str) -> None:
        self.prog_bar.set_progress(0.0, False)
        self.lbl_global_status.setText("Error loading tracker catalogue.")
        self.append_log(f"[ERROR] {err}")
        QMessageBox.critical(self, "Tracker Connection Error", f"Failed fetching tracker data:\n{err}")

    def _refresh_album_combo(self) -> None:
        source = self.unreleased_catalog if self.mode == "unreleased" else self.copies_catalog
        q = self.input_era_search.text().strip().lower()
        names = []
        for album_name, tracks in source.items():
            if any(t.get("is_downloadable") for t in tracks):
                if not q or q in album_name.lower():
                    names.append(album_name)
        names.sort(key=lambda s: s.lower())

        prev = self.album_combo.currentText()
        self.album_combo.blockSignals(True)
        self.album_combo.clear()
        for name in names:
            self.album_combo.addItem(self._get_cover_icon(name), name)
        if prev in names:
            self.album_combo.setCurrentText(prev)
        elif names:
            self.album_combo.setCurrentIndex(0)
        self.album_combo.blockSignals(False)

        if names:
            self._on_album_selected(self.album_combo.currentText())
        else:
            self.current_album_name = ""
            self.current_tracks = []
            self.lbl_hero_album.setText("No matching eras")
            self.lbl_catalog_stats.setText("0 matches")
            self._populate_track_table()

    def _on_album_selected(self, album_name: str) -> None:
        if not album_name:
            return
        self.current_album_name = album_name
        self._banner_completion_info = None
        source = self.unreleased_catalog if self.mode == "unreleased" else self.copies_catalog
        self.current_tracks = source.get(album_name, [])
        self.current_sync_report = self.library_sync_reports.get(album_name)

        dl_count = sum(1 for t in self.current_tracks if t.get("is_downloadable"))
        total = len(self.current_tracks)
        self.lbl_hero_album.setText(album_name)
        self.lbl_catalog_stats.setText(f"{dl_count} / {total} playable")
        self.pill_avail.setText(f"{dl_count} TRACKS")
        self.pill_source.setText("UNRELEASED" if self.mode == "unreleased" else "ALBUM COPY")

        self._update_local_pill()
        self._populate_track_table()
        self._update_dl_cover_preview()
        self._refresh_sync_banner()
        self._check_current_album_sync()

    def _on_dest_changed(self) -> None:
        dest = self.input_dest.text().strip()
        if dest:
            self.input_songs_root.setText(dest)
        self._dismissed_sync_keys.clear()
        self._check_current_album_sync()
        self._scan_library_sync_async()

    def _check_current_album_sync(self) -> None:
        album = self.current_album_name
        tracks = list(self.current_tracks)
        dest_root = self.input_dest.text().strip()
        self._album_sync_gen += 1
        gen = self._album_sync_gen
        if not album or not tracks or not dest_root:
            self.current_sync_report = None
            self._update_local_pill()
            self._refresh_sync_banner()
            return

        def worker():
            try:
                rep = library_sync.check_album_sync(album, tracks, dest_root)
            except Exception:
                rep = None
            if not self._closing:
                try:
                    self.signals.album_sync_ready.emit(gen, rep)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_album_sync_ready(self, gen: int, report) -> None:
        if gen != self._album_sync_gen:
            return
        self.current_sync_report = report
        if isinstance(report, library_sync.AlbumSyncReport):
            if report.folder_exists and report.local_audio_count > 0:
                self.library_sync_reports[report.album_name] = report
            else:
                self.library_sync_reports.pop(report.album_name, None)
        self._update_local_pill()
        self._populate_track_table()
        self._update_sidebar_sync_stat()
        self._refresh_sync_banner()

    def _scan_library_sync_async(self) -> None:
        dest_root = self.input_dest.text().strip()
        catalog = dict(self.unreleased_catalog if self.mode == "unreleased" else self.copies_catalog)
        self._library_sync_gen += 1
        gen = self._library_sync_gen
        if not dest_root or not catalog:
            self.library_sync_reports = {}
            self._update_sidebar_sync_stat()
            self._refresh_sync_banner()
            return
        self.lbl_side_sync.setText("Scanning...")

        def worker():
            try:
                reports = library_sync.scan_downloaded_library(catalog, dest_root)
            except Exception:
                reports = {}
            if not self._closing:
                try:
                    self.signals.library_sync_ready.emit(gen, reports)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_library_sync_ready(self, gen: int, reports: dict) -> None:
        if gen != self._library_sync_gen:
            return
        self.library_sync_reports = reports
        if self.current_album_name in reports:
            self.current_sync_report = reports[self.current_album_name]
            self._update_local_pill()
            self._populate_track_table()
        self._update_sidebar_sync_stat()
        self._refresh_sync_banner()

    def _update_sidebar_sync_stat(self) -> None:
        total_albums = len(self.library_sync_reports)
        if total_albums == 0:
            self.lbl_side_sync.setText("No local eras")
            return
        albums_missing = sum(1 for r in self.library_sync_reports.values() if r.missing_count > 0)
        total_missing = sum(r.missing_count for r in self.library_sync_reports.values())
        if albums_missing == 0:
            self.lbl_side_sync.setText(f"{total_albums} synced")
        else:
            self.lbl_side_sync.setText(f"{total_missing} missing ({albums_missing})")

    def _update_local_pill(self) -> None:
        rep = self.current_sync_report
        if rep is None or not rep.folder_exists or rep.local_audio_count <= 0:
            self.pill_local.setVisible(False)
            return
        self.pill_local.setVisible(True)
        if rep.missing_count == 0:
            self.pill_local.setText(f"{rep.have_count}/{rep.total_downloadable} COMPLETE")
            self.pill_local.setStyleSheet(
                "color: #4ade80; background-color: #112319; border: 1px solid #26593a; border-radius: 5px; padding: 2px 8px;"
            )
        else:
            th = self._current_theme
            acc_txt = th.hex_accent_text()
            pill_bg = th.dark_fill(0.26).name()
            bd_acc = th.border_accent().name()
            self.pill_local.setText(f"{rep.have_count}/{rep.total_downloadable} ON DISK · {rep.missing_count} MISSING")
            self.pill_local.setStyleSheet(
                f"color: {acc_txt}; background-color: {pill_bg}; border: 1px solid {bd_acc}; border-radius: 5px; padding: 2px 8px;"
            )

    def _cross_library_missing_candidates(self) -> list[library_sync.AlbumSyncReport]:
        cands = []
        for name, rep in self.library_sync_reports.items():
            if name == self.current_album_name:
                continue
            if not rep.folder_exists or rep.missing_count <= 0:
                continue
            key = f"cross:{name}:{rep.missing_count}"
            if key in self._dismissed_sync_keys:
                continue
            cands.append(rep)
        cands.sort(key=lambda r: (r.missing_count, r.album_name.lower()))
        return cands

    def _refresh_sync_banner(self) -> None:
        if self._banner_completion_info is not None:
            head, body, _folder = self._banner_completion_info
            self._active_banner_report = None
            self.lbl_sync_head.setText(head)
            self.lbl_sync_body.setText(body)
            self.btn_sync_primary.setText("Open Folder")
            self.btn_sync_primary.setEnabled(True)
            self.btn_sync_primary.setVisible(True)
            self.btn_sync_secondary.setVisible(False)
            self.btn_sync_next.setVisible(False)
            self.sync_banner.setVisible(True)
            return

        rep = self.current_sync_report
        if rep is not None and rep.folder_exists and rep.missing_count > 0:
            key = f"album:{rep.album_name}:{rep.missing_count}"
            if key not in self._dismissed_sync_keys:
                head, body = library_sync.format_missing_prompt(rep, is_current_album=True)
                self._active_banner_report = rep
                self._active_banner_is_current = True
                self.lbl_sync_head.setText(head)
                self.lbl_sync_body.setText(body)
                self.btn_sync_primary.setText(
                    "Download Track" if rep.missing_count == 1 else f"Download Missing ({rep.missing_count})"
                )
                self.btn_sync_primary.setEnabled(not self.is_downloading)
                self.btn_sync_primary.setVisible(True)
                self.btn_sync_secondary.setText("Show All" if self.track_filter_mode == "missing" else "Show Missing")
                self.btn_sync_secondary.setVisible(True)
                self.btn_sync_next.setVisible(False)
                self.sync_banner.setVisible(True)
                return

        cands = self._cross_library_missing_candidates()
        if cands:
            idx = self._cross_alert_idx % len(cands)
            other = cands[idx]
            head, body = library_sync.format_missing_prompt(other, is_current_album=False)
            self._active_banner_report = other
            self._active_banner_is_current = False
            self.lbl_sync_head.setText(head)
            self.lbl_sync_body.setText(body)
            self.btn_sync_primary.setText(
                "Download Track" if other.missing_count == 1 else f"Download Missing ({other.missing_count})"
            )
            self.btn_sync_primary.setEnabled(not self.is_downloading)
            self.btn_sync_primary.setVisible(True)
            self.btn_sync_secondary.setText("Open Album")
            self.btn_sync_secondary.setVisible(True)
            if len(cands) > 1:
                self.btn_sync_next.setText(f"Next ({idx + 1}/{len(cands)})")
                self.btn_sync_next.setVisible(True)
            else:
                self.btn_sync_next.setVisible(False)
            self.sync_banner.setVisible(True)
            return

        self._active_banner_report = None
        self.sync_banner.setVisible(False)

    def _on_sync_banner_primary(self) -> None:
        if self._banner_completion_info is not None:
            folder = self._banner_completion_info[2]
            if folder and os.path.isdir(folder):
                self._open_folder_native(folder)
            else:
                self.open_current_folder()
            return
        rep = self._active_banner_report
        if rep is None or not rep.missing_tracks:
            return
        self.start_download(
            selected_only=False,
            album_override=rep.album_name,
            tracks_override=list(rep.missing_tracks),
        )

    def _on_sync_banner_secondary(self) -> None:
        rep = self._active_banner_report
        if rep is None:
            return
        if self._active_banner_is_current:
            if self.track_filter_mode == "missing":
                self.track_filter_mode = "all"
                self.filter_bar.select_index(0, emit_signal=False, animate=True)
            else:
                self.track_filter_mode = "missing"
                self.filter_bar.select_index(2, emit_signal=False, animate=True)
            self._populate_track_table()
            self._refresh_sync_banner()
        else:
            if self.input_era_search.text().strip():
                self.input_era_search.clear()
                self._refresh_album_combo()
            idx = self.album_combo.findText(rep.album_name)
            if idx >= 0:
                self.album_combo.setCurrentIndex(idx)
                self.track_filter_mode = "missing"
                self.filter_bar.select_index(2, emit_signal=False, animate=True)
                self._populate_track_table()

    def _on_sync_banner_next(self) -> None:
        cands = self._cross_library_missing_candidates()
        if len(cands) > 1:
            self._cross_alert_idx = (self._cross_alert_idx + 1) % len(cands)
            self._refresh_sync_banner()

    def _on_sync_banner_dismiss(self) -> None:
        if self._banner_completion_info is not None:
            self._banner_completion_info = None
            self._refresh_sync_banner()
            return
        rep = self._active_banner_report
        if rep is not None:
            prefix = "album" if self._active_banner_is_current else "cross"
            self._dismissed_sync_keys.add(f"{prefix}:{rep.album_name}:{rep.missing_count}")
        self._refresh_sync_banner()

    def _populate_track_table(self) -> None:
        q = self.input_track_search.text().strip().lower()
        rep = self.current_sync_report
        has_local = bool(rep is not None and rep.folder_exists and rep.local_audio_count > 0)
        downloaded_set = rep.downloaded_indices if has_local else set()

        filtered: list[tuple[int, dict]] = []
        for orig_idx, t in enumerate(self.current_tracks):
            is_dl = bool(t.get("is_downloadable"))
            if self.track_filter_mode == "available" and not is_dl:
                continue
            if self.track_filter_mode == "missing":
                if not is_dl:
                    continue
                if has_local and orig_idx in downloaded_set:
                    continue
            if q:
                hay = f"{t.get('name', '')} {t.get('quality', '')} {t.get('notes', '')} {t.get('leak_date', '')}".lower()
                if q not in hay:
                    continue
            filtered.append((orig_idx, t))
        self.visible_tracks = [t for _i, t in filtered]

        self.dl_table.setUpdatesEnabled(False)
        try:
            self.dl_table.setRowCount(len(filtered))
            mono = QFont("Cascadia Mono", 9)
            bold_mono = QFont("Cascadia Mono", 8, QFont.Weight.Bold)
            acc_brush = QBrush(self._current_theme.accent_text())

            for row, (orig_idx, t) in enumerate(filtered):
                is_dl = bool(t.get("is_downloadable"))
                on_disk = has_local and (orig_idx in downloaded_set)
                is_missing = has_local and is_dl and not on_disk

                num_item = QTableWidgetItem(f"{row + 1:02d}")
                num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                num_item.setFont(mono)
                num_item.setForeground(QBrush(QColor("#7d766b")))

                name_item = QTableWidgetItem(t.get("name", "Unknown"))
                if is_missing:
                    name_item.setForeground(QBrush(QColor("#ffffff")))
                elif on_disk:
                    name_item.setForeground(QBrush(QColor("#d8d3ca")))
                else:
                    name_item.setForeground(QBrush(QColor("#f4eee3" if is_dl else "#7a746a")))
                if t.get("notes"):
                    name_item.setToolTip(t.get("notes", ""))

                len_item = QTableWidgetItem(t.get("length", "") or "-")
                len_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                len_item.setFont(mono)
                len_item.setForeground(QBrush(QColor("#9c9589")))

                qual_txt = (t.get("quality", "") or "-").strip()
                qual_item = QTableWidgetItem(qual_txt)
                qual_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                qual_item.setFont(bold_mono)
                q_up = qual_txt.upper()
                if "CDQ" in q_up or "CD " in q_up or "LOSSLESS" in q_up or "OG" in q_up:
                    qual_item.setForeground(acc_brush)
                elif "HQ" in q_up or "HIGH" in q_up:
                    qual_item.setForeground(QBrush(QColor("#ded6c8")))
                else:
                    qual_item.setForeground(QBrush(QColor("#7d766b")))

                date_item = QTableWidgetItem(t.get("leak_date", "") or t.get("file_date", "") or "-")
                date_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                date_item.setFont(mono)
                date_item.setForeground(QBrush(QColor("#8e877c")))

                if on_disk:
                    src_item = QTableWidgetItem("✓ On Disk")
                    src_item.setForeground(QBrush(QColor("#4ade80")))
                elif is_missing:
                    src_item = QTableWidgetItem("● Missing")
                    src_item.setForeground(acc_brush)
                elif is_dl:
                    src_item = QTableWidgetItem("● Available")
                    src_item.setForeground(QBrush(QColor("#4ade80")))
                else:
                    src_item = QTableWidgetItem("○ No Link")
                    src_item.setForeground(QBrush(QColor("#645f57")))
                src_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                src_item.setFont(bold_mono)

                self.dl_table.setItem(row, 0, num_item)
                self.dl_table.setItem(row, 1, name_item)
                self.dl_table.setItem(row, 2, len_item)
                self.dl_table.setItem(row, 3, qual_item)
                self.dl_table.setItem(row, 4, date_item)
                self.dl_table.setItem(row, 5, src_item)
        finally:
            self.dl_table.setUpdatesEnabled(True)

    @staticmethod
    def _format_art_pill_label(raw_label: str, fallback: str) -> str:
        cleaned = re.sub(r"\s*[\[\(].*?[\]\)]", "", str(raw_label or "")).strip()
        if not cleaned:
            cleaned = re.sub(r"\s*[\[\(].*?[\]\)]", "", str(fallback or "")).strip() or str(fallback or "")
        return cleaned[:24].upper()

    def _update_dl_cover_preview(self) -> None:
        if self.dl_custom_cover_path and os.path.isfile(self.dl_custom_cover_path):
            pm = QPixmap(self.dl_custom_cover_path)
            if not pm.isNull():
                self.dl_vinyl.set_cover_pixmap(pm, self.current_album_name, "CUSTOM ART")
                self.pill_art.setText(f"CUSTOM: {os.path.basename(self.dl_custom_cover_path)[:18]}")
                self._apply_era_theme(self.current_album_name, pm)
                return

        album = self.current_album_name
        self.pill_art.setText("OFFICIAL ART")
        if not album:
            self.dl_vinyl.set_cover_pixmap(None, "YE ARCHIVE", "")
            self._apply_era_theme("")
            return

        bundled_path, bundled_lbl = cover_art.get_bundled_cover(album)
        if bundled_path and os.path.isfile(bundled_path):
            pm = QPixmap(bundled_path)
            if not pm.isNull():
                self.dl_vinyl.set_cover_pixmap(pm, album, "CUSTOM COVER")
                self.pill_art.setText("CUSTOM COVER")
                self._apply_era_theme(album, pm)
                return

        official_path = cover_art.official_cover_cache_path(album, self.cache_dir)
        if os.path.isfile(official_path) and os.path.getsize(official_path) > 1200:
            pm = QPixmap(official_path)
            if not pm.isNull():
                self.dl_vinyl.set_cover_pixmap(pm, album, "OFFICIAL ART")
                self.pill_art.setText("OFFICIAL ART")
                self._apply_era_theme(album, pm)
                return

        self._apply_era_theme(album)
        self.dl_vinyl.set_cover_pixmap(None, album, "FETCHING..." if self.art_catalog else "")
        if album in self._thumb_inflight:
            return
        self._thumb_inflight.add(album)

        def fetch_thumb():
            try:
                path, label, src = cover_art.fetch_and_cache_canonical_cover(
                    album, self.cache_dir, self.art_catalog, allow_itunes=True
                )
                if not self._closing:
                    try:
                        self.signals.cover_thumb_ready.emit(album, path or "", label, src)
                    except RuntimeError:
                        pass
            except Exception:
                if not self._closing:
                    try:
                        self.signals.cover_thumb_ready.emit(album, "", "", "")
                    except RuntimeError:
                        pass
            finally:
                self._thumb_inflight.discard(album)

        threading.Thread(target=fetch_thumb, daemon=True).start()

    def _on_cover_thumb_ready(self, album: str, thumb_path: str, label: str, src: str) -> None:
        if thumb_path and os.path.isfile(thumb_path):
            self._refresh_combo_icon_for_album(album, thumb_path)
        if album != self.current_album_name or self.dl_custom_cover_path:
            return
        if thumb_path and os.path.isfile(thumb_path):
            pm = QPixmap(thumb_path)
            if not pm.isNull():
                badge = src if src else "OFFICIAL ART"
                self.dl_vinyl.set_cover_pixmap(pm, album, badge)
                self.pill_art.setText(badge.upper()[:16])
                self._apply_era_theme(album, pm)
                return
        self.dl_vinyl.set_cover_pixmap(None, album, "ARCHIVE")

    def on_pick_dl_custom_cover(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Custom Cover Image",
            "",
            "Image files (*.jpg *.jpeg *.png *.webp *.bmp *.tiff);;All files (*.*)",
        )
        if file_path:
            self.dl_custom_cover_path = file_path
            self._update_dl_cover_preview()
            self.append_log(f"[ART] Custom cover set: {os.path.basename(file_path)}")

    def on_reset_dl_custom_cover(self) -> None:
        self.dl_custom_cover_path = None
        self._update_dl_cover_preview()
        self.append_log("[ART] Reset cover to official Ye Tracker artwork.")

    def on_browse_dest(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Download Destination", self.input_dest.text())
        if chosen:
            self.input_dest.setText(chosen)
            self.input_songs_root.setText(chosen)
            self._on_dest_changed()

    def on_set_spotify_folder(self) -> None:
        music_dir = os.path.join(os.path.expanduser("~"), "Music", "YeTracker")
        self.input_dest.setText(music_dir)
        self.input_songs_root.setText(music_dir)
        self.lbl_global_status.setText(f"Destination set to Spotify Local Files: {music_dir}")
        self._on_dest_changed()

    def show_spotify_instructions(self) -> None:
        dlg = SpotifyGuideDialog(self)
        dlg.exec()

    @staticmethod
    def _open_folder_native(folder: str) -> None:
        norm = os.path.normpath(folder)
        if os.name == "nt":
            os.startfile(norm)
        else:
            subprocess.Popen(["xdg-open", norm])

    def open_current_folder(self) -> None:
        folder = self.last_download_folder or self.input_dest.text().strip()
        if folder and os.path.isdir(folder):
            self._open_folder_native(folder)
        else:
            QMessageBox.information(self, "Folder Not Found", "Download an album or choose an existing folder first.")

    def start_download(self, selected_only: bool = False, album_override: str | None = None, tracks_override: list[dict] | None = None) -> None:
        if self.is_downloading:
            return
        album = album_override or self.current_album_name
        source = self.unreleased_catalog if self.mode == "unreleased" else self.copies_catalog
        full_album_tracks = source.get(album, self.current_tracks if album == self.current_album_name else [])
        if not album or not (tracks_override or full_album_tracks):
            QMessageBox.warning(self, "No Album Selected", "Choose an album or era first.")
            return

        if tracks_override is not None:
            tracks_to_get = list(tracks_override)
        elif selected_only:
            sel_rows = sorted({idx.row() for idx in self.dl_table.selectedIndexes()})
            tracks_to_get = [self.visible_tracks[r] for r in sel_rows if 0 <= r < len(self.visible_tracks)]
            if not tracks_to_get:
                QMessageBox.information(self, "No Tracks Selected", "Highlight one or more tracks in the table first.")
                return
        else:
            tracks_to_get = list(full_album_tracks)

        downloadable = [t for t in tracks_to_get if t.get("is_downloadable")]
        if not downloadable:
            QMessageBox.information(self, "No Audio Links", f"No downloadable audio links found for '{album}'.")
            return

        dest_dir = self.input_dest.text().strip()
        if not dest_dir:
            QMessageBox.warning(self, "Destination Missing", "Specify a destination folder first.")
            return

        self.is_downloading = True
        self._banner_completion_info = None
        self.cancel_event.clear()
        self.btn_download_all.setEnabled(False)
        self.btn_download_sel.setEnabled(False)
        self.btn_sync_primary.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.dl_vinyl.set_spinning(True)
        self.canvas.set_busy(True)
        self.sidebar.set_busy(True)
        self.hero_deck.set_accent(True)
        self.prog_bar.set_progress(0.02, True)
        self.lbl_speed.setText("")

        custom_cover = self.dl_custom_cover_path if album == self.current_album_name else None

        def worker():
            def on_progress(bytes_downloaded, total_bytes, track_index, total_tracks, track_name, speed=0, status=""):
                track_pct = (bytes_downloaded / total_bytes) if total_bytes > 0 else 0.0
                overall = ((track_index - 1 + track_pct) / max(1, total_tracks))
                spd = ""
                if speed > 1048576:
                    spd = f"{speed / 1048576:.1f} MB/s"
                elif speed > 1024:
                    spd = f"{speed / 1024:.0f} KB/s"
                self.signals.dl_progress.emit(overall, track_index, total_tracks, track_name, spd, status)

            def on_status(msg):
                self.signals.dl_status.emit(msg)

            target_folder, succ, fail = downloader.download_album(
                album_name=album,
                tracks=tracks_to_get,
                base_output_dir=dest_dir,
                cache_dir=self.cache_dir,
                custom_cover_path=custom_cover,
                progress_callback=on_progress,
                status_callback=on_status,
                cancel_event=self.cancel_event,
                full_album_tracks=full_album_tracks,
            )
            self.signals.dl_finished.emit(album, succ, fail, target_folder, self.cancel_event.is_set())

        threading.Thread(target=worker, daemon=True).start()

    def _on_dl_progress(self, frac: float, idx: int, total: int, name: str, spd: str, status: str) -> None:
        self.prog_bar.set_progress(frac, True)
        self.lbl_speed.setText(spd)
        self.lbl_global_status.setText(f"Downloading [{idx}/{total}] {name} ({status})")

    def _on_dl_status(self, msg: str) -> None:
        self.lbl_global_status.setText(msg)
        self.append_log(f"[STATUS] {msg}")

    def stop_download(self) -> None:
        if self.is_downloading:
            self.cancel_event.set()
            self.lbl_global_status.setText("Stopping download...")

    def _on_dl_finished(self, album: str, succ: int, fail: int, target_folder: str, cancelled: bool) -> None:
        self.is_downloading = False
        self.last_download_folder = target_folder
        self.btn_download_all.setEnabled(True)
        self.btn_download_sel.setEnabled(True)
        self.btn_sync_primary.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.dl_vinyl.set_spinning(False)
        self.canvas.set_busy(False)
        self.sidebar.set_busy(False)
        self.hero_deck.set_accent(False)
        self.lbl_speed.setText("")

        if cancelled:
            self.prog_bar.set_progress(0.0, False)
            self.lbl_global_status.setText(f"Download stopped ({succ} tracks saved to {album}).")
            self.append_log(f"[STOPPED] {album}: {succ} track(s) saved to {target_folder}")
            self._banner_completion_info = (
                f"TRANSFER STOPPED · {album.upper()}",
                f"Saved {succ} track(s) to your local folder before stopping.",
                target_folder,
            )
        else:
            self.prog_bar.set_progress(1.0, False)
            fail_note = f", {fail} unavailable" if fail > 0 else ""
            self.lbl_global_status.setText(f"Completed '{album}': {succ} track(s) saved{fail_note}.")
            self.append_log(f"[DONE] {album}: {succ} saved{fail_note} -> {target_folder}")
            self._banner_completion_info = (
                f"TRANSFER COMPLETE · {album.upper()}",
                f"Saved {succ} track(s){fail_note} straight to your local folder (no popups).",
                target_folder,
            )
            self.rescan_songs_root()

        self._refresh_sync_banner()
        self._check_current_album_sync()
        self._scan_library_sync_async()

    def browse_songs_root(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Music Library Folder", self.input_songs_root.text())
        if folder:
            self.input_songs_root.setText(folder)
            self.rescan_songs_root()

    def browse_covers_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Covers Directory", self.input_covers_dir.text())
        if folder:
            self.input_covers_dir.setText(folder)
            self.run_match_preview()

    def browse_single_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Target Music Folder", self.input_single_folder.text())
        if folder:
            self.input_single_folder.setText(folder)

    def browse_single_cover(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Cover Image",
            "",
            "Image files (*.jpg *.jpeg *.png *.webp *.bmp);;All files (*.*)",
        )
        if path:
            self.input_single_cover.setText(path)
            pm = QPixmap(path)
            if not pm.isNull():
                self.single_vinyl.set_cover_pixmap(pm, os.path.basename(path), "READY")

    def rescan_songs_root(self) -> None:
        folder = self.input_songs_root.text().strip()
        if not folder or not os.path.isdir(folder):
            self.lbl_side_library.setText("0 albums")
            return

        self._scan_gen += 1
        gen = self._scan_gen
        self.lbl_side_library.setText("Scanning...")

        def worker():
            try:
                albums = scan_music_directory(folder)
                total_songs = sum(len(a["songs"]) for a in albums)
                if not self._closing:
                    try:
                        self.signals.library_scanned.emit(gen, albums, total_songs)
                    except RuntimeError:
                        pass
            except Exception:
                if not self._closing:
                    try:
                        self.signals.library_scanned.emit(gen, [], 0)
                    except RuntimeError:
                        pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_library_scanned(self, gen: int, albums: list, total_songs: int) -> None:
        if gen != self._scan_gen:
            return
        self.discovered_albums = albums
        self.lbl_side_library.setText(f"{len(self.discovered_albums)} albums")
        self.lbl_global_status.setText(f"Scanned {len(self.discovered_albums)} album folder(s) ({total_songs} tracks).")

        self.manual_assignments.clear()
        self.manual_table.setUpdatesEnabled(False)
        try:
            self.manual_table.setRowCount(len(self.discovered_albums))
            mono = QFont("Cascadia Mono", 9)
            for idx, album in enumerate(self.discovered_albums):
                i0 = QTableWidgetItem(album["name"])
                i1 = QTableWidgetItem(str(len(album["songs"])))
                i1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                i1.setFont(mono)
                i2 = QTableWidgetItem("(None)")
                i2.setForeground(QBrush(QColor("#756f66")))
                i3 = QTableWidgetItem("Unassigned")
                i3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                i3.setForeground(QBrush(QColor("#80796f")))
                self.manual_table.setItem(idx, 0, i0)
                self.manual_table.setItem(idx, 1, i1)
                self.manual_table.setItem(idx, 2, i2)
                self.manual_table.setItem(idx, 3, i3)
        finally:
            self.manual_table.setUpdatesEnabled(True)

        if self._pending_match_preview or self.auto_mode == "official" or self.input_covers_dir.text().strip():
            self._pending_match_preview = False
            self.run_match_preview()

    def _on_auto_mode_changed(self, idx: int) -> None:
        self.auto_mode = "official" if idx == 0 else "local"
        is_local = (self.auto_mode == "local")
        self.local_covers_row_wrap.setVisible(is_local)
        self.btn_auto_find.setText("Match Local Folder" if is_local else "Auto-Find All Covers")
        if self.discovered_albums:
            if not is_local or self.input_covers_dir.text().strip():
                self.run_match_preview()

    def _on_auto_row_selected(self) -> None:
        row = self.auto_table.currentRow()
        if row < 0 or row >= len(self.discovered_albums):
            return
        album = self.discovered_albums[row]
        self.lbl_auto_album.setText(f"{album['name']} ({len(album['songs'])} tracks)")
        cov_path = self.auto_matches.get(album["path"])
        label, src = self.auto_match_meta.get(album["path"], ("", ""))
        if cov_path and os.path.isfile(cov_path):
            pm = QPixmap(cov_path)
            if not pm.isNull():
                self.auto_vinyl.set_cover_pixmap(pm, album["name"], src or "MATCHED")
                self.lbl_auto_source.setText(f"{label}  ·  {src}" if label else (src or "Ready"))
                if self._active_page_idx == 1:
                    self._apply_era_theme(album["name"], pm)
                return
        self.auto_vinyl.set_cover_pixmap(None, album["name"], "NO MATCH")
        self.lbl_auto_source.setText("No cover matched yet")
        if self._active_page_idx == 1:
            self._apply_era_theme(album["name"])

    def run_match_preview(self) -> None:
        if not self.discovered_albums:
            self._pending_match_preview = True
            self.rescan_songs_root()
            return
        if self.auto_mode == "official":
            self._run_official_auto_match()
            return

        covers_dir = self.input_covers_dir.text().strip()
        if not covers_dir or not os.path.isdir(covers_dir):
            self.lbl_global_status.setText("Select a local Covers Folder or switch to Official Auto-Fetch.")
            return

        catalog = build_images_catalog(covers_dir)
        self.auto_matches.clear()
        self.auto_match_meta.clear()
        self.auto_table.setUpdatesEnabled(False)
        try:
            self.auto_table.setRowCount(len(self.discovered_albums))
            mono = QFont("Cascadia Mono", 9)

            matched = 0
            for idx, album in enumerate(self.discovered_albums):
                item, reason, _score = find_best_cover_match(album["name"], catalog)
                c0 = QTableWidgetItem(album["name"])
                c1 = QTableWidgetItem(str(len(album["songs"])))
                c1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                c1.setFont(mono)
                if item:
                    matched += 1
                    self.auto_matches[album["path"]] = item["path"]
                    self.auto_match_meta[album["path"]] = (item["filename"], reason.upper())
                    c2 = QTableWidgetItem(item["filename"])
                    c2.setForeground(QBrush(QColor("#f1e4c6")))
                    c3 = QTableWidgetItem(reason.upper())
                    c3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    c3.setFont(QFont("Cascadia Mono", 8, QFont.Weight.Bold))
                    c3.setForeground(QBrush(QColor("#e8bd64")))
                    c4 = QTableWidgetItem("● Ready")
                    c4.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    c4.setForeground(QBrush(QColor("#4ade80")))
                else:
                    c2 = QTableWidgetItem("(No match)")
                    c2.setForeground(QBrush(QColor("#6e685f")))
                    c3 = QTableWidgetItem("NONE")
                    c3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    c3.setFont(mono)
                    c3.setForeground(QBrush(QColor("#6e685f")))
                    c4 = QTableWidgetItem("Skipped")
                    c4.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    c4.setForeground(QBrush(QColor("#787167")))

                self.auto_table.setItem(idx, 0, c0)
                self.auto_table.setItem(idx, 1, c1)
                self.auto_table.setItem(idx, 2, c2)
                self.auto_table.setItem(idx, 3, c3)
                self.auto_table.setItem(idx, 4, c4)
        finally:
            self.auto_table.setUpdatesEnabled(True)

        self.lbl_global_status.setText(f"Matched {matched} of {len(self.discovered_albums)} album(s) from local folder.")
        if self.discovered_albums:
            self.auto_table.selectRow(0)

    def _run_official_auto_match(self) -> None:
        self._auto_fetch_gen += 1
        gen = self._auto_fetch_gen
        albums = list(self.discovered_albums)
        self.auto_matches.clear()
        self.auto_match_meta.clear()

        self.auto_table.setUpdatesEnabled(False)
        try:
            self.auto_table.setRowCount(len(albums))
            mono = QFont("Cascadia Mono", 9)
            for idx, album in enumerate(albums):
                c0 = QTableWidgetItem(album["name"])
                c1 = QTableWidgetItem(str(len(album["songs"])))
                c1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                c1.setFont(mono)
                c2 = QTableWidgetItem("Searching official artwork...")
                c2.setForeground(QBrush(QColor("#9c9589")))
                c3 = QTableWidgetItem("...")
                c3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                c3.setFont(mono)
                c3.setForeground(QBrush(QColor("#80796f")))
                c4 = QTableWidgetItem("Queued")
                c4.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                c4.setForeground(QBrush(QColor("#9c9589")))
                self.auto_table.setItem(idx, 0, c0)
                self.auto_table.setItem(idx, 1, c1)
                self.auto_table.setItem(idx, 2, c2)
                self.auto_table.setItem(idx, 3, c3)
                self.auto_table.setItem(idx, 4, c4)
        finally:
            self.auto_table.setUpdatesEnabled(True)

        self.lbl_global_status.setText(f"Auto-finding official covers for {len(albums)} album(s)...")
        self.prog_bar.set_progress(0.05, True)

        def worker():
            matched_cnt = 0
            total = len(albums)
            done = 0
            for album in albums:
                if self._closing or gen != self._auto_fetch_gen:
                    return
                path, label, src = cover_art.fetch_and_cache_canonical_cover(
                    album["name"], self.cache_dir, self.art_catalog, allow_itunes=True
                )
                done += 1
                if path:
                    matched_cnt += 1
                if not self._closing and gen == self._auto_fetch_gen:
                    try:
                        self.signals.auto_cover_progress.emit(done, total, album["path"], path or "", label, src)
                    except RuntimeError:
                        return
            if not self._closing and gen == self._auto_fetch_gen:
                try:
                    self.signals.auto_cover_done.emit(matched_cnt, total)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_auto_cover_progress(self, done: int, total: int, album_path: str, cover_path: str, label: str, src: str) -> None:
        self.prog_bar.set_progress(done / max(1, total), done < total)
        row_idx = -1
        for idx, album in enumerate(self.discovered_albums):
            if album["path"] == album_path:
                row_idx = idx
                break
        if row_idx < 0 or row_idx >= self.auto_table.rowCount():
            return

        bold_mono = QFont("Cascadia Mono", 8, QFont.Weight.Bold)
        if cover_path and os.path.isfile(cover_path):
            self.auto_matches[album_path] = cover_path
            self.auto_match_meta[album_path] = (label or os.path.basename(cover_path), src or "OFFICIAL")
            c2 = QTableWidgetItem(label or os.path.basename(cover_path))
            c2.setForeground(QBrush(QColor("#f1e4c6")))
            c3 = QTableWidgetItem(src or "OFFICIAL")
            c3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            c3.setFont(bold_mono)
            c3.setForeground(QBrush(QColor("#e8bd64" if src == "YE TRACKER" else "#93c5fd")))
            c4 = QTableWidgetItem("● Ready")
            c4.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            c4.setForeground(QBrush(QColor("#4ade80")))
        else:
            c2 = QTableWidgetItem("(No official match)")
            c2.setForeground(QBrush(QColor("#6e685f")))
            c3 = QTableWidgetItem("NONE")
            c3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            c3.setFont(QFont("Cascadia Mono", 8))
            c3.setForeground(QBrush(QColor("#6e685f")))
            c4 = QTableWidgetItem("Skipped")
            c4.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            c4.setForeground(QBrush(QColor("#787167")))

        self.auto_table.setItem(row_idx, 2, c2)
        self.auto_table.setItem(row_idx, 3, c3)
        self.auto_table.setItem(row_idx, 4, c4)
        if row_idx == self.auto_table.currentRow() or (self.auto_table.currentRow() < 0 and row_idx == 0):
            if self.auto_table.currentRow() < 0:
                self.auto_table.selectRow(0)
            else:
                self._on_auto_row_selected()

    def _on_auto_cover_done(self, matched: int, total: int) -> None:
        self.prog_bar.set_progress(0.0, False)
        self.lbl_global_status.setText(f"Auto-matched {matched} of {total} album(s) with official cover art. Ready to apply.")
        self.append_log(f"[AUTO-ART] Resolved official covers for {matched}/{total} library albums.")
        if total > 0 and self.auto_table.currentRow() < 0:
            self.auto_table.selectRow(0)

    def on_manual_album_selected(self) -> None:
        row = self.manual_table.currentRow()
        if row < 0 or row >= len(self.discovered_albums):
            return
        album = self.discovered_albums[row]
        self.lbl_manual_album.setText(f"{album['name']} ({len(album['songs'])} tracks)")

        assigned = self.manual_assignments.get(album["path"])
        if assigned and os.path.isfile(assigned):
            pm = QPixmap(assigned)
            self.manual_vinyl.set_cover_pixmap(pm, album["name"], "ASSIGNED")
            if self._active_page_idx == 2:
                self._apply_era_theme(album["name"], pm)
            return
        existing = os.path.join(album["path"], "cover.jpg")
        if os.path.isfile(existing):
            pm = QPixmap(existing)
            self.manual_vinyl.set_cover_pixmap(pm, album["name"], "EXISTING")
            if self._active_page_idx == 2:
                self._apply_era_theme(album["name"], pm)
        else:
            self.manual_vinyl.set_cover_pixmap(None, album["name"], "NO COVER")
            if self._active_page_idx == 2:
                self._apply_era_theme(album["name"])

    def pick_cover_for_selected_album(self) -> None:
        row = self.manual_table.currentRow()
        if row < 0 or row >= len(self.discovered_albums):
            QMessageBox.information(self, "Select Album", "Select an album from the list first.")
            return
        album = self.discovered_albums[row]
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"Select cover image for {album['name']}",
            "",
            "Image files (*.jpg *.jpeg *.png *.webp *.bmp *.tiff);;All files (*.*)",
        )
        if path:
            self.manual_assignments[album["path"]] = path
            self.manual_table.item(row, 2).setText(os.path.basename(path))
            self.manual_table.item(row, 2).setForeground(QBrush(QColor("#f0e1c0")))
            self.manual_table.item(row, 3).setText("● Ready")
            self.manual_table.item(row, 3).setForeground(QBrush(QColor("#4ade80")))
            self.manual_vinyl.set_cover_pixmap(QPixmap(path), album["name"], "ASSIGNED")
            self.append_log(f"[STUDIO] Assigned '{os.path.basename(path)}' -> '{album['name']}'")

    def clear_cover_for_selected_album(self) -> None:
        row = self.manual_table.currentRow()
        if row < 0 or row >= len(self.discovered_albums):
            return
        album = self.discovered_albums[row]
        self.manual_assignments.pop(album["path"], None)
        self.manual_table.item(row, 2).setText("(None)")
        self.manual_table.item(row, 2).setForeground(QBrush(QColor("#756f66")))
        self.manual_table.item(row, 3).setText("Unassigned")
        self.manual_table.item(row, 3).setForeground(QBrush(QColor("#80796f")))
        self.manual_vinyl.set_cover_pixmap(None, album["name"], "NO COVER")

    def select_next_album(self) -> None:
        if not self.discovered_albums:
            return
        nxt = min(len(self.discovered_albums) - 1, max(0, self.manual_table.currentRow() + 1))
        self.manual_table.selectRow(nxt)

    def apply_auto_matches(self) -> None:
        if self.is_tagging_busy:
            return
        if not self.auto_matches:
            QMessageBox.information(self, "No Matches", "Click 'Auto-Find All Covers' first.")
            return
        tasks = [(a, self.auto_matches[a["path"]]) for a in self.discovered_albums if a["path"] in self.auto_matches]
        self.start_tagging_worker(tasks)

    def apply_manual_assignments(self) -> None:
        if self.is_tagging_busy:
            return
        if not self.manual_assignments:
            QMessageBox.information(self, "Nothing Assigned", "Assign at least one album cover first.")
            return
        tasks = [(a, self.manual_assignments[a["path"]]) for a in self.discovered_albums if a["path"] in self.manual_assignments]
        self.start_tagging_worker(tasks)

    def apply_single_folder(self) -> None:
        if self.is_tagging_busy:
            return
        folder = self.input_single_folder.text().strip()
        cover = self.input_single_cover.text().strip()
        if not folder or not os.path.isdir(folder):
            QMessageBox.warning(self, "Folder Required", "Select a valid music folder.")
            return
        if not cover or not os.path.isfile(cover):
            QMessageBox.warning(self, "Cover Required", "Select a valid cover image.")
            return
        songs = [f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in SUPPORTED_AUDIO_EXTENSIONS]
        if not songs:
            QMessageBox.information(self, "No Audio Files", "No supported audio tracks found in that folder.")
            return
        self.start_tagging_worker([({"path": folder, "name": os.path.basename(folder), "songs": songs}, cover)])

    def start_tagging_worker(self, tasks: list[tuple[dict, str]]) -> None:
        self.is_tagging_busy = True
        self.canvas.set_busy(True)
        self.sidebar.set_busy(True)
        self.auto_vinyl.set_spinning(True)
        self.manual_vinyl.set_spinning(True)
        self.single_vinyl.set_spinning(True)
        self.prog_bar.set_progress(0.02, True)

        total_songs = max(1, sum(len(a["songs"]) for a, _ in tasks))
        auto_convert = self.sw_auto_convert.isChecked()
        ffmpeg_exe = self.ffmpeg_exe

        def run_tasks():
            done = 0
            succ = 0
            fail = 0
            for album, cover_path in tasks:
                self.signals.tag_progress.emit(done / total_songs, f"Tagging '{album['name']}'...")
                try:
                    img_bytes, mime = load_and_prepare_image(cover_path)
                    sync_folder_artwork(album["path"], img_bytes)
                    for song in album["songs"]:
                        full_p = os.path.join(album["path"], song)
                        try:
                            _ok, final_path, note = process_single_song_tag(
                                full_p, img_bytes, mime, auto_convert=auto_convert, ffmpeg_exe=ffmpeg_exe
                            )
                            succ += 1
                            self.signals.tag_log.emit(f"[OK] {album['name']} / {os.path.basename(final_path)} ({note})")
                        except Exception as err:
                            fail += 1
                            self.signals.tag_log.emit(f"[FAILED] {song} -> {err}")
                        done += 1
                        self.signals.tag_progress.emit(done / total_songs, f"Tagging '{album['name']}' ({done}/{total_songs})")
                except Exception as exc:
                    self.signals.tag_log.emit(f"[ERROR] Could not load cover '{cover_path}': {exc}")
            self.signals.tag_finished.emit(succ, fail)

        threading.Thread(target=run_tasks, daemon=True).start()

    def _on_tag_progress(self, frac: float, msg: str) -> None:
        self.prog_bar.set_progress(frac, True)
        self.lbl_global_status.setText(msg)

    def _on_tag_finished(self, succ: int, fail: int) -> None:
        self.is_tagging_busy = False
        self.canvas.set_busy(False)
        self.sidebar.set_busy(False)
        self.auto_vinyl.set_spinning(False)
        self.manual_vinyl.set_spinning(False)
        self.single_vinyl.set_spinning(False)
        self.prog_bar.set_progress(1.0, False)
        self.lbl_global_status.setText(f"Artwork update complete: {succ} tagged, {fail} failed.")
        self.append_log(f"[DONE] Finished tagging: {succ} succeeded, {fail} failed.")
        QMessageBox.information(self, "Completed", f"Finished updating album artwork.\n{succ} song(s) tagged successfully.")

    def closeEvent(self, event) -> None:
        self._closing = True
        self._era_search_timer.stop()
        self._track_search_timer.stop()
        self.album_combo.stop_animations()
        self.dl_vinyl.stop_animations()
        self.auto_vinyl.stop_animations()
        self.manual_vinyl.stop_animations()
        self.single_vinyl.stop_animations()
        self.dl_table.stop_animations()
        self.auto_table.stop_animations()
        self.manual_table.stop_animations()
        self.prog_bar.stop_animations()
        super().closeEvent(event)


def _report_crash(exc: BaseException) -> None:
    log_path = os.path.join(app_paths.data_root(), "crash.log")
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    try:
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(tb)
    except Exception:
        pass
    try:
        ctypes.windll.user32.MessageBoxW(
            None,
            f"YeTracker Studio failed to start:\n\n{exc}\n\nDetails saved to:\n{log_path}",
            "YeTracker Studio Error",
            0x10,
        )
    except Exception:
        pass


def main() -> None:
    try:
        if os.name == "nt":
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("YeTracker.Studio.App")
            except Exception:
                pass
        app = QApplication.instance()
        owns_app = app is None
        if owns_app:
            app = QApplication(sys.argv)
        app.setStyle("Fusion")
        app.setApplicationName("YeTracker Studio")
        app.setWindowIcon(StudioIconFactory.create_app_icon())
        win = YeTrackerStudioWindow()
        win.show()
        if owns_app:
            sys.exit(app.exec())
    except Exception as exc:
        _report_crash(exc)
        raise


run_gui = main


if __name__ == "__main__":
    main()
