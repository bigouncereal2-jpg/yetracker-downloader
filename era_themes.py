from dataclasses import dataclass
import re
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPixmap


def _lerp_c(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def _luminance(c: QColor) -> float:
    return (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) / 255.0


@dataclass(frozen=True)
class EraTheme:
    primary: QColor
    secondary: QColor
    surface_tint: QColor
    name: str = "Default"

    def lerp(self, other: "EraTheme", t: float) -> "EraTheme":
        return EraTheme(
            primary=_lerp_c(self.primary, other.primary, t),
            secondary=_lerp_c(self.secondary, other.secondary, t),
            surface_tint=_lerp_c(self.surface_tint, other.surface_tint, t),
            name=other.name if t >= 0.5 else self.name,
        )

    def primary_top(self) -> QColor:
        return _lerp_c(self.primary, self.secondary, 0.12)

    def primary_bottom(self) -> QColor:
        return _lerp_c(self.primary, QColor("#0d0c0b"), 0.28)

    def primary_hover_top(self) -> QColor:
        return _lerp_c(self.primary, QColor("#ffffff"), 0.20)

    def primary_hover_bottom(self) -> QColor:
        return _lerp_c(self.primary, QColor("#0d0c0b"), 0.16)

    def primary_border(self) -> QColor:
        return _lerp_c(self.primary, QColor("#ffffff"), 0.28)

    def ink_on_primary(self) -> QColor:
        return QColor("#0f0d0c") if _luminance(self.primary) >= 0.54 else QColor("#ffffff")

    def accent_text(self) -> QColor:
        col = _lerp_c(self.primary, self.secondary, 0.34)
        if _luminance(col) < 0.62:
            col = _lerp_c(col, QColor("#ffffff"), 0.36)
        return col

    def dark_fill(self, amount: float = 0.22) -> QColor:
        return _lerp_c(self.surface_tint, self.primary, amount)

    def dark_card_top(self) -> QColor:
        return _lerp_c(QColor("#171616"), self.surface_tint, 0.65)

    def dark_card_bot(self) -> QColor:
        return _lerp_c(QColor("#111011"), self.surface_tint, 0.72)

    def border_subtle(self) -> QColor:
        return _lerp_c(QColor("#29282a"), self.primary, 0.20)

    def border_hero(self) -> QColor:
        return _lerp_c(QColor("#323034"), self.primary, 0.36)

    def border_accent(self) -> QColor:
        return _lerp_c(QColor("#2e2d30"), self.primary, 0.62)

    def hex_primary(self) -> str:
        return self.primary.name()

    def hex_secondary(self) -> str:
        return self.secondary.name()

    def hex_accent_text(self) -> str:
        return self.accent_text().name()


DEFAULT_BRASS_THEME = EraTheme(
    primary=QColor("#cfa049"),
    secondary=QColor("#f3e4c2"),
    surface_tint=QColor("#12100d"),
    name="Studio Brass",
)

_RAW_ERA_PALETTES: dict[str, tuple[str, str, str]] = {
    "808s & heartbreak": ("#e53935", "#f2f4f7", "#121316"),
    "before the college dropout": ("#d6a354", "#f2e7d3", "#110f0c"),
    "bully [v1]": ("#f0f0f2", "#9e9ea6", "#080809"),
    "bully [v2]": ("#f0f0f2", "#9e9ea6", "#080809"),
    "bully": ("#f0f0f2", "#9e9ea6", "#080809"),
    "carti ye": ("#c2a27c", "#ece2d4", "#100e0c"),
    "cruel summer": ("#ece9e2", "#bab4a8", "#0d0d0e"),
    "cruel winter [v1]": ("#eee6d6", "#ada496", "#0f0e0c"),
    "cruel winter [v2]": ("#eee6d6", "#ada496", "#0f0e0c"),
    "cruel winter": ("#eee6d6", "#ada496", "#0f0e0c"),
    "cuck": ("#dc2f2f", "#d8c38c", "#130b0a"),
    "daytona": ("#d4b682", "#f3ebd9", "#100e0b"),
    "donda [v1]": ("#f95a37", "#52d18a", "#140c0a"),
    "donda [v2]": ("#e63946", "#f5a55d", "#140a0b"),
    "donda [v3]": ("#ededf0", "#8d8d96", "#070708"),
    "donda": ("#ededf0", "#8d8d96", "#070708"),
    "donda 2 [v1]": ("#f57c22", "#ffd285", "#140c08"),
    "donda 2 [v2]": ("#f57c22", "#ffd285", "#140c08"),
    "donda 2": ("#f57c22", "#ffd285", "#140c08"),
    "god's country": ("#4fd1b5", "#f28c4e", "#0a1210"),
    "good ass job": ("#d96846", "#f0ce82", "#130d0b"),
    "good ass job (2018)": ("#d96846", "#f0ce82", "#130d0b"),
    "graduation": ("#e44eb5", "#f6c949", "#130c14"),
    "hitler": ("#d6b590", "#f4ebde", "#0b0908"),
    "love everyone": ("#d6b590", "#f4ebde", "#0b0908"),
    "in a perfect world": ("#f5f5f7", "#a6a6ae", "#0a0a0b"),
    "jesus is king": ("#2b6cf5", "#eef4ff", "#080d18"),
    "jesus is king: the dr. dre version": ("#38a5ff", "#edf7ff", "#08101a"),
    "k.t.s.e.": ("#d9826c", "#f0d7ba", "#120d0c"),
    "kids see ghosts": ("#f46b45", "#f9c58d", "#140d0c"),
    "late registration": ("#cc8d38", "#ead1a4", "#110d09"),
    "my beautiful dark twisted fantasy": ("#dc2638", "#e8b84b", "#15090b"),
    "nasir": ("#e6e6e8", "#9ea2aa", "#0b0b0c"),
    "never stop": ("#d9c080", "#f2ebd8", "#0e0d0a"),
    "ongoing": ("#dedad0", "#9ea89e", "#0c0d0c"),
    "so help me god": ("#f0ede6", "#9f9c95", "#0b0b0c"),
    "swish": ("#f97316", "#facc15", "#130d09"),
    "thank god for drugs": ("#ef3327", "#e4e8ee", "#0d0d0f"),
    "the college dropout": ("#d99b38", "#f2dfc0", "#120e0a"),
    "the life of pablo": ("#f26c3a", "#ffcaa6", "#150c08"),
    "turbo grafx 16": ("#1fb86c", "#ecfaf2", "#09120d"),
    "vultures 1": ("#c4a27e", "#efe5d8", "#100d0b"),
    "vultures 2": ("#b5906a", "#e8dccb", "#0f0d0b"),
    "vultures 3": ("#3ca6a8", "#daf2f2", "#091112"),
    "war": ("#f0f0f2", "#8d8d96", "#080809"),
    "watch the throne": ("#e0b354", "#f8ecd0", "#110f0a"),
    "yandhi [v1]": ("#f27cc8", "#f9f5fc", "#130d14"),
    "yandhi [v2]": ("#f27cc8", "#f9f5fc", "#130d14"),
    "yandhi": ("#f27cc8", "#f9f5fc", "#130d14"),
    "ye": ("#4ade80", "#c2d6e4", "#0a1012"),
    "yebu": ("#e63b2e", "#98a6ba", "#0f0b0c"),
    "yeezus": ("#ef3327", "#e4e8ee", "#0d0d0f"),
    "yeezus 2": ("#e6392e", "#efe9dc", "#0f0c0b"),
    "¥$": ("#d6b978", "#f5eed9", "#110f0b"),
}

ERA_THEMES: dict[str, EraTheme] = {
    k: EraTheme(QColor(p), QColor(s), QColor(bg), name=k)
    for k, (p, s, bg) in _RAW_ERA_PALETTES.items()
}


def extract_theme_from_pixmap(pixmap: QPixmap | None, name: str = "Album") -> EraTheme:
    if pixmap is None or pixmap.isNull():
        return DEFAULT_BRASS_THEME
    img = pixmap.toImage().scaled(20, 20, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    if img.isNull():
        return DEFAULT_BRASS_THEME

    r_sum = g_sum = b_sum = w_sum = 0.0
    max_sat = 0.0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            sat = (max(r, g, b) - min(r, g, b)) / 255.0
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            if lum < 0.08 or lum > 0.95:
                continue
            max_sat = max(max_sat, sat)
            w = 0.25 + sat * 3.0
            r_sum += r * w
            g_sum += g * w
            b_sum += b * w
            w_sum += w

    if w_sum < 0.5 or max_sat < 0.12:
        return EraTheme(QColor("#ececef"), QColor("#9e9ea6"), QColor("#0a0a0c"), name=name)

    prim = QColor(int(r_sum / w_sum), int(g_sum / w_sum), int(b_sum / w_sum))
    if _luminance(prim) < 0.32:
        prim = _lerp_c(prim, QColor("#ffffff"), 0.35)
    sec = _lerp_c(prim, QColor("#ffffff"), 0.62)
    bg = _lerp_c(QColor("#0b0b0d"), prim, 0.07)
    return EraTheme(prim, sec, bg, name=name)


def resolve_era_theme(album_name: str, pixmap: QPixmap | None = None) -> EraTheme:
    if not album_name:
        return DEFAULT_BRASS_THEME
    raw = album_name.split(" - ", 1)[0].strip().lower()
    raw = re.sub(r"\s+", " ", raw)
    if raw in ERA_THEMES:
        return ERA_THEMES[raw]
    clean = re.sub(r"\[.*?\]|\(.*?\)", "", raw).strip()
    if clean in ERA_THEMES:
        return ERA_THEMES[clean]
    for key, theme in ERA_THEMES.items():
        if len(key) >= 4 and (key in raw or (clean and clean in key)):
            return theme
    if "black skinhead" in raw:
        return ERA_THEMES["yeezus"]
    return extract_theme_from_pixmap(pixmap, name=album_name)
