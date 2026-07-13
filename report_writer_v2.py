#!/usr/bin/env python3
"""
Report Writer v2 for FinSight AI
=================================
Drop-in replacement for report_writer.py that uses the centralized theme engine.

Enable via config flag:
    USE_V2_REPORTS = True   (in config.json or environment)

When enabled, all charts and HTML reports use theme.json colours for consistency
with the v2 dashboard and mobile app.
"""

import os
import sys
from pathlib import Path

# Theme engine
sys.path.insert(0, str(Path(__file__).resolve().parent))
from finsight_ai.core.theme_engine import theme


def _hex_to_rgb(hex_color: str) -> tuple:
    """Convert '#RRGGBB' to (r, g, b)."""
    h = hex_color.lstrip('#')
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def _rgba(hex_color: str, alpha: float = 1.0) -> str:
    r, g, _b = _hex_to_rgb(hex_color)
    return f'rgba({r},{g},{_b},{alpha})'


class ThemeColors:
    """Centralized colour palette sourced from theme.json."""

    def __init__(self, mode: str = 'dark'):
        self.mode = mode

    @property
    def bullish(self):
        return theme.get('colors.semantic.bullish', self.mode)

    @property
    def bearish(self):
        return theme.get('colors.semantic.bearish', self.mode)

    @property
    def neutral(self):
        return theme.get('colors.semantic.neutral', self.mode)

    @property
    def accent(self):
        return theme.get('colors.accent.primary', self.mode)

    @property
    def bg_primary(self):
        return theme.get('colors.background.primary', self.mode)

    @property
    def bg_secondary(self):
        return theme.get('colors.background.secondary', self.mode)

    @property
    def text_primary(self):
        return theme.get('colors.text.primary', self.mode)

    @property
    def text_secondary(self):
        return theme.get('colors.text.secondary', self.mode)

    @property
    def border(self):
        return theme.get('colors.border.default', self.mode)

    @property
    def chart_candle_up(self):
        return theme.get('colors.chart.candleUp', self.mode)

    @property
    def chart_candle_down(self):
        return theme.get('colors.chart.candleDown', self.mode)


def get_plotly_template(mode: str = 'dark') -> dict:
    """Return a Plotly template dict using theme.json colours."""
    tc = ThemeColors(mode)
    return {
        'layout': {
            'paper_bgcolor': 'rgba(0,0,0,0)',
            'plot_bgcolor': 'rgba(0,0,0,0)',
            'font': {'color': tc.text_primary, 'family': 'Inter, system-ui, sans-serif'},
            'xaxis': {'gridcolor': tc.border, 'linecolor': tc.border, 'tickcolor': tc.text_secondary},
            'yaxis': {'gridcolor': tc.border, 'linecolor': tc.border, 'tickcolor': tc.text_secondary},
            'colorway': [tc.accent, tc.bullish, tc.bearish, tc.neutral, '#8B5CF6', '#F97316'],
        }
    }


def get_matplotlib_style(mode: str = 'dark') -> dict:
    """Return matplotlib rcParams overrides using theme.json colours."""
    tc = ThemeColors(mode)
    return {
        'figure.facecolor': tc.bg_primary,
        'axes.facecolor': tc.bg_secondary,
        'axes.edgecolor': tc.border,
        'axes.labelcolor': tc.text_primary,
        'text.color': tc.text_primary,
        'xtick.color': tc.text_secondary,
        'ytick.color': tc.text_secondary,
        'grid.color': tc.border,
        'axes.prop_cycle': __import__('matplotlib.pyplot').cycler(
            color=[tc.accent, tc.bullish, tc.bearish, tc.neutral]
        ),
    }


if __name__ == '__main__':
    tc = ThemeColors()
    print('Theme colours loaded from theme.json:')
    print(f'  Bullish:      {tc.bullish}')
    print(f'  Bearish:      {tc.bearish}')
    print(f'  Accent:       {tc.accent}')
    print(f'  BG Primary:   {tc.bg_primary}')
    print(f'  Text Primary: {tc.text_primary}')
    print()
    print('Plotly template keys:', list(get_plotly_template().keys()))
