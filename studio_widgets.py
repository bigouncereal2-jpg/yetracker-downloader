import math
import os
import time
from PyQt6.QtCore import (
    Qt, QEvent, QRectF, QPointF, QSize, pyqtSignal, QVariantAnimation,
    QEasingCurve, QTimer, QPropertyAnimation, QParallelAnimationGroup,
)
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QFontMetrics, QPainterPath,
    QPixmap, QImage, QLinearGradient, QRadialGradient, QConicalGradient, QIcon,
)
from PyQt6.QtWidgets import (
    QPushButton, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QSizePolicy, QStackedWidget, QGraphicsOpacityEffect, QTableWidget,
    QAbstractItemView, QComboBox, QListView,
)

import app_paths
from era_themes import EraTheme, DEFAULT_BRASS_THEME, resolve_era_theme

ASSETS_DIR = os.path.join(app_paths.resource_root(), "assets")


def asset_path(filename: str) -> str:
    return os.path.join(ASSETS_DIR, filename)


def lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def exp_smooth(current: float, target: float, speed: float, dt: float) -> float:
    alpha = 1.0 - math.exp(-speed * max(0.001, min(0.05, dt)))
    return current + (target - current) * alpha


def extract_ambient_color(pixmap: QPixmap | None) -> QColor:
    default_brass = QColor(186, 136, 52)
    if pixmap is None or pixmap.isNull():
        return default_brass
    img = pixmap.toImage().scaled(16, 16, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    if img.isNull():
        return default_brass
    r_sum = g_sum = b_sum = w_sum = 0.0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            mx = max(r, g, b)
            mn = min(r, g, b)
            sat = (mx - mn) / 255.0
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            if lum < 0.08 or lum > 0.94:
                continue
            weight = 0.35 + sat * 2.2
            r_sum += r * weight
            g_sum += g * weight
            b_sum += b * weight
            w_sum += weight
    if w_sum < 0.5:
        return default_brass
    avg_r = int(r_sum / w_sum)
    avg_g = int(g_sum / w_sum)
    avg_b = int(b_sum / w_sum)
    col = QColor(avg_r, avg_g, avg_b)
    return lerp_color(default_brass, col, 0.55)


def make_rounded_cover_icon(source: QPixmap | str | None, size: int = 22) -> QIcon:
    pm = source if isinstance(source, QPixmap) else (QPixmap(source) if (source and os.path.isfile(source)) else QPixmap())
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    rect = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    clip = QPainterPath()
    clip.addRoundedRect(rect, 4.0, 4.0)
    painter.save()
    painter.setClipPath(clip)
    if not pm.isNull():
        cw, ch = pm.width(), pm.height()
        side = min(cw, ch)
        src = QRectF((cw - side) * 0.5, (ch - side) * 0.5, side, side)
        painter.drawPixmap(rect, pm, src)
    else:
        painter.fillRect(rect, QColor("#211d17"))
        painter.setPen(QPen(QColor("#80622d"), 1.0))
        painter.drawEllipse(QPointF(size / 2.0, size / 2.0), size * 0.28, size * 0.28)
    painter.restore()
    painter.setPen(QPen(QColor(217, 167, 74, 72), 0.9))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(clip)
    painter.end()
    return QIcon(out)


class SmoothBrassButton(QPushButton):
    def __init__(
        self,
        text: str = "",
        variant: str = "secondary",
        font_size: int = 9,
        align_left: bool = False,
        hpad: int = 14,
        parent=None,
    ):
        super().__init__(text, parent)
        self._variant = variant
        self._font_size = font_size
        self._align_left = align_left
        self._hpad = hpad
        self._hover_t = 0.0
        self._press_t = 0.0
        self._theme = DEFAULT_BRASS_THEME
        self._theme_start = DEFAULT_BRASS_THEME
        self._theme_target = DEFAULT_BRASS_THEME
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(170)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._hover_anim.valueChanged.connect(self._on_hover_t)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(90)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._on_press_t)

        self._theme_anim = QVariantAnimation(self)
        self._theme_anim.setDuration(280)
        self._theme_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._theme_anim.valueChanged.connect(self._on_theme_step)

    def _on_theme_step(self, val: float) -> None:
        self._theme = self._theme_start.lerp(self._theme_target, float(val))
        self.update()

    def set_theme(self, theme: EraTheme) -> None:
        if theme == self._theme_target:
            return
        self._theme_start = self._theme
        self._theme_target = theme
        if self.isVisible():
            self._theme_anim.stop()
            self._theme_anim.setStartValue(0.0)
            self._theme_anim.setEndValue(1.0)
            self._theme_anim.start()
        else:
            self._theme = theme
            self.update()

    def _display_text(self) -> str:
        txt = self.text().replace("&&", "&")
        return txt.lstrip() if self._align_left else txt.strip()

    def sizeHint(self) -> QSize:
        weight = QFont.Weight.Bold if self._variant == "primary" else (
            QFont.Weight.DemiBold if self._variant == "stop" else QFont.Weight.Medium
        )
        fm = QFontMetrics(QFont("Segoe UI", self._font_size, weight))
        text_w = fm.horizontalAdvance(self._display_text())
        icon_extra = (self.iconSize().width() + 8) if not self.icon().isNull() else 0
        w = max(44, text_w + icon_extra + self._hpad * 2)
        h = max(24, fm.height() + 12)
        return QSize(w, h)

    def _on_hover_t(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_press_t(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def enterEvent(self, event) -> None:
        if self.isEnabled():
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover_t)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self.isEnabled():
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()
        super().mouseReleaseEvent(event)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._hover_anim.stop()
            self._press_anim.stop()
            self._hover_t = 0.0
            self._press_t = 0.0
            self.update()
        super().changeEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = float(self.width())
        h = float(self.height())
        enabled = self.isEnabled()
        hv = self._hover_t if enabled else 0.0
        pr = self._press_t if enabled else 0.0
        y_off = 1.1 * pr

        th = self._theme
        if self._variant == "primary":
            radius = 7.0
            if enabled:
                bg0 = lerp_color(th.primary_top(), th.primary_hover_top(), hv)
                bg1 = lerp_color(th.primary_bottom(), th.primary_hover_bottom(), hv)
                bd = lerp_color(th.primary_border(), QColor("#ffffff"), 0.25 * hv)
                fg = th.ink_on_primary()
            else:
                bg0 = QColor("#242325")
                bg1 = QColor("#1e1d1f")
                bd = QColor("#302e32")
                fg = QColor("#666268")
        elif self._variant == "stop":
            radius = 7.0
            if enabled:
                bg0 = lerp_color(QColor("#3a1b1e"), QColor("#522327"), hv)
                bg1 = lerp_color(QColor("#2c1416"), QColor("#3d191c"), hv)
                bd = lerp_color(QColor("#6b2c31"), QColor("#993c43"), hv)
                fg = lerp_color(QColor("#fca5a5"), QColor("#ffffff"), hv)
            else:
                bg0 = QColor("#191615")
                bg1 = QColor("#151312")
                bd = QColor("#282321")
                fg = QColor("#574e4d")
        elif self._variant == "ghost":
            radius = 6.0
            p_c = th.primary
            bg_h = th.dark_fill(0.24)
            bg0 = QColor(bg_h.red(), bg_h.green(), bg_h.blue(), int(225 * hv))
            bg1 = bg0
            bd = QColor(p_c.red(), p_c.green(), p_c.blue(), int(54 * hv))
            fg = lerp_color(QColor("#928e8a"), QColor("#faf7f2"), hv)
        else:
            radius = 6.0
            if enabled:
                bg0 = lerp_color(th.dark_card_top(), th.dark_fill(0.26), hv)
                bg1 = lerp_color(th.dark_card_bot(), th.dark_fill(0.18), hv)
                bd = lerp_color(th.border_subtle(), th.border_accent(), hv)
                fg = lerp_color(QColor("#dfdcd8"), QColor("#ffffff"), hv)
            else:
                bg0 = QColor("#161516")
                bg1 = QColor("#131213")
                bd = QColor("#242325")
                fg = QColor("#5b585c")

        rect = QRectF(0.5, 0.5 + y_off, w - 1.0, h - 1.0 - y_off * 0.5)
        grad = QLinearGradient(0.0, rect.top(), 0.0, rect.bottom())
        grad.setColorAt(0.0, bg0)
        grad.setColorAt(1.0, bg1)

        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(bd, 1.0) if bd.alpha() > 0 else Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, radius, radius)

        if enabled and self._variant != "ghost":
            sheen_a = int((46 + 26 * hv) if self._variant == "primary" else (24 * hv))
            if sheen_a > 0:
                painter.setPen(QPen(QColor(255, 248, 230, sheen_a), 1.0))
                painter.drawLine(QPointF(rect.left() + 6.0, rect.top() + 1.0), QPointF(rect.right() - 6.0, rect.top() + 1.0))

        weight = QFont.Weight.Bold if self._variant == "primary" else (
            QFont.Weight.DemiBold if self._variant == "stop" else QFont.Weight.Medium
        )
        font = QFont("Segoe UI", self._font_size, weight)
        painter.setFont(font)
        painter.setPen(fg)

        txt = self._display_text()
        icon = self.icon()
        if not icon.isNull():
            isz = self.iconSize()
            iw = isz.width() if isz.width() > 0 else 15
            ih = isz.height() if isz.height() > 0 else 15
            pm = icon.pixmap(iw, ih)
            if self._align_left:
                ix = 10.0
                iy = rect.center().y() - ih / 2.0
                painter.drawPixmap(int(ix), int(iy), pm)
                painter.drawText(
                    QRectF(ix + iw + 9.0, rect.top(), max(20.0, w - ix - iw - 14.0), rect.height()),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    txt,
                )
            else:
                fm = painter.fontMetrics()
                tw = float(fm.horizontalAdvance(txt))
                total_w = iw + 6.0 + tw
                sx = rect.center().x() - total_w / 2.0
                iy = rect.center().y() - ih / 2.0
                painter.drawPixmap(int(sx), int(iy), pm)
                painter.drawText(
                    QRectF(sx + iw + 6.0, rect.top(), tw + 4.0, rect.height()),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    txt,
                )
        else:
            align = (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter) if self._align_left else Qt.AlignmentFlag.AlignCenter
            pad = 10.0 if self._align_left else 0.0
            painter.drawText(QRectF(pad, rect.top(), w - pad * 2.0, rect.height()), align, txt)

        painter.end()


