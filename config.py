"""Static-site manifest configuration for the La Liga consumer.

The React exporter only needs the league identity block (key, display_name,
theme).  La Liga is not registered in ``pitch_oracle_core.BUILTIN_LEAGUES``,
so this repo hand-writes a small manifest config instead of deriving one from
the shared core.  Keep the attribute names aligned with the exporter's
``LEAGUE_CONFIG`` usage in ``scripts/export_static_site.py``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeConfig:
    """Visual fallbacks consumed by the React theme (CSS variables)."""

    primary: str = "#EF0000"        # La Liga red (the app's Night-theme accent)
    primary_dark: str = "#A80000"
    sidebar: str = "#faf5f5"
    page: str = "#ffffff"
    border: str = "#e9dcdc"
    muted: str = "#6b7280"


@dataclass(frozen=True)
class LaLigaManifest:
    key: str = "la-liga"
    display_name: str = "La Liga"
    theme: ThemeConfig = ThemeConfig()


LEAGUE_CONFIG = LaLigaManifest()