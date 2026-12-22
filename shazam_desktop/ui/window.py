"""The single frameless Liquid Glass window with its own title bar."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum, auto
from typing import Protocol

from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QGuiApplication,
    QHideEvent,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QMoveEvent,
    QPainter,
    QPaintEvent,
    QPalette,
    QShortcut,
    QShowEvent,
)
from PySide6.QtWidgets import QApplication, QButtonGroup, QLabel, QWidget

from shazam_desktop.controller import Controller
from shazam_desktop.errors import ErrorKind
from shazam_desktop.recognition.models import Track
from shazam_desktop.state import Phase, State
from shazam_desktop.ui.accessibility import SystemPreferences, read_system_preferences
from shazam_desktop.ui.animation import Fader
from shazam_desktop.ui.buttons import (
    RoundButton,
    SourceButton,
    TabButton,
    TextButton,
    WindowButton,
)
from shazam_desktop.ui.cover_loader import CoverLoader
from shazam_desktop.ui.glass import NativeBackdrop, create_backdrop
from shazam_desktop.ui.history import HistoryView
from shazam_desktop.ui.hover import HoverTracker
from shazam_desktop.ui.icons import Icon
from shazam_desktop.ui.messages import ERROR_COPY, IDLE_HINT, PHASE_TEXT
from shazam_desktop.ui.result import COVER_SIZE, CopyField, CoverView, GlyphView
from shazam_desktop.ui.settings_page import SettingsPage
from shazam_desktop.ui.source_menu import SourceMenu
from shazam_desktop.ui.status import LevelMeter, ShimmerLabel
from shazam_desktop.ui.surface import SHADOW_MARGIN, SurfaceMode, paint_surface
from shazam_desktop.ui.theme import Theme, build_theme, system_font

BODY_WIDTH = 340
BODY_HEIGHT = 404
RADIUS = 24.0
PAD = 16
HEADER_HEIGHT = 44
FOOTER_HEIGHT = 32
FOOTER_INSET = 14
MAIN_SIZE_HERO = 144
MAIN_SIZE_FOOTER = 52
HERO_CENTRE_Y = 164
COVER_TOP = 60


class View(Enum):
    IDLE = auto()
    BUSY = auto()
    RESULT = auto()
    ERROR = auto()


class _Themed(Protocol):
    def set_theme(self, theme: Theme) -> None: ...


class MainWindow(QWidget):
    """Fixed-size card: listen button, result or error. Owns no business logic."""

    def __init__(
        self,
        controller: Controller,
        *,
        preferences: Callable[[], SystemPreferences] = read_system_preferences,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        if controller.settings.always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowTitle("Shazam Desktop")

        self._controller = controller
        self._read_preferences = preferences
        self._prefs = preferences()
        self._theme = build_theme(self._wants_dark(), self._system_accent())
        self._backdrop: NativeBackdrop | None = None
        self._backdrop_tried = False
        self._native_active = False
        self._surface_ready = False
        self._margin = SHADOW_MARGIN
        self._view = View.IDLE
        self._anchor = QPoint(0, 0)
        self._placed = False
        self._applying = False
        self._drag_offset: QPoint | None = None
        self._hover_tracker = HoverTracker(self)
        self.quit_on_close = False  # set when there is no tray to reopen from

        self._body = QWidget(self)
        self._themed: list[_Themed] = []
        self._page = QWidget(self._body)  # everything on the Identify tab
        self._page.setGeometry(0, 0, BODY_WIDTH, BODY_HEIGHT)
        self._build_status()
        self._build_result()
        self._build_error()
        self._build_header()  # after the full-size layers, so it stays clickable
        self._build_controls()
        self._build_faders()
        self._build_behaviour()
        self._apply_theme()
        self._apply_preferences_to_children()
        self._refresh_source()
        self._apply_geometry()

    # ------------------------------------------------------------------ construction

    def _track(self, widget: _Themed) -> None:
        self._themed.append(widget)

    def _build_header(self) -> None:
        self._history_view = HistoryView(self._theme, self._body)
        self._history_view.setGeometry(
            8, HEADER_HEIGHT + 4, BODY_WIDTH - 16, BODY_HEIGHT - HEADER_HEIGHT - 12
        )
        self._history_view.hide()
        self._history_view.clear_requested.connect(self._controller.clear_history)
        self._identify_tab = TabButton("Identify", self._theme, self._body)
        self._history_tab = TabButton("History", self._theme, self._body)
        self._identify_tab.setChecked(True)
        self._identify_tab.move(10, (HEADER_HEIGHT - self._identify_tab.height()) // 2)
        self._history_tab.move(self._identify_tab.geometry().right() + 5, self._identify_tab.y())
        self._settings_page = SettingsPage(
            self._theme, self._controller.settings, self._controller.set_option, self._body
        )
        self._settings_page.setGeometry(
            10, HEADER_HEIGHT + 12, BODY_WIDTH - 20, BODY_HEIGHT - HEADER_HEIGHT - 24
        )
        self._settings_page.hide()
        self._settings_tab = TabButton("Settings", self._theme, self._body)
        self._settings_tab.move(self._history_tab.geometry().right() + 5, self._identify_tab.y())
        self._track(self._settings_page)
        tab_group = QButtonGroup(self)  # exclusive: exactly one page at a time
        for tab in (self._identify_tab, self._history_tab, self._settings_tab):
            tab_group.addButton(tab)
            self._track(tab)
        self._track(self._history_view)
        self._close_button = WindowButton(Icon.CLOSE, "Close", self._theme, self._body)
        self._minimize_button = WindowButton(Icon.MINIMIZE, "Minimize", self._theme, self._body)
        top = (HEADER_HEIGHT - WindowButton.SIZE) // 2
        close_x = BODY_WIDTH - 10 - WindowButton.SIZE
        self._close_button.move(close_x, top)
        self._minimize_button.move(close_x - WindowButton.SIZE - 4, top)
        self._track(self._close_button)
        self._track(self._minimize_button)

    def _build_status(self) -> None:
        self._status_group = QWidget(self._page)
        self._status = ShimmerLabel(self._theme, self._status_group)
        self._status.set_text(IDLE_HINT, animate=False)
        self._status.set_muted(True)
        self._meter = LevelMeter(self._theme, self._status_group)
        self._track(self._status)
        self._track(self._meter)

        width = BODY_WIDTH - 2 * PAD
        self._status_group.setGeometry(PAD, 252, width, 72)
        self._status.setGeometry(0, 0, width, 24)
        self._meter.move((width - self._meter.width()) // 2, 36)

    def _build_result(self) -> None:
        self._result_layer = QWidget(self._page)
        self._result_layer.setGeometry(0, 0, BODY_WIDTH, BODY_HEIGHT)
        self._cover = CoverView(self._theme, self._result_layer)
        self._cover.move((BODY_WIDTH - COVER_SIZE) // 2, COVER_TOP)
        self._title = CopyField(self._theme, emphasized=True, parent=self._result_layer)
        self._artist = CopyField(self._theme, emphasized=False, parent=self._result_layer)
        text_width = BODY_WIDTH - 2 * PAD
        text_top = COVER_TOP + COVER_SIZE + 14
        self._title.setGeometry(PAD, text_top, text_width, CopyField.HEIGHT)
        self._artist.setGeometry(PAD, text_top + CopyField.HEIGHT, text_width, CopyField.HEIGHT)
        for widget in (self._cover, self._title, self._artist):
            self._track(widget)
        self._loader = CoverLoader(self)
        self._loader.loaded.connect(self._cover.set_pixmap)

    def _build_error(self) -> None:
        self._error_layer = QWidget(self._page)
        self._error_layer.setGeometry(0, 0, BODY_WIDTH, BODY_HEIGHT)
        self._error_icon = GlyphView(Icon.WARNING, 56, self._error_layer)
        self._error_icon.move((BODY_WIDTH - 56) // 2, 108)
        width = BODY_WIDTH - 4 * PAD
        self._error_title = QLabel(self._error_layer)
        self._error_title.setFont(system_font(QFont.Weight.DemiBold))
        self._error_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._error_title.setGeometry(2 * PAD, 184, width, 24)
        self._error_hint = QLabel(self._error_layer)
        self._error_hint.setFont(system_font())
        self._error_hint.setWordWrap(True)
        self._error_hint.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self._error_hint.setGeometry(2 * PAD, 212, width, 60)

    def _build_controls(self) -> None:
        self._main = RoundButton(self._theme, self._page)
        self._source = SourceButton(self._theme, self._page)
        self._retry = TextButton("Try again", self._theme, self._page)
        for widget in (self._main, self._source, self._retry):
            self._track(widget)
        self._menu = SourceMenu(self._controller, self)
        self._menu.set_theme(self._theme)

    def _build_faders(self) -> None:
        self._result_fader = Fader(self._result_layer, visible=False)
        self._error_fader = Fader(self._error_layer, visible=False)
        self._main_fader = Fader(self._main, visible=True)
        self._source_fader = Fader(self._source, visible=True)
        self._retry_fader = Fader(self._retry, visible=False)

    def _build_behaviour(self) -> None:
        for tab in (self._identify_tab, self._history_tab, self._settings_tab):
            tab.toggled.connect(self._show_tab)
        self._controller.settings_changed.connect(self._apply_settings)
        self._controller.history_changed.connect(self._refresh_history)
        self._refresh_history()
        self._minimize_button.clicked.connect(self.showMinimized)
        self._close_button.clicked.connect(self.close)
        self._main.clicked.connect(self._controller.toggle)
        self._retry.clicked.connect(self._controller.start)
        self._source.clicked.connect(self._open_source_menu)
        self._controller.state_changed.connect(self.apply_state)
        self._controller.level_changed.connect(self.push_level)
        self._controller.source_changed.connect(self._refresh_source)
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_scheme_changed)

        quit_shortcut = QShortcut(QKeySequence("Ctrl+Q"), self)
        quit_shortcut.activated.connect(QApplication.quit)

    # ------------------------------------------------------------------ public API

    def present(self) -> None:
        """Show the window above everything else and focus it."""
        self._refresh_preferences()
        if not self._placed:
            self._place_initially()
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def apply_state(self, state: State) -> None:
        """Reflect a controller state: swap layers, resize and update the status line."""
        if state.phase is Phase.IDLE:
            view = View.IDLE
        elif state.active:
            view = View.BUSY
        elif state.phase is Phase.RESULT:
            view = View.RESULT
        else:
            view = View.ERROR

        if view in (View.IDLE, View.BUSY):
            self._update_status(state)
        if view is View.RESULT and state.track is not None:
            self._show_track(state.track)
        if view is View.ERROR and state.error is not None:
            self._show_error(state.error)

        busy = view is View.BUSY
        if view is not View.IDLE:
            self._identify_tab.setChecked(True)
        self._main.set_glyph(Icon.STOP if busy else Icon.MIC, active=busy)
        self._status.set_shown(view in (View.IDLE, View.BUSY))
        self._meter.set_shown(busy)
        self._result_fader.set_visible(view is View.RESULT)
        self._error_fader.set_visible(view is View.ERROR)
        self._main_fader.set_visible(view is not View.ERROR)
        self._retry_fader.set_visible(view is View.ERROR)
        self._source_fader.set_visible(view is not View.BUSY)

        self._view = view
        self._layout_controls()

    def push_level(self, level: float) -> None:
        self._meter.push(level)

    def set_dark(self, dark: bool) -> None:
        self._theme = build_theme(dark, self._system_accent())
        self._apply_theme()

    # ------------------------------------------------------------------ state → widgets

    def _update_status(self, state: State) -> None:
        if state.active:
            self._status.set_muted(False)
            self._status.set_shimmering(True)
            self._status.set_text(PHASE_TEXT[state.phase])
        else:
            self._status.set_shimmering(False)
            self._status.set_muted(True)
            self._status.set_text(IDLE_HINT)

    def _show_track(self, track: Track) -> None:
        self._title.set_text(track.title, "Unknown title")
        self._artist.set_text(track.artist, "Unknown artist")
        self._cover.clear()
        self._loader.cancel()
        if track.cover_url:
            self._loader.load(track.cover_url)

    def _show_error(self, kind: ErrorKind) -> None:
        title, hint = ERROR_COPY[kind]
        self._error_title.setText(title)
        self._error_hint.setText(hint)

    def _show_tab(self, _checked: bool) -> None:
        self._page.setVisible(self._identify_tab.isChecked())
        self._history_view.setVisible(self._history_tab.isChecked())
        self._settings_page.setVisible(self._settings_tab.isChecked())

    def _apply_settings(self) -> None:
        self.set_dark(self._wants_dark())
        flag = Qt.WindowType.WindowStaysOnTopHint
        on_top = self._controller.settings.always_on_top
        flags = self.windowFlags() | flag if on_top else self.windowFlags() & ~flag
        if flags != self.windowFlags():
            # setWindowFlags() would recreate the native window and hide it.
            self.overrideWindowFlags(flags)
            if (handle := self.windowHandle()) is not None:
                handle.setFlags(flags)

    def _wants_dark(self) -> bool:
        theme = self._controller.settings.theme
        return self._system_is_dark() if theme == "system" else theme == "dark"

    def _refresh_history(self) -> None:
        self._history_view.set_tracks(self._controller.history)

    # ------------------------------------------------------------------ geometry

    def _available_geometry(self) -> QRect:
        screen = self.screen() or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def _apply_geometry(self) -> None:
        margin = self._margin
        outer_height = BODY_HEIGHT + 2 * margin
        left = self._anchor.x() - margin
        top = min(self._anchor.y() - margin, self._available_geometry().bottom() - outer_height + 1)
        self._applying = True
        self.setGeometry(left, top, BODY_WIDTH + 2 * margin, outer_height)
        self._applying = False
        self._body.setGeometry(margin, margin, BODY_WIDTH, BODY_HEIGHT)
        self._layout_controls()
        if self._backdrop is not None:
            self._backdrop.update_shape(BODY_WIDTH, BODY_HEIGHT, RADIUS)
        self.update()

    def _layout_controls(self) -> None:
        footer_y = BODY_HEIGHT - FOOTER_INSET - FOOTER_HEIGHT
        footer_centre = footer_y + FOOTER_HEIGHT // 2

        if self._view is View.RESULT:
            size = MAIN_SIZE_FOOTER
            self._main.setGeometry(PAD - 4, footer_centre - size // 2, size, size)
        else:
            size = MAIN_SIZE_HERO
            self._main.setGeometry((BODY_WIDTH - size) // 2, HERO_CENTRE_Y - size // 2, size, size)

        source_width = self._source.sizeHint().width()
        centred = self._view in (View.IDLE, View.BUSY)
        source_x = (BODY_WIDTH - source_width) // 2 if centred else BODY_WIDTH - PAD - source_width
        self._source.setGeometry(source_x, footer_y, source_width, FOOTER_HEIGHT)

        retry_width = self._retry.sizeHint().width()
        self._retry.setGeometry(PAD, footer_y, retry_width, FOOTER_HEIGHT)

    def _place_initially(self) -> None:
        available = self._available_geometry()
        self._anchor = QPoint(
            available.center().x() - BODY_WIDTH // 2,
            available.top() + round(available.height() * 0.18),
        )
        self._placed = True
        self._apply_geometry()

    # ------------------------------------------------------------------ surface and theme

    def _surface_mode(self) -> SurfaceMode:
        if self._prefs.reduce_transparency:
            return SurfaceMode.OPAQUE
        return SurfaceMode.NATIVE if self._native_active else SurfaceMode.TRANSLUCENT

    def _refresh_preferences(self) -> None:
        self._prefs = self._read_preferences()
        self._apply_preferences_to_children()
        self._apply_surface()

    def _apply_preferences_to_children(self) -> None:
        self._status.set_reduce_motion(self._prefs.reduce_motion)

    def _apply_surface(self) -> None:
        want_native = not self._prefs.reduce_transparency
        if want_native and not self._backdrop_tried:
            self._backdrop_tried = True
            self._backdrop = create_backdrop(self)
        self._native_active = False
        if self._backdrop is not None:
            self._backdrop.set_dark(self._theme.dark)
            self._native_active = self._backdrop.set_enabled(want_native)
        self._margin = 0 if self._native_active else SHADOW_MARGIN
        self._surface_ready = True
        self._apply_geometry()

    def _apply_theme(self) -> None:
        for widget in self._themed:
            widget.set_theme(self._theme)
        self._menu.set_theme(self._theme)
        self._error_icon.set_color(self._theme.warning)
        for label, color in (
            (self._error_title, self._theme.text),
            (self._error_hint, self._theme.text_secondary),
        ):
            self._paint_label(label, color)
        if self._backdrop is not None:
            self._backdrop.set_dark(self._theme.dark)
        self.update()

    @staticmethod
    def _paint_label(label: QLabel, color: QColor) -> None:
        palette = label.palette()
        palette.setColor(QPalette.ColorRole.WindowText, color)
        label.setPalette(palette)

    @staticmethod
    def _system_is_dark() -> bool:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark

    @staticmethod
    def _system_accent() -> QColor:
        return QGuiApplication.palette().color(QPalette.ColorRole.Accent)

    def _on_scheme_changed(self, _scheme: Qt.ColorScheme) -> None:
        self.set_dark(self._wants_dark())

    # ------------------------------------------------------------------ source menu

    def _refresh_source(self, _key: str = "") -> None:
        self._source.set_label(self._controller.source_label())
        self._layout_controls()

    def _open_source_menu(self) -> None:
        self._menu.refresh()
        size = self._menu.sizeHint().expandedTo(self._menu.minimumSize())
        below = self._body.mapToGlobal(QPoint(self._body.width() // 2, self._body.height() + 8))
        self._menu.popup(below - QPoint(size.width() // 2, 0))

    # ------------------------------------------------------------------ Qt events

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        body = QRectF(self._margin, self._margin, BODY_WIDTH, BODY_HEIGHT)
        paint_surface(painter, body, RADIUS, self._theme, self._surface_mode())

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._surface_ready:
            self._refresh_preferences()
        self._hover_tracker.start()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._hover_tracker.stop()
        self._drag_offset = None

    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)
        if not self._applying and self.isVisible() and not self.isMinimized():
            self._anchor = self.pos() + QPoint(self._margin, self._margin)

    # The window moves itself: a native move swallows the mouse release, after which Qt
    # treats the button as still held.
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not event.buttons() & Qt.MouseButton.LeftButton:
            self._drag_offset = None
        elif self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self._controller.state.active:
                self._controller.cancel()
            else:
                self.hide()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._controller.state.active:
            self._controller.cancel()
        event.ignore()
        self.hide()
        if self.quit_on_close or self._controller.settings.close_quits:
            QApplication.quit()