class StudioIconFactory:
    @staticmethod
    def create_app_icon(size: int = 64) -> QIcon:
        p = asset_path("app_emblem.png")
        if os.path.exists(p):
            pm = QPixmap(p)
            if not pm.isNull():
                return QIcon(pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        return QIcon(StudioIconFactory.create_line_pixmap("vault", "#d9a74a", size))

    @staticmethod
    def create_nav_icon(kind: str, active: bool = False, size: int = 16, active_hex: str = "#f6e7c8") -> QIcon:
        return QIcon(StudioIconFactory.create_line_pixmap(kind, active_hex if active else "#8c8882", size))

    @staticmethod
    def create_line_pixmap(kind: str, color_hex: str = "#9a9388", size: int = 16) -> QPixmap:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        pen = QPen(QColor(color_hex), 1.45)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        s = float(size) / 16.0

        if kind == "vault":
            painter.drawEllipse(QRectF(2.0 * s, 2.0 * s, 12.0 * s, 12.0 * s))
            painter.drawEllipse(QRectF(5.8 * s, 5.8 * s, 4.4 * s, 4.4 * s))
            painter.drawArc(QRectF(3.8 * s, 3.8 * s, 8.4 * s, 8.4 * s), 30 * 16, 70 * 16)
        elif kind == "matcher":
            painter.drawRoundedRect(QRectF(2.0 * s, 2.5 * s, 7.6 * s, 7.6 * s), 1.5 * s, 1.5 * s)
            painter.drawRoundedRect(QRectF(6.4 * s, 5.9 * s, 7.6 * s, 7.6 * s), 1.5 * s, 1.5 * s)
        elif kind == "studio":
            painter.drawRoundedRect(QRectF(2.0 * s, 2.4 * s, 12.0 * s, 11.2 * s), 1.8 * s, 1.8 * s)
            painter.drawEllipse(QPointF(5.4 * s, 5.8 * s), 1.2 * s, 1.2 * s)
            path = QPainterPath()
            path.moveTo(2.4 * s, 12.0 * s)
            path.lineTo(6.4 * s, 8.2 * s)
            path.lineTo(9.2 * s, 10.6 * s)
            path.lineTo(11.4 * s, 8.8 * s)
            path.lineTo(13.6 * s, 12.0 * s)
            painter.drawPath(path)
        elif kind == "converter":
            painter.drawLine(QPointF(3.0 * s, 5.2 * s), QPointF(12.6 * s, 5.2 * s))
            painter.drawLine(QPointF(10.0 * s, 2.8 * s), QPointF(12.8 * s, 5.2 * s))
            painter.drawLine(QPointF(10.0 * s, 7.6 * s), QPointF(12.8 * s, 5.2 * s))
            painter.drawLine(QPointF(13.0 * s, 10.8 * s), QPointF(3.4 * s, 10.8 * s))
            painter.drawLine(QPointF(6.0 * s, 8.4 * s), QPointF(3.2 * s, 10.8 * s))
            painter.drawLine(QPointF(6.0 * s, 13.2 * s), QPointF(3.2 * s, 10.8 * s))
        elif kind == "folder":
            path = QPainterPath()
            path.moveTo(2.0 * s, 4.0 * s)
            path.lineTo(6.2 * s, 4.0 * s)
            path.lineTo(7.6 * s, 5.6 * s)
            path.lineTo(14.0 * s, 5.6 * s)
            path.lineTo(14.0 * s, 12.6 * s)
            path.lineTo(2.0 * s, 12.6 * s)
            path.closeSubpath()
            painter.drawPath(path)
        elif kind == "spotify":
            painter.drawEllipse(QRectF(2.0 * s, 2.0 * s, 12.0 * s, 12.0 * s))
            painter.drawArc(QRectF(4.2 * s, 5.0 * s, 7.6 * s, 5.0 * s), 30 * 16, 120 * 16)
            painter.drawArc(QRectF(5.0 * s, 7.6 * s, 6.0 * s, 4.0 * s), 30 * 16, 120 * 16)
        elif kind == "refresh":
            painter.drawArc(QRectF(2.6 * s, 2.6 * s, 10.8 * s, 10.8 * s), 35 * 16, 290 * 16)
            painter.drawLine(QPointF(11.6 * s, 2.4 * s), QPointF(12.8 * s, 5.6 * s))
            painter.drawLine(QPointF(9.6 * s, 5.2 * s), QPointF(12.8 * s, 5.6 * s))
        elif kind == "download":
            painter.drawLine(QPointF(8.0 * s, 2.4 * s), QPointF(8.0 * s, 10.4 * s))
            painter.drawLine(QPointF(5.0 * s, 7.6 * s), QPointF(8.0 * s, 10.6 * s))
            painter.drawLine(QPointF(11.0 * s, 7.6 * s), QPointF(8.0 * s, 10.6 * s))
            painter.drawLine(QPointF(3.0 * s, 13.2 * s), QPointF(13.0 * s, 13.2 * s))
        elif kind == "music":
            painter.drawEllipse(QPointF(5.0 * s, 11.8 * s), 1.8 * s, 1.5 * s)
            painter.drawEllipse(QPointF(11.4 * s, 10.6 * s), 1.8 * s, 1.5 * s)
            painter.drawLine(QPointF(6.8 * s, 11.6 * s), QPointF(6.8 * s, 4.0 * s))
            painter.drawLine(QPointF(13.2 * s, 10.4 * s), QPointF(13.2 * s, 2.8 * s))
            painter.drawLine(QPointF(6.8 * s, 4.0 * s), QPointF(13.2 * s, 2.8 * s))
        elif kind == "search":
            painter.drawEllipse(QRectF(2.4 * s, 2.4 * s, 8.4 * s, 8.4 * s))
            painter.drawLine(QPointF(9.8 * s, 9.8 * s), QPointF(13.6 * s, 13.6 * s))

        painter.end()
        return pixmap


class ObsidianSidebarWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        p = asset_path("sidebar_obsidian.png")
        self._bg = QPixmap(p) if os.path.exists(p) else QPixmap()
        self._active_t = 0.0
        self._theme = DEFAULT_BRASS_THEME
        self._theme_start = DEFAULT_BRASS_THEME
        self._theme_target = DEFAULT_BRASS_THEME

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(420)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.valueChanged.connect(self._on_t)

        self._theme_anim = QVariantAnimation(self)
        self._theme_anim.setDuration(380)
        self._theme_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._theme_anim.valueChanged.connect(self._on_theme_step)

    def _on_t(self, val: float) -> None:
        self._active_t = float(val)
        self.update()

    def _on_theme_step(self, val: float) -> None:
        self._theme = self._theme_start.lerp(self._theme_target, float(val))
        self.update()

    def set_theme(self, theme: EraTheme) -> None:
        if theme == self._theme_target:
            return
        self._theme_start = self._theme
        self._theme_target = theme
        if self.isVisible():
            self._theme_anim.stop()
            self._theme_anim.setStartValue(0.0)
            self._theme_anim.setEndValue(1.0)
            self._theme_anim.start()
        else:
            self._theme = theme
            self.update()

    def set_busy(self, busy: bool) -> None:
        target = 1.0 if busy else 0.0
        if self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self._active_t)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._active_t = target
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w = float(self.width())
        h = float(self.height())
        th = self._theme
        painter.fillRect(QRectF(0, 0, w, h), th.surface_tint)
        if not self._bg.isNull():
            painter.setOpacity(0.55)
            painter.drawPixmap(QRectF(0, 0, w, h), self._bg, QRectF(0, 0, self._bg.width(), self._bg.height()))
            painter.setOpacity(1.0)

        pc = th.primary
        sc = th.secondary
        glow = QRadialGradient(0.0, 36.0, 260.0)
        glow.setColorAt(0.0, QColor(pc.red(), pc.green(), pc.blue(), int(32 + 28 * self._active_t)))
        glow.setColorAt(0.55, QColor(sc.red(), sc.green(), sc.blue(), int(10 + 10 * self._active_t)))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0, 0, w, h), QBrush(glow))

        hi = lerp_color(QColor(sc.red(), sc.green(), sc.blue(), 22), QColor(pc.red(), pc.green(), pc.blue(), 72), self._active_t)
        painter.setPen(QPen(hi, 1.0))
        painter.drawLine(QPointF(w - 1.5, 0.0), QPointF(w - 1.5, h))
        painter.setPen(QPen(th.border_subtle(), 1.0))
        painter.drawLine(QPointF(w - 0.5, 0.0), QPointF(w - 0.5, h))
        painter.end()


class StudioCanvasWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._busy_t = 0.0
        p_idle = asset_path("studio_bg.png")
        self._bg_vinyl = QPixmap(p_idle) if os.path.exists(p_idle) else QPixmap()

        self._theme = DEFAULT_BRASS_THEME
        self._theme_start = DEFAULT_BRASS_THEME
        self._theme_target = DEFAULT_BRASS_THEME

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(460)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.valueChanged.connect(self._on_t)

        self._theme_anim = QVariantAnimation(self)
        self._theme_anim.setDuration(440)
        self._theme_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._theme_anim.valueChanged.connect(self._on_theme_step)

    def _on_t(self, val: float) -> None:
        self._busy_t = float(val)
        self.update()

    def _on_theme_step(self, val: float) -> None:
        self._theme = self._theme_start.lerp(self._theme_target, float(val))
        self.update()

    def set_busy(self, busy: bool) -> None:
        target = 1.0 if busy else 0.0
        if self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self._busy_t)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._busy_t = target
            self.update()

    def set_theme(self, theme: EraTheme) -> None:
        if theme == self._theme_target:
            return
        self._theme_start = self._theme
        self._theme_target = theme
        if self.isVisible():
            self._theme_anim.stop()
            self._theme_anim.setStartValue(0.0)
            self._theme_anim.setEndValue(1.0)
            self._theme_anim.start()
        else:
            self._theme = theme
            self.update()

    @staticmethod
    def _cover_source_rect(pm: QPixmap, target_w: float, target_h: float) -> QRectF:
        pw = float(pm.width())
        ph = float(pm.height())
        if pw <= 0.0 or ph <= 0.0 or target_w <= 0.0 or target_h <= 0.0:
            return QRectF(0.0, 0.0, pw, ph)
        target_ar = target_w / target_h
        src_ar = pw / ph
        if src_ar > target_ar:
            cw = ph * target_ar
            return QRectF((pw - cw) * 0.5, 0.0, cw, ph)
        ch = pw / target_ar
        return QRectF(0.0, (ph - ch) * 0.5, pw, ch)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w = float(self.width())
        h = float(self.height())
        dst = QRectF(0.0, 0.0, w, h)
        th = self._theme
        pc = th.primary
        sc = th.secondary

        painter.fillRect(dst, th.surface_tint)
        if not self._bg_vinyl.isNull():
            painter.setOpacity(0.86)
            src = self._cover_source_rect(self._bg_vinyl, w, h)
            painter.drawPixmap(dst, self._bg_vinyl, src)
            painter.setOpacity(1.0)

        # Primary studio key-light behind hero deck
        key = QRadialGradient(w * 0.34, 155.0, max(w * 0.66, 440.0))
        key.setColorAt(0.0, QColor(pc.red(), pc.green(), pc.blue(), int(54 + 26 * self._busy_t)))
        key.setColorAt(0.45, QColor(pc.red(), pc.green(), pc.blue(), int(20 + 12 * self._busy_t)))
        key.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(dst, QBrush(key))

        # Two-tone conical vinyl lacquer reflection anchored on the upper-right macro platter
        cx, cy = w * 0.78, h * 0.34
        sheen = QConicalGradient(cx, cy, 32.0)
        a_hi = int(34 + 16 * self._busy_t)
        a_mid = int(14 + 8 * self._busy_t)
        sheen.setColorAt(0.00, QColor(sc.red(), sc.green(), sc.blue(), a_hi))
        sheen.setColorAt(0.12, QColor(pc.red(), pc.green(), pc.blue(), a_mid))
        sheen.setColorAt(0.26, QColor(0, 0, 0, 0))
        sheen.setColorAt(0.44, QColor(sc.red(), sc.green(), sc.blue(), a_mid))
        sheen.setColorAt(0.50, QColor(pc.red(), pc.green(), pc.blue(), a_hi))
        sheen.setColorAt(0.62, QColor(sc.red(), sc.green(), sc.blue(), a_mid))
        sheen.setColorAt(0.76, QColor(0, 0, 0, 0))
        sheen.setColorAt(0.92, QColor(pc.red(), pc.green(), pc.blue(), a_mid))
        sheen.setColorAt(1.00, QColor(sc.red(), sc.green(), sc.blue(), a_hi))
        painter.fillRect(dst, QBrush(sheen))

        # Lower-right secondary balance wash so both era colors harmonize across the canvas
        sec_wash = QRadialGradient(w * 0.88, h * 0.86, max(w * 0.42, 320.0))
        sec_wash.setColorAt(0.0, QColor(sc.red(), sc.green(), sc.blue(), int(22 + 12 * self._busy_t)))
        sec_wash.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(dst, QBrush(sec_wash))
        painter.end()


