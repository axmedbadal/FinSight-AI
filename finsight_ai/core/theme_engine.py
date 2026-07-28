"""Theme engine for FinSight AI.

A singleton service that reads ``theme.json`` and exposes colours, typography,
spacing and layout values to every surface (web dashboard, mobile app and
reports).  Theming is intentionally centralized so there is a single source of
truth for the visual design system.
"""
import json
from pathlib import Path
from typing import Any, Optional

from typing_extensions import Self


class ThemeEngine:
    """Centralized theme loader and accessor."""

    _instance: Optional["ThemeEngine"] = None
    _theme: dict[str, Any] | None = None

    def __new__(cls) -> Self:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._load_theme()
        return cls._instance

    @classmethod
    def _load_theme(cls) -> None:
        theme_path = Path(__file__).with_name("theme.json")
        with open(theme_path, "r", encoding="utf-8") as f:
            cls._theme = json.load(f)

    def reload(self) -> None:
        """Reload theme.json from disk (useful during development)."""
        self._load_theme()

    def get(self, path: str, mode: str = "dark") -> Any:
        """Retrieve a value from the theme by dot-separated path.

        When ``mode`` is ``'light'`` the engine first looks up the same path in
        the ``light`` override block.  If the path is not overridden it falls
        back to the dark/base value.
        """
        keys = path.split(".")
        value = self._theme
        for key in keys:
            if not isinstance(value, dict) or key not in value:
                raise KeyError(f"Theme path not found: {path}")
            value = value[key]

        if mode == "light":
            light_value = self._theme.get("light")
            if isinstance(light_value, dict):
                try:
                    override = light_value
                    for key in keys:
                        override = override[key]
                    return override
                except (KeyError, TypeError):
                    pass
        return value

    def css_variables(self, mode: str = "dark") -> str:
        """Generate a CSS string containing all theme variables.

        Colours, spacing, radius and layout tokens become CSS custom properties
        with names like ``--colors-background-primary``.
        """
        lines = [":root {"]

        # Colours
        colors = self._theme.get("colors", {})
        for category, values in colors.items():
            for name, val in values.items():
                lines.append(f"  --{category}-{name}: {val};")

        # Typography
        typography = self._theme.get("typography", {})
        for category, values in typography.items():
            if isinstance(values, dict):
                for name, val in values.items():
                    lines.append(f"  --typography-{category}-{name}: {val};")

        # Spacing, radius, layout, animation
        for section in ("spacing", "radius", "layout", "animation"):
            section_data = self._theme.get(section, {})
            for name, val in section_data.items():
                lines.append(f"  --{section}-{name}: {val};")

        lines.append("}")

        # Light mode overrides
        light = self._theme.get("light")
        if isinstance(light, dict):
            lines.append("\n[data-theme='light'], [data-theme='light'] :root {")
            for category, values in light.items():
                if not isinstance(values, dict):
                    continue
                for name, val in values.items():
                    var_name = f"--{category}-{name}"
                    lines.append(f"  {var_name}: {val};")
            lines.append("}")

        return "\n".join(lines)

    def react_native_styles(self) -> dict[str, Any]:
        """Return a React-Native friendly style token dictionary."""
        return {
            "bgPrimary": self.get("colors.background.primary"),
            "bgSecondary": self.get("colors.background.secondary"),
            "bgTertiary": self.get("colors.background.tertiary"),
            "textPrimary": self.get("colors.text.primary"),
            "textSecondary": self.get("colors.text.secondary"),
            "textMuted": self.get("colors.text.muted"),
            "bullish": self.get("colors.semantic.bullish"),
            "bearish": self.get("colors.semantic.bearish"),
            "neutral": self.get("colors.semantic.neutral"),
            "caution": self.get("colors.semantic.caution"),
            "info": self.get("colors.semantic.info"),
            "accent": self.get("colors.accent.primary"),
            "accentSecondary": self.get("colors.accent.secondary"),
            "chartCandleUp": self.get("colors.chart.candleUp"),
            "chartCandleDown": self.get("colors.chart.candleDown"),
            "radiusSm": int(self.get("radius.sm").replace("px", "")),
            "radiusMd": int(self.get("radius.md").replace("px", "")),
            "radiusLg": int(self.get("radius.lg").replace("px", "")),
            "spaceSm": int(self.get("spacing.sm").replace("px", "")),
            "spaceMd": int(self.get("spacing.md").replace("px", "")),
            "spaceLg": int(self.get("spacing.lg").replace("px", "")),
        }


# Global singleton accessor
theme = ThemeEngine()
