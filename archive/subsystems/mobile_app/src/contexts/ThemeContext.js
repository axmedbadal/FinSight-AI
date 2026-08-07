import React, { createContext, useContext, useState, useEffect } from 'react';
import { Appearance } from 'react-native';

// Feature flag: set to true to enable centralized theme from Flask API.
// When false, the app uses the local CommonStyles.js colors.
export const USE_THEME_CONTEXT = false;

const FALLBACK_THEME = {
  bgPrimary: '#0D0E12',
  bgSecondary: '#14151A',
  bgTertiary: '#1A1B22',
  textPrimary: '#FFFFFF',
  textSecondary: '#9CA3AF',
  textMuted: '#4B5563',
  bullish: '#22C55E',
  bearish: '#EF4444',
  neutral: '#F59E0B',
  caution: '#F97316',
  info: '#3B82F6',
  accent: '#3B82F6',
  accentSecondary: '#8B5CF6',
  chartCandleUp: '#22C55E',
  chartCandleDown: '#EF4444',
  radiusSm: 4,
  radiusMd: 8,
  radiusLg: 12,
  spaceSm: 8,
  spaceMd: 12,
  spaceLg: 16,
};

const ThemeContext = createContext(FALLBACK_THEME);

export function ThemeProvider({ children, apiUrl = 'http://localhost:5000' }) {
  const [theme, setTheme] = useState(FALLBACK_THEME);
  const [mode, setMode] = useState(Appearance?.getColorScheme?.() || 'dark');

  useEffect(() => {
    if (!USE_THEME_CONTEXT) return;
    fetch(`${apiUrl}/api/theme/rn`)
      .then((res) => res.json())
      .then((data) => {
        if (data && data.bgPrimary) {
          setTheme(data);
        }
      })
      .catch(() => {
        // Keep fallback theme on error
      });
  }, [apiUrl, mode]);

  const toggleTheme = () => {
    setMode((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  return (
    <ThemeContext.Provider value={{ ...theme, mode, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}

export default ThemeContext;