class MachinedStudioCard(QWidget):
    _shared_tex: QPixmap | None = None

    def __init__(self, accent: bool = False, left_accent: bool = False, hero: bool = False, parent=None):
        super().__init__(parent)
        self._accent = accent
        self._accent_t = 1.0 if accent else 0.0
        self._left_accent = left_accent
        self._hero = hero
        self._theme = DEFAULT_BRASS_THEME
        self._theme_start = DEFAULT_BRASS_THEME
        self._theme_target = DEFAULT_BRASS_THEME
        if MachinedStudioCard._shared_tex is None:
            p = asset_path("deck_plate_dark.png")
            MachinedStudioCard._shared_tex = QPixmap(p) if os.path.exists(p) else QPixmap()

        self._accent_anim = QVariantAnimation(self)
        self._accent_anim.setDuration(320)
        self._accent_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._accent_anim.valueChanged.connect(self._on_accent_t)

        self._theme_anim = QVariantAnimation(self)
        self._theme_anim.setDuration(320)
        self._theme_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._theme_anim.valueChanged.connect(self._on_theme_step)

    def _on_accent_t(self, val: float) -> None:
        self._accent_t = float(val)
        self.update()

    def _on_theme_step(self, val: float) -> None:
        self._theme = self._theme_start.lerp(self._theme_target, float(val))
        self.update()

    def set_theme(self, theme: EraTheme) -> None:
        if theme == self._theme_target:
            return
        self._theme_start = self._theme
        self._theme_target = theme
        if self.isVisible():
            self._theme_anim.stop()
            self._theme_anim.setStartValue(0.0)
            self._theme_anim.setEndValue(1.0)
            self._theme_anim.start()
        else:
            self._theme = theme
            self.update()

    def set_accent(self, accent: bool) -> None:
        if accent == self._accent:
            return
        self._accent = accent
        target = 1.0 if accent else 0.0
        if self.isVisible():
            self._accent_anim.stop()
            self._accent_anim.setStartValue(self._accent_t)
            self._accent_anim.setEndValue(target)
            self._accent_anim.start()
        else:
            self._accent_t = target
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = float(self.width())
        h = float(self.height())
        at = self._accent_t
        th = self._theme
        pc = th.primary
        sc = th.secondary
        radius = 12.0 if self._hero else 10.0
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), radius, radius)

        painter.save()
        painter.setClipPath(path)

        bg = QLinearGradient(0.0, 0.0, 0.0, h)
        bg.setColorAt(0.0, lerp_color(th.dark_card_top(), th.dark_fill(0.22), at))
        bg.setColorAt(1.0, lerp_color(th.dark_card_bot(), th.dark_fill(0.10), at))
        painter.fillRect(QRectF(0.0, 0.0, w, h), QBrush(bg))

        tex = MachinedStudioCard._shared_tex
        if tex is not None and not tex.isNull():
            painter.setOpacity(0.40 if self._hero else 0.16)
            painter.drawPixmap(QRectF(0.0, 0.0, w, h), tex, QRectF(0.0, 0.0, tex.width(), tex.height()))
            painter.setOpacity(1.0)

        if self._hero:
            hero_glow = QRadialGradient(w * 0.16, h * 0.45, max(w * 0.48, 260.0))
            hero_glow.setColorAt(0.0, QColor(pc.red(), pc.green(), pc.blue(), int(32 + 24 * at)))
            hero_glow.setColorAt(0.60, QColor(sc.red(), sc.green(), sc.blue(), int(10 + 8 * at)))
            hero_glow.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.fillRect(QRectF(0.0, 0.0, w, h), QBrush(hero_glow))

        base_sheen = QColor(sc.red(), sc.green(), sc.blue(), 68) if self._hero else QColor(sc.red(), sc.green(), sc.blue(), 26)
        sheen = lerp_color(base_sheen, QColor(pc.red(), pc.green(), pc.blue(), 96), at)
        painter.setPen(QPen(sheen, 1.0))
        painter.drawLine(QPointF(12.0, 1.5), QPointF(w - 12.0, 1.5))

        bot_shade = QLinearGradient(0.0, h - 18.0, 0.0, h)
        bot_shade.setColorAt(0.0, QColor(0, 0, 0, 0))
        bot_shade.setColorAt(1.0, QColor(0, 0, 0, 62))
        painter.fillRect(QRectF(0.0, h - 18.0, w, 18.0), QBrush(bot_shade))

        if self._left_accent:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(pc))
            painter.drawRoundedRect(QRectF(1.0, 11.0, 2.5, h - 22.0), 1.2, 1.2)

        if self._hero:
            painter.setPen(QPen(QColor(pc.red(), pc.green(), pc.blue(), int(78 + 56 * at)), 1.0))
            m = 9.0
            arm = 6.0
            painter.drawLine(QPointF(w - m - arm, m), QPointF(w - m, m))
            painter.drawLine(QPointF(w - m, m), QPointF(w - m, m + arm))
            painter.drawLine(QPointF(w - m - arm, h - m), QPointF(w - m, h - m))
            painter.drawLine(QPointF(w - m, h - m - arm), QPointF(w - m, h - m))

        painter.restore()

        base_bd = th.border_hero() if self._hero else th.border_subtle()
        bd = lerp_color(base_bd, th.border_accent(), at)
        painter.setPen(QPen(bd, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()


class VinylSleeveWidget(QWidget):
    clicked = pyqtSignal()

    def __init__(self, sleeve_size: int = 128, clickable: bool = True, parent=None):
        super().__init__(parent)
        self._sleeve_size = sleeve_size
        self._clickable = clickable
        self._disc_extra = int(sleeve_size * 0.42)
        self.setFixedSize(sleeve_size + self._disc_extra + 8, sleeve_size + 8)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        p = asset_path("vinyl_disc.png")
        self._vinyl = QPixmap(p) if os.path.exists(p) else QPixmap()
        self._cover = QPixmap()
        self._prev_cover = QPixmap()
        self._cover_fade_t = 1.0
        self._title_hint = "YE ARCHIVE"
        self._badge_text = ""

        self._angle = 0.0
        self._angular_vel = 0.0
        self._spinning = False
        self._hovered = False
        self._peek_t = 0.0
        self._nudge_peek = 0.0
        self._theme = DEFAULT_BRASS_THEME
        self._last_t = time.perf_counter()

        self._phys_timer = QTimer(self)
        self._phys_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._phys_timer.setInterval(8)
        self._phys_timer.timeout.connect(self._tick_physics)

    def set_theme(self, theme: EraTheme) -> None:
        self._theme = theme
        self.update()

    def _ensure_loop(self) -> None:
        if not self.isVisible():
            self._peek_t = 1.0 if (self._hovered or self._spinning) else 0.0
            self._nudge_peek = 0.0
            self._cover_fade_t = 1.0
            self._prev_cover = QPixmap()
            if not self._spinning:
                self._angular_vel = 0.0
                self._phys_timer.stop()
            return
        if not self._phys_timer.isActive():
            self._last_t = time.perf_counter()
            self._phys_timer.start()

    def _tick_physics(self) -> None:
        now = time.perf_counter()
        dt = max(0.001, min(0.05, now - self._last_t))
        self._last_t = now

        target_vel = 96.0 if self._spinning else 0.0
        accel = 3.8 if self._spinning else 2.6
        self._angular_vel = exp_smooth(self._angular_vel, target_vel, accel, dt)
        if not self._spinning and abs(self._angular_vel) < 0.35:
            self._angular_vel = 0.0
        self._angle = (self._angle + self._angular_vel * dt) % 360.0

        if self._nudge_peek > 0.004:
            self._nudge_peek *= math.exp(-4.5 * dt)
            if self._nudge_peek <= 0.004:
                self._nudge_peek = 0.0

        target_peek = min(1.0, (0.62 if self._spinning else 0.0) + (0.65 if self._hovered else 0.0) + self._nudge_peek)
        self._peek_t = exp_smooth(self._peek_t, target_peek, 14.0, dt)
        if abs(target_peek - self._peek_t) < 0.004:
            self._peek_t = target_peek

        if self._cover_fade_t < 1.0:
            self._cover_fade_t = min(1.0, self._cover_fade_t + dt * 4.5)
            if self._cover_fade_t >= 0.996:
                self._cover_fade_t = 1.0
                self._prev_cover = QPixmap()

        active = (
            self._spinning
            or abs(self._angular_vel) > 0.35
            or abs(target_peek - self._peek_t) > 0.004
            or self._nudge_peek > 0.0
            or self._cover_fade_t < 1.0
        )
        if not active:
            self._phys_timer.stop()
        self.update()

    def set_spinning(self, spinning: bool) -> None:
        self._spinning = spinning
        self._ensure_loop()
        self.update()

    def stop_animations(self) -> None:
        self._phys_timer.stop()

    def set_cover_pixmap(self, pixmap: QPixmap | None, title_hint: str = "YE ARCHIVE", badge_text: str = "") -> None:
        new_pm = pixmap if (pixmap is not None and not pixmap.isNull()) else QPixmap()
        changed = (new_pm.cacheKey() != self._cover.cacheKey()) or (title_hint != self._title_hint)
        if changed and self.isVisible():
            self._prev_cover = self._cover
            self._cover = new_pm
            self._cover_fade_t = 0.0
            if not self._spinning:
                self._angular_vel = min(180.0, self._angular_vel + 115.0)
            self._nudge_peek = 0.48
            self._ensure_loop()
        else:
            self._cover = new_pm
            self._prev_cover = QPixmap()
            self._cover_fade_t = 1.0
        self._title_hint = title_hint or "YE ARCHIVE"
        self._badge_text = badge_text
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._ensure_loop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._ensure_loop()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    @staticmethod
    def _draw_cover_square(painter: QPainter, rect: QRectF, pm: QPixmap) -> None:
        cw = pm.width()
        ch = pm.height()
        side = min(cw, ch)
        src = QRectF((cw - side) / 2.0, (ch - side) / 2.0, side, side)
        painter.drawPixmap(rect, pm, src)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        s = float(self._sleeve_size)
        pad = 4.0
        sx = pad
        sy = pad

        disc_d = s * 0.94
        peek_shift = 15.0 * self._peek_t
        disc_cx = sx + s * 0.80 + peek_shift
        disc_cy = sy + s / 2.0

        if not self._vinyl.isNull():
            painter.save()
            painter.translate(disc_cx, disc_cy)
            painter.rotate(self._angle)
            painter.drawPixmap(
                QRectF(-disc_d / 2.0, -disc_d / 2.0, disc_d, disc_d),
                self._vinyl,
                QRectF(0, 0, self._vinyl.width(), self._vinyl.height()),
            )
            painter.restore()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(0, 0, 0, 125)))
        painter.drawRoundedRect(QRectF(sx + 2.0, sy + 3.0, s, s), 7.0, 7.0)

        sleeve_rect = QRectF(sx, sy, s, s)
        clip = QPainterPath()
        clip.addRoundedRect(sleeve_rect, 7.0, 7.0)

        painter.save()
        painter.setClipPath(clip)

        if self._cover_fade_t < 1.0 and not self._prev_cover.isNull():
            self._draw_cover_square(painter, sleeve_rect, self._prev_cover)

        if not self._cover.isNull():
            if self._cover_fade_t < 1.0:
                ease = 1.0 - (1.0 - self._cover_fade_t) ** 3
                painter.setOpacity(ease)
            self._draw_cover_square(painter, sleeve_rect, self._cover)
            painter.setOpacity(1.0)
        else:
            bg = QLinearGradient(sx, sy, sx + s, sy + s)
            bg.setColorAt(0.0, QColor("#221d16"))
            bg.setColorAt(1.0, QColor("#110f0d"))
            painter.fillRect(sleeve_rect, QBrush(bg))

            painter.setPen(QPen(QColor("#80622d"), 1.2))
            painter.drawRect(QRectF(sx + 8.0, sy + 8.0, s - 16.0, s - 16.0))
            painter.setPen(QPen(QColor(217, 167, 74, 70), 0.8))
            painter.drawRect(QRectF(sx + 12.0, sy + 12.0, s - 24.0, s - 24.0))

            short = self._title_hint.strip().upper()
            if short == "YE ARCHIVE" or not short:
                short = "NO COVER"
            elif len(short) > 14:
                short = short[:13].strip() + "."
            painter.setPen(QColor("#f0e3c6"))
            painter.setFont(QFont("Cascadia Mono", 9 if s >= 120 else 8, QFont.Weight.Bold))
            painter.drawText(QRectF(sx + 14.0, sy + s * 0.34, s - 28.0, 26.0), Qt.AlignmentFlag.AlignCenter, short)
            painter.setPen(QColor("#b88d42"))
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.DemiBold))
            sub_txt = "CLICK TO PICK" if short == "NO COVER" else "YE ARCHIVE"
            painter.drawText(QRectF(sx + 14.0, sy + s * 0.56, s - 28.0, 18.0), Qt.AlignmentFlag.AlignCenter, sub_txt)

        spine = QLinearGradient(sx, sy, sx + 9.0, sy)
        spine.setColorAt(0.0, QColor(255, 245, 225, 36))
        spine.setColorAt(0.45, QColor(0, 0, 0, 48))
        spine.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(sx, sy, 9.0, s), QBrush(spine))

        sheen = QLinearGradient(sx, sy, sx + s * 0.55, sy + s * 0.45)
        sheen.setColorAt(0.0, QColor(255, 244, 222, 26))
        sheen.setColorAt(0.5, QColor(255, 255, 255, 0))
        painter.fillRect(sleeve_rect, QBrush(sheen))

        if self._badge_text:
            th = self._theme
            pc = th.primary
            painter.setFont(QFont("Cascadia Mono", 7, QFont.Weight.Bold))
            bw = min(s - 12.0, float(painter.fontMetrics().horizontalAdvance(self._badge_text)) + 12.0)
            bx = sx + 6.0
            by = sy + s - 22.0
            painter.setPen(QPen(QColor(pc.red(), pc.green(), pc.blue(), 175), 1.0))
            painter.setBrush(QBrush(QColor(12, 11, 12, 222)))
            painter.drawRoundedRect(QRectF(bx, by, bw, 16.0), 4.0, 4.0)
            painter.setPen(th.accent_text())
            painter.drawText(QRectF(bx, by, bw, 16.0), Qt.AlignmentFlag.AlignCenter, self._badge_text)
        painter.restore()

        bd = lerp_color(self._theme.border_hero(), self._theme.primary, min(1.0, self._peek_t * 1.15))
        painter.setPen(QPen(bd, 1.15))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(clip)
        painter.end()


