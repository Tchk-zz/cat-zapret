"""The three built-in visual presets."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    id: str
    name_ru: str
    name_en: str
    stylesheet: str


THEMES = (
    Theme("purple", "Фиолетовая", "Purple", "DARK"),
    Theme("light", "Светлая", "Light", "WIN11_LIGHT"),
    Theme("dark", "Тёмная", "Dark", "WIN11_DARK"),
)


def theme_ids() -> list[str]:
    return [theme.id for theme in THEMES]


def get_theme(theme_id: str) -> Theme:
    return next((theme for theme in THEMES if theme.id == theme_id), THEMES[0])


def get_theme_qss(theme_id: str, base_qss: dict[str, str]) -> str:
    return base_qss[get_theme(theme_id).stylesheet]