class BrassPillSwitch(QPushButton):
    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 24)
        self._pos = 1.0 if checked else 0.0
        self._hover = 0.0
        self._press_t = 0.0
        self._theme = DEFAULT_BRASS_THEME

        curve = QEasingCurve(QEasingCurve.Type.OutBack)
        curve.setOvershoot(0.55)
        self._pos_anim = QVariantAnimation(self)
        self._pos_anim.setDuration(240)
        self._pos_anim.setEasingCurve(curve)
        self._pos_anim.valueChanged.connect(self._on_pos)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._hover_anim.valueChanged.connect(self._on_hover)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(90)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._on_press)

        self.setChecked(checked)
        self.toggled.connect(self._animate_to_checked)

    def _on_pos(self, val: float) -> None:
        self._pos = float(val)
        self.update()

    def _on_hover(self, val: float) -> None:
        self._hover = float(val)
        self.update()

    def _on_press(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def _animate_to_checked(self, checked: bool) -> None:
        self._pos_anim.stop()
        self._pos_anim.setStartValue(self._pos)
        self._pos_anim.setEndValue(1.0 if checked else 0.0)
        self._pos_anim.start()

    def setChecked(self, checked: bool) -> None:
        was = self.isChecked()
        super().setChecked(checked)
        if not self.isVisible():
            self._pos_anim.stop()
            self._pos = 1.0 if checked else 0.0
            self.update()
        elif was != checked:
            self._animate_to_checked(checked)

    def enterEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(1.0)
        self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()
        super().mouseReleaseEvent(event)

    def set_theme(self, theme: EraTheme) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        p_clamped = max(0.0, min(1.0, self._pos))
        th = self._theme

        off_track = lerp_color(QColor("#1e1d20"), QColor("#29282c"), self._hover)
        on_track = lerp_color(th.primary_bottom(), th.primary, 0.55 + 0.35 * self._hover)
        track = lerp_color(off_track, on_track, p_clamped)
        border = lerp_color(th.border_subtle(), th.primary_border(), p_clamped)

        painter.setBrush(QBrush(track))
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), (h - 1.0) / 2.0, (h - 1.0) / 2.0)

        knob_h = h - 6.0
        knob_w = knob_h + 4.5 * self._press_t
        knob_x = max(2.2, min(w - 2.2 - knob_w, 3.0 + (w - 6.0 - knob_w) * self._pos))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(0, 0, 0, 85)))
        painter.drawRoundedRect(QRectF(knob_x, 3.8, knob_w, knob_h), knob_h / 2.0, knob_h / 2.0)

        knob_top = QColor("#18171a") if th.ink_on_primary() == QColor("#0f0d0c") and th.primary.lightness() > 215 else QColor("#ffffff")
        knob_bot = lerp_color(knob_top, th.secondary, 0.25) if knob_top == QColor("#ffffff") else QColor("#2e2d32")
        kg = QLinearGradient(0, 3.0, 0, 3.0 + knob_h)
        kg.setColorAt(0.0, lerp_color(QColor("#dedcd8"), knob_top, p_clamped))
        kg.setColorAt(1.0, lerp_color(QColor("#a8a6a4"), knob_bot, p_clamped))
        painter.setBrush(QBrush(kg))
        painter.drawRoundedRect(QRectF(knob_x, 3.0, knob_w, knob_h), knob_h / 2.0, knob_h / 2.0)
        painter.end()


class BrassSegmentedBar(QWidget):
    selection_changed = pyqtSignal(int)

    def __init__(self, labels: list[str], parent=None):
        super().__init__(parent)
        self.setFixedHeight(34)
        self._index = 0
        self._pill_x = 3.0
        self._pill_w = 80.0
        self._start_rect = (3.0, 80.0)
        self._end_rect = (3.0, 80.0)
        self._buttons: list[QPushButton] = []

        self._hover_x = 3.0
        self._hover_w = 80.0
        self._hover_tx = 3.0
        self._hover_tw = 80.0
        self._hover_alpha = 0.0
        self._hover_target = 0.0
        self._last_hover_t = time.perf_counter()
        self._theme = DEFAULT_BRASS_THEME
        self._theme_start = DEFAULT_BRASS_THEME
        self._theme_target = DEFAULT_BRASS_THEME

        self._theme_anim = QVariantAnimation(self)
        self._theme_anim.setDuration(280)
        self._theme_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._theme_anim.valueChanged.connect(self._on_theme_step)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)

        for idx, text in enumerate(labels):
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    color: #918a7f;
                    border: none;
                    padding: 0 13px;
                    font-family: 'Segoe UI', sans-serif;
                    font-size: 12px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    color: #f4eee4;
                }
                QPushButton:checked {
                    color: #fff8eb;
                    font-weight: 600;
                }
            """)
            btn.clicked.connect(lambda checked=False, i=idx: self.select_index(i, emit_signal=True))
            btn.installEventFilter(self)
            self._buttons.append(btn)
            layout.addWidget(btn)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.valueChanged.connect(self._on_step)

        self._hover_timer = QTimer(self)
        self._hover_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._hover_timer.setInterval(8)
        self._hover_timer.timeout.connect(self._step_hover)

        if self._buttons:
            self._buttons[0].setChecked(True)

    def eventFilter(self, obj, event) -> bool:
        if obj in self._buttons:
            if event.type() == QEvent.Type.Enter:
                geo = obj.geometry()
                if geo.width() > 0:
                    if self._hover_alpha < 0.05:
                        self._hover_x = float(geo.x())
                        self._hover_w = float(geo.width())
                    self._hover_tx = float(geo.x())
                    self._hover_tw = float(geo.width())
                    self._hover_target = 1.0
                    if not self._hover_timer.isActive():
                        self._last_hover_t = time.perf_counter()
                        self._hover_timer.start()
            elif event.type() == QEvent.Type.Leave:
                self._hover_target = 0.0
                if not self._hover_timer.isActive():
                    self._last_hover_t = time.perf_counter()
                    self._hover_timer.start()
        return super().eventFilter(obj, event)

    def _step_hover(self) -> None:
        now = time.perf_counter()
        dt = max(0.001, min(0.05, now - self._last_hover_t))
        self._last_hover_t = now
        self._hover_x = exp_smooth(self._hover_x, self._hover_tx, 22.0, dt)
        self._hover_w = exp_smooth(self._hover_w, self._hover_tw, 22.0, dt)
        self._hover_alpha = exp_smooth(self._hover_alpha, self._hover_target, 16.0, dt)
        settled = (
            abs(self._hover_tx - self._hover_x) < 0.2
            and abs(self._hover_tw - self._hover_w) < 0.2
            and abs(self._hover_target - self._hover_alpha) < 0.005
        )
        if settled:
            self._hover_x = self._hover_tx
            self._hover_w = self._hover_tw
            self._hover_alpha = self._hover_target
            self._hover_timer.stop()
        self.update()

    def _on_step(self, t: float) -> None:
        t = float(t)
        self._pill_x = self._start_rect[0] + (self._end_rect[0] - self._start_rect[0]) * t
        self._pill_w = self._start_rect[1] + (self._end_rect[1] - self._start_rect[1]) * t
        self.update()

    def select_index(self, index: int, emit_signal: bool = False, animate: bool = True) -> None:
        if index < 0 or index >= len(self._buttons):
            return
        self._index = index
        for i, btn in enumerate(self._buttons):
            btn.setChecked(i == index)
        geo = self._buttons[index].geometry()
        if geo.width() > 0:
            if animate and self.isVisible():
                self._start_rect = (self._pill_x, self._pill_w)
                self._end_rect = (float(geo.x()), float(geo.width()))
                self._anim.stop()
                self._anim.setStartValue(0.0)
                self._anim.setEndValue(1.0)
                self._anim.start()
            else:
                self._pill_x = float(geo.x())
                self._pill_w = float(geo.width())
                self.update()
        if emit_signal:
            self.selection_changed.emit(index)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if 0 <= self._index < len(self._buttons):
            geo = self._buttons[self._index].geometry()
            if geo.width() > 0:
                self._pill_x = float(geo.x())
                self._pill_w = float(geo.width())
                self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, lambda: self.select_index(self._index, emit_signal=False, animate=False))

    def _on_theme_step(self, val: float) -> None:
        self._theme = self._theme_start.lerp(self._theme_target, float(val))
        self.update()

    def set_theme(self, theme: EraTheme) -> None:
        if theme == self._theme_target:
            return
        self._theme_start = self._theme
        self._theme_target = theme
        if self.isVisible():
            self._theme_anim.stop()
            self._theme_anim.setStartValue(0.0)
            self._theme_anim.setEndValue(1.0)
            self._theme_anim.start()
        else:
            self._theme = theme
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        th = self._theme
        pc = th.primary

        painter.setBrush(QBrush(th.dark_card_bot()))
        painter.setPen(QPen(th.border_subtle(), 1.0))
        painter.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 7.5, 7.5)

        if self._hover_alpha > 0.01 and self._hover_w > 4:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(pc.red(), pc.green(), pc.blue(), int(28 * self._hover_alpha))))
            painter.drawRoundedRect(QRectF(self._hover_x + 0.5, 3.5, self._hover_w - 1.0, h - 7.0), 5.0, 5.0)

        if self._pill_w > 4:
            pg = QLinearGradient(0, 3.0, 0, h - 3.0)
            pg.setColorAt(0.0, th.dark_fill(0.30))
            pg.setColorAt(1.0, th.dark_fill(0.18))
            painter.setBrush(QBrush(pg))
            painter.setPen(QPen(th.border_accent(), 1.0))
            painter.drawRoundedRect(QRectF(self._pill_x + 0.5, 3.5, self._pill_w - 1.0, h - 7.0), 5.0, 5.0)

            led_w = min(26.0, self._pill_w * 0.34)
            led_x = self._pill_x + (self._pill_w - led_w) / 2.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(pc))
            painter.drawRoundedRect(QRectF(led_x, h - 5.2, led_w, 1.8), 0.9, 0.9)

        painter.end()


class AnimatedNavRail(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pill_y = 0.0
        self._pill_h = 36.0
        self._start_y = 0.0
        self._end_y = 0.0
        self._active_widget: QWidget | None = None

        self._hover_y = 0.0
        self._hover_ty = 0.0
        self._hover_h = 36.0
        self._hover_alpha = 0.0
        self._hover_target = 0.0
        self._last_hover_t = time.perf_counter()
        self._theme = DEFAULT_BRASS_THEME
        self._theme_start = DEFAULT_BRASS_THEME
        self._theme_target = DEFAULT_BRASS_THEME

        self._theme_anim = QVariantAnimation(self)
        self._theme_anim.setDuration(280)
        self._theme_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._theme_anim.valueChanged.connect(self._on_theme_step)
        self._registered: list[QWidget] = []

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.valueChanged.connect(self._on_step)

        self._hover_timer = QTimer(self)
        self._hover_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._hover_timer.setInterval(8)
        self._hover_timer.timeout.connect(self._step_hover)

    def register_button(self, widget: QWidget) -> None:
        if widget not in self._registered:
            self._registered.append(widget)
            widget.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if obj in self._registered:
            if event.type() == QEvent.Type.Enter:
                geo = obj.geometry()
                if geo.height() > 0:
                    if self._hover_alpha < 0.05:
                        self._hover_y = float(geo.y())
                    self._hover_ty = float(geo.y())
                    self._hover_h = float(geo.height())
                    self._hover_target = 1.0
                    if not self._hover_timer.isActive():
                        self._last_hover_t = time.perf_counter()
                        self._hover_timer.start()
            elif event.type() == QEvent.Type.Leave:
                self._hover_target = 0.0
                if not self._hover_timer.isActive():
                    self._last_hover_t = time.perf_counter()
                    self._hover_timer.start()
        return super().eventFilter(obj, event)

    def _step_hover(self) -> None:
        now = time.perf_counter()
        dt = max(0.001, min(0.05, now - self._last_hover_t))
        self._last_hover_t = now
        self._hover_y = exp_smooth(self._hover_y, self._hover_ty, 22.0, dt)
        self._hover_alpha = exp_smooth(self._hover_alpha, self._hover_target, 16.0, dt)
        settled = (
            abs(self._hover_ty - self._hover_y) < 0.2
            and abs(self._hover_target - self._hover_alpha) < 0.005
        )
        if settled:
            self._hover_y = self._hover_ty
            self._hover_alpha = self._hover_target
            self._hover_timer.stop()
        self.update()

    def _on_step(self, t: float) -> None:
        t = float(t)
        self._pill_y = self._start_y + (self._end_y - self._start_y) * t
        self.update()

    def set_active_button(self, widget: QWidget, animate: bool = True) -> None:
        self._active_widget = widget
        geo = widget.geometry()
        if geo.height() <= 0:
            return
        self._pill_h = float(geo.height())
        if animate and self.isVisible():
            self._start_y = self._pill_y
            self._end_y = float(geo.y())
            self._anim.stop()
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
        else:
            self._pill_y = float(geo.y())
            self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._active_widget is not None:
            geo = self._active_widget.geometry()
            if geo.height() > 0:
                self._pill_y = float(geo.y())
                self._pill_h = float(geo.height())
                self.update()

    def _on_theme_step(self, val: float) -> None:
        self._theme = self._theme_start.lerp(self._theme_target, float(val))
        self.update()

    def set_theme(self, theme: EraTheme) -> None:
        if theme == self._theme_target:
            return
        self._theme_start = self._theme
        self._theme_target = theme
        if self.isVisible():
            self._theme_anim.stop()
            self._theme_anim.setStartValue(0.0)
            self._theme_anim.setEndValue(1.0)
            self._theme_anim.start()
        else:
            self._theme = theme
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        th = self._theme
        pc = th.primary
        sc = th.secondary

        if self._hover_alpha > 0.01:
            hf = th.dark_fill(0.20)
            painter.setPen(QPen(QColor(pc.red(), pc.green(), pc.blue(), int(40 * self._hover_alpha)), 1.0))
            painter.setBrush(QBrush(QColor(hf.red(), hf.green(), hf.blue(), int(205 * self._hover_alpha))))
            painter.drawRoundedRect(QRectF(0.5, self._hover_y + 0.5, float(self.width()) - 1.0, self._hover_h - 1.0), 6.0, 6.0)

        if self._active_widget is not None:
            bg = QLinearGradient(0, self._pill_y, float(self.width()), self._pill_y)
            bg.setColorAt(0.0, th.dark_fill(0.30))
            bg.setColorAt(1.0, th.dark_card_top())
            painter.setBrush(QBrush(bg))
            painter.setPen(QPen(QColor(sc.red(), sc.green(), sc.blue(), 46), 1.0))
            painter.drawRoundedRect(QRectF(0.5, self._pill_y + 0.5, float(self.width()) - 1.0, self._pill_h - 1.0), 6.0, 6.0)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(pc))
            painter.drawRoundedRect(QRectF(1.0, self._pill_y + 8.5, 3.0, self._pill_h - 17.0), 1.5, 1.5)
        painter.end()


class AnimatedStudioStack(QStackedWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._group: QParallelAnimationGroup | None = None
        self._overlay: QLabel | None = None
        self._active_target: QWidget | None = None

    def _cleanup_transition(self) -> None:
        if self._overlay is not None:
            self._overlay.hide()
            self._overlay.deleteLater()
            self._overlay = None
        if self._active_target is not None:
            self._active_target.setGraphicsEffect(None)
            self._active_target.move(0, 0)
            self._active_target = None

    def set_current_index_animated(self, index: int) -> None:
        prev_idx = self.currentIndex()
        if index == prev_idx or index < 0 or index >= self.count():
            return
        if not self.isVisible() or prev_idx < 0:
            self.setCurrentIndex(index)
            return

        if self._group is not None:
            self._group.stop()
            self._cleanup_transition()

        prev_w = self.widget(prev_idx)
        snapshot = prev_w.grab()
        direction = 1 if index > prev_idx else -1

        next_w = self.widget(index)
        self.setCurrentIndex(index)
        self._active_target = next_w

        overlay = QLabel(self)
        overlay.setPixmap(snapshot)
        overlay.setGeometry(0, 0, self.width(), self.height())
        overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        overlay.show()
        overlay.raise_()
        self._overlay = overlay

        out_eff = QGraphicsOpacityEffect(overlay)
        out_eff.setOpacity(1.0)
        overlay.setGraphicsEffect(out_eff)

        in_eff = QGraphicsOpacityEffect(next_w)
        in_eff.setOpacity(0.0)
        next_w.setGraphicsEffect(in_eff)

        travel = 14
        out_fade = QPropertyAnimation(out_eff, b"opacity", self)
        out_fade.setDuration(210)
        out_fade.setStartValue(1.0)
        out_fade.setEndValue(0.0)
        out_fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        out_slide = QPropertyAnimation(overlay, b"pos", self)
        out_slide.setDuration(240)
        out_slide.setStartValue(QPointF(0, 0).toPoint())
        out_slide.setEndValue(QPointF(0, -direction * travel).toPoint())
        out_slide.setEasingCurve(QEasingCurve.Type.OutQuint)

        in_fade = QPropertyAnimation(in_eff, b"opacity", self)
        in_fade.setDuration(240)
        in_fade.setStartValue(0.0)
        in_fade.setEndValue(1.0)
        in_fade.setEasingCurve(QEasingCurve.Type.OutQuint)

        in_slide = QPropertyAnimation(next_w, b"pos", self)
        in_slide.setDuration(250)
        in_slide.setStartValue(QPointF(0, direction * travel).toPoint())
        in_slide.setEndValue(QPointF(0, 0).toPoint())
        in_slide.setEasingCurve(QEasingCurve.Type.OutQuint)

        group = QParallelAnimationGroup(self)
        group.addAnimation(out_fade)
        group.addAnimation(out_slide)
        group.addAnimation(in_fade)
        group.addAnimation(in_slide)
        group.finished.connect(self._cleanup_transition)
        self._group = group
        group.start()


class CollapsibleLogPanel(QWidget):
    def __init__(self, child: QWidget, expanded_height: int = 72, parent=None):
        super().__init__(parent)
        self._child = child
        self._expanded_h = expanded_height
        self._expanded = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(child)

        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setDuration(240)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.finished.connect(self._on_finished)

        self.setMaximumHeight(expanded_height)

    def _on_finished(self) -> None:
        if not self._expanded:
            self._child.setVisible(False)
        else:
            self.setMaximumHeight(self._expanded_h)

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        self._expanded = expanded
        if expanded:
            self._child.setVisible(True)
        if not animate or not self.isVisible():
            self._anim.stop()
            self.setMaximumHeight(self._expanded_h if expanded else 0)
            self._child.setVisible(expanded)
            return
        self._anim.stop()
        self._anim.setStartValue(self.height())
        self._anim.setEndValue(self._expanded_h if expanded else 0)
        self._anim.start()


class SmoothTableWidget(QTableWidget):
    def __init__(self, rows: int = 0, cols: int = 0, parent=None):
        super().__init__(rows, cols, parent)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.viewport().setMouseTracking(True)
        self.viewport().installEventFilter(self)

        self._scroll_vel = 0.0
        self._scroll_accum = 0.0
        self._last_t = time.perf_counter()

        self._hover_y = -40.0
        self._hover_ty = -40.0
        self._hover_h = 28.0
        self._hover_alpha = 0.0
        self._hover_target = 0.0
        self._theme = DEFAULT_BRASS_THEME

        self._phys_timer = QTimer(self)
        self._phys_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._phys_timer.setInterval(8)
        self._phys_timer.timeout.connect(self._step_physics)

    def set_theme(self, theme: EraTheme) -> None:
        self._theme = theme
        self.viewport().update()

    def _ensure_timer(self) -> None:
        if not self._phys_timer.isActive():
            self._last_t = time.perf_counter()
            self._phys_timer.start()

    def stop_animations(self) -> None:
        self._phys_timer.stop()
        self._scroll_vel = 0.0

    def wheelEvent(self, event) -> None:
        pixel_delta = event.pixelDelta().y()
        angle_delta = event.angleDelta().y()
        vbar = self.verticalScrollBar()
        if vbar is None or vbar.maximum() <= vbar.minimum():
            super().wheelEvent(event)
            return

        if pixel_delta != 0:
            vbar.setValue(vbar.value() - pixel_delta)
            event.accept()
            return

        if angle_delta != 0:
            steps = angle_delta / 120.0
            impulse = -steps * 460.0
            if (self._scroll_vel > 0 and impulse < 0) or (self._scroll_vel < 0 and impulse > 0):
                self._scroll_vel = impulse
            else:
                self._scroll_vel = max(-2400.0, min(2400.0, self._scroll_vel + impulse))
            self._ensure_timer()
            event.accept()
            return

        super().wheelEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.viewport():
            etype = event.type()
            if etype == QEvent.Type.MouseMove:
                pos = event.position().toPoint()
                idx = self.indexAt(pos)
                if idx.isValid():
                    rect = self.visualRect(idx)
                    if self._hover_alpha < 0.05:
                        self._hover_y = float(rect.y())
                    self._hover_ty = float(rect.y())
                    self._hover_h = float(rect.height())
                    self._hover_target = 1.0
                    self._ensure_timer()
                else:
                    self._hover_target = 0.0
                    self._ensure_timer()
            elif etype == QEvent.Type.Leave:
                self._hover_target = 0.0
                self._ensure_timer()
        return super().eventFilter(obj, event)

    def _step_physics(self) -> None:
        now = time.perf_counter()
        dt = max(0.001, min(0.05, now - self._last_t))
        self._last_t = now

        scrolling = False
        if abs(self._scroll_vel) > 3.5:
            vbar = self.verticalScrollBar()
            if vbar is not None:
                self._scroll_accum += self._scroll_vel * dt
                px = int(self._scroll_accum)
                if px != 0:
                    self._scroll_accum -= px
                    old_v = vbar.value()
                    new_v = max(vbar.minimum(), min(vbar.maximum(), old_v + px))
                    vbar.setValue(new_v)
                    if new_v == old_v and ((px > 0 and old_v >= vbar.maximum()) or (px < 0 and old_v <= vbar.minimum())):
                        self._scroll_vel = 0.0
                        self._scroll_accum = 0.0
            self._scroll_vel *= math.exp(-10.5 * dt)
            if abs(self._scroll_vel) <= 3.5:
                self._scroll_vel = 0.0
                self._scroll_accum = 0.0
            else:
                scrolling = True

        self._hover_y = exp_smooth(self._hover_y, self._hover_ty, 24.0, dt)
        self._hover_alpha = exp_smooth(self._hover_alpha, self._hover_target, 16.0, dt)
        hover_busy = (
            abs(self._hover_ty - self._hover_y) > 0.2
            or abs(self._hover_target - self._hover_alpha) > 0.005
        )
        if not hover_busy:
            self._hover_y = self._hover_ty
            self._hover_alpha = self._hover_target

        if not scrolling and not hover_busy:
            self._phys_timer.stop()

        self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._hover_alpha > 0.01 and self._hover_h > 4.0:
            pc = self._theme.primary
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            vw = float(self.viewport().width())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(pc.red(), pc.green(), pc.blue(), int(22 * self._hover_alpha))))
            painter.drawRect(QRectF(0.0, self._hover_y, vw, self._hover_h))
            painter.setBrush(QBrush(QColor(pc.red(), pc.green(), pc.blue(), int(205 * self._hover_alpha))))
            painter.drawRoundedRect(QRectF(1.0, self._hover_y + 4.0, 2.5, max(4.0, self._hover_h - 8.0)), 1.2, 1.2)
            painter.end()


class SmoothComboListView(QListView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setSpacing(1)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.viewport().installEventFilter(self)

        self._scroll_vel = 0.0
        self._scroll_accum = 0.0
        self._last_t = time.perf_counter()

        self._hover_y = -40.0
        self._hover_ty = -40.0
        self._hover_h = 30.0
        self._hover_alpha = 0.0
        self._hover_target = 0.0
        self._theme = DEFAULT_BRASS_THEME

        self._phys_timer = QTimer(self)
        self._phys_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._phys_timer.setInterval(8)
        self._phys_timer.timeout.connect(self._step_physics)

    def set_theme(self, theme: EraTheme) -> None:
        self._theme = theme
        self.viewport().update()

    def _ensure_timer(self) -> None:
        if not self._phys_timer.isActive():
            self._last_t = time.perf_counter()
            self._phys_timer.start()

    def stop_animations(self) -> None:
        self._phys_timer.stop()
        self._scroll_vel = 0.0

    def hideEvent(self, event) -> None:
        self.stop_animations()
        self._hover_alpha = 0.0
        self._hover_target = 0.0
        super().hideEvent(event)

    def wheelEvent(self, event) -> None:
        pixel_delta = event.pixelDelta().y()
        angle_delta = event.angleDelta().y()
        vbar = self.verticalScrollBar()
        if vbar is None or vbar.maximum() <= vbar.minimum():
            super().wheelEvent(event)
            return

        if pixel_delta != 0:
            vbar.setValue(vbar.value() - pixel_delta)
            event.accept()
            return

        if angle_delta != 0:
            steps = angle_delta / 120.0
            impulse = -steps * 420.0
            if (self._scroll_vel > 0 and impulse < 0) or (self._scroll_vel < 0 and impulse > 0):
                self._scroll_vel = impulse
            else:
                self._scroll_vel = max(-2000.0, min(2000.0, self._scroll_vel + impulse))
            self._ensure_timer()
            event.accept()
            return
        super().wheelEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.viewport():
            et = event.type()
            if et == QEvent.Type.MouseMove:
                idx = self.indexAt(event.position().toPoint())
                if idx.isValid():
                    rect = self.visualRect(idx)
                    if self._hover_alpha < 0.05:
                        self._hover_y = float(rect.y())
                    self._hover_ty = float(rect.y())
                    self._hover_h = float(rect.height())
                    self._hover_target = 1.0
                    self._ensure_timer()
                else:
                    self._hover_target = 0.0
                    self._ensure_timer()
            elif et == QEvent.Type.Leave:
                self._hover_target = 0.0
                self._ensure_timer()
        return super().eventFilter(obj, event)

    def _step_physics(self) -> None:
        now = time.perf_counter()
        dt = max(0.001, min(0.05, now - self._last_t))
        self._last_t = now

        scrolling = False
        if abs(self._scroll_vel) > 3.5:
            vbar = self.verticalScrollBar()
            if vbar is not None:
                self._scroll_accum += self._scroll_vel * dt
                px = int(self._scroll_accum)
                if px != 0:
                    self._scroll_accum -= px
                    old_v = vbar.value()
                    new_v = max(vbar.minimum(), min(vbar.maximum(), old_v + px))
                    vbar.setValue(new_v)
                    if new_v == old_v and ((px > 0 and old_v >= vbar.maximum()) or (px < 0 and old_v <= vbar.minimum())):
                        self._scroll_vel = 0.0
                        self._scroll_accum = 0.0
            self._scroll_vel *= math.exp(-11.0 * dt)
            if abs(self._scroll_vel) <= 3.5:
                self._scroll_vel = 0.0
                self._scroll_accum = 0.0
            else:
                scrolling = True

        self._hover_y = exp_smooth(self._hover_y, self._hover_ty, 24.0, dt)
        self._hover_alpha = exp_smooth(self._hover_alpha, self._hover_target, 16.0, dt)
        hover_busy = abs(self._hover_ty - self._hover_y) > 0.2 or abs(self._hover_target - self._hover_alpha) > 0.005
        if not hover_busy:
            self._hover_y = self._hover_ty
            self._hover_alpha = self._hover_target

        if not scrolling and not hover_busy:
            self._phys_timer.stop()
        self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._hover_alpha > 0.01 and self._hover_h > 4.0:
            pc = self._theme.primary
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            vw = float(self.viewport().width())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(pc.red(), pc.green(), pc.blue(), int(26 * self._hover_alpha))))
            painter.drawRoundedRect(QRectF(3.0, self._hover_y, max(10.0, vw - 6.0), self._hover_h), 5.0, 5.0)
            painter.setBrush(QBrush(QColor(pc.red(), pc.green(), pc.blue(), int(215 * self._hover_alpha))))
            painter.drawRoundedRect(QRectF(4.0, self._hover_y + 5.0, 2.5, max(4.0, self._hover_h - 10.0)), 1.2, 1.2)
            painter.end()


class SmoothComboBox(QComboBox):
    def __init__(self, max_visible: int = 10, parent=None):
        super().__init__(parent)
        self._list_view = SmoothComboListView(self)
        self._theme = DEFAULT_BRASS_THEME
        self._apply_list_theme(DEFAULT_BRASS_THEME)
        self.setView(self._list_view)
        self.setMaxVisibleItems(max_visible)
        self.setIconSize(QSize(22, 22))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _apply_list_theme(self, th: EraTheme) -> None:
        bg = th.dark_card_bot().name()
        bd = th.border_accent().name()
        sel = th.dark_fill(0.32).name()
        sb_bg = th.dark_card_top().name()
        sb_h = th.border_accent().name()
        sb_hh = th.primary.name()
        self._list_view.setStyleSheet(f"""
            QListView {{
                background-color: {bg};
                color: #f2f0ee;
                border: 1px solid {bd};
                border-radius: 7px;
                padding: 4px;
                outline: none;
                font-family: 'Segoe UI', sans-serif;
                font-size: 12px;
            }}
            QListView::item {{
                min-height: 28px;
                padding: 3px 8px;
                border-radius: 5px;
            }}
            QListView::item:selected {{
                background-color: {sel};
                color: #ffffff;
            }}
            QScrollBar:vertical {{
                background: {sb_bg};
                width: 9px;
                margin: 4px 2px 4px 0px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {sb_h};
                border-radius: 4px;
                min-height: 30px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {sb_hh};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)

    def set_theme(self, theme: EraTheme) -> None:
        self._theme = theme
        self._list_view.set_theme(theme)
        self._apply_list_theme(theme)

    def showPopup(self) -> None:
        row_h = 32
        vis = min(max(1, self.count()), self.maxVisibleItems())
        target_h = min(332, vis * row_h + 12)
        needs_scroll = self.count() > self.maxVisibleItems()
        self._list_view.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOn if needs_scroll else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._list_view.setFixedHeight(target_h)
        super().showPopup()
        popup = self._list_view.window()
        if popup is not None and popup is not self.window():
            popup.setFixedHeight(target_h + 2)

    def stop_animations(self) -> None:
        self._list_view.stop_animations()


class StudioProgressBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._fraction = 0.0
        self._display_fraction = 0.0
        self._active = False
        self._shimmer = 0.0
        self._last_t = time.perf_counter()
        self._theme = DEFAULT_BRASS_THEME
        self.setFixedHeight(6)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.valueChanged.connect(self._on_anim)

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(8)
        self._timer.timeout.connect(self._on_shimmer)

    def _on_anim(self, val: float) -> None:
        self._display_fraction = float(val)
        self.update()

    def _on_shimmer(self) -> None:
        now = time.perf_counter()
        dt = max(0.001, min(0.05, now - self._last_t))
        self._last_t = now
        self._shimmer = (self._shimmer + 0.65 * dt) % 1.4
        self.update()

    def stop_animations(self) -> None:
        self._anim.stop()
        self._timer.stop()

    def set_progress(self, fraction: float, active: bool) -> None:
        clamped = max(0.0, min(1.0, float(fraction)))
        self._active = active
        if active:
            if not self._timer.isActive():
                self._last_t = time.perf_counter()
                self._timer.start()
        else:
            self._timer.stop()

        if abs(clamped - self._fraction) > 0.002 and self.isVisible():
            self._fraction = clamped
            self._anim.stop()
            self._anim.setStartValue(self._display_fraction)
            self._anim.setEndValue(clamped)
            self._anim.start()
        else:
            self._fraction = clamped
            self._display_fraction = clamped
            self.update()

    def set_theme(self, theme: EraTheme) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        th = self._theme
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(th.dark_card_top()))
        painter.drawRoundedRect(QRectF(0.0, 0.0, w, h), 3.0, 3.0)

        fill_w = max(0.0, w * self._display_fraction)
        if fill_w > 1.0:
            grad = QLinearGradient(0, 0, fill_w, 0)
            if self._active:
                grad.setColorAt(0.0, th.primary_bottom())
                grad.setColorAt(1.0, th.secondary)
            else:
                grad.setColorAt(0.0, th.dark_fill(0.45))
                grad.setColorAt(1.0, th.border_accent())
            painter.setBrush(QBrush(grad))
            painter.drawRoundedRect(QRectF(0.0, 0.0, fill_w, h), 3.0, 3.0)

            if self._active and fill_w > 24.0:
                hl_w = min(72.0, fill_w * 0.30)
                hl_x = (self._shimmer - 0.2) * (fill_w + hl_w) - hl_w
                clip_p = QPainterPath()
                clip_p.addRoundedRect(QRectF(0.0, 0.0, fill_w, h), 3.0, 3.0)
                painter.save()
                painter.setClipPath(clip_p)
                sc = th.secondary
                sh_grad = QLinearGradient(hl_x, 0.0, hl_x + hl_w, 0.0)
                sh_grad.setColorAt(0.0, QColor(sc.red(), sc.green(), sc.blue(), 0))
                sh_grad.setColorAt(0.5, QColor(255, 255, 255, 138))
                sh_grad.setColorAt(1.0, QColor(sc.red(), sc.green(), sc.blue(), 0))
                painter.setBrush(QBrush(sh_grad))
                painter.drawRect(QRectF(hl_x, 0.0, hl_w, h))
                painter.restore()

        painter.end()
