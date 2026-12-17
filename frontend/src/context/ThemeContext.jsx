import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useAuth } from './AuthContext';
import { authApi } from '../services/api';

const STORAGE_KEYS = {
  appearanceMode: 'tb_appearance_mode',
  accentColor: 'tb_accent_color',
  language: 'tb_language',
};

export const APPEARANCE_MODES = ['light', 'dark', 'system'];

export const ACCENT_PALETTES = {
  blue: {
    key: 'blue',
    primary: '#2563eb',
    dark: '#1d4ed8',
    accent: '#0284c7',
    chartColors: ['#2563eb', '#0284c7', '#f59e0b', '#ef4444', '#8b5cf6', '#10b981', '#64748b'],
  },
  green: {
    key: 'green',
    primary: '#16a34a',
    dark: '#15803d',
    accent: '#10b981',
    chartColors: ['#16a34a', '#10b981', '#0284c7', '#f59e0b', '#8b5cf6', '#ef4444', '#64748b'],
  },
  purple: {
    key: 'purple',
    primary: '#7c3aed',
    dark: '#6d28d9',
    accent: '#8b5cf6',
    chartColors: ['#7c3aed', '#8b5cf6', '#0284c7', '#f59e0b', '#10b981', '#ef4444', '#64748b'],
  },
  orange: {
    key: 'orange',
    primary: '#ea580c',
    dark: '#c2410c',
    accent: '#f97316',
    chartColors: ['#ea580c', '#f59e0b', '#0284c7', '#10b981', '#8b5cf6', '#ef4444', '#64748b'],
  },
  teal: {
    key: 'teal',
    primary: '#0f766e',
    dark: '#0d5c56',
    accent: '#14b8a6',
    chartColors: ['#0f766e', '#0284c7', '#f59e0b', '#ef4444', '#8b5cf6', '#10b981', '#64748b'],
  },
  rose: {
    key: 'rose',
    primary: '#e11d48',
    dark: '#be123c',
    accent: '#f43f5e',
    chartColors: ['#e11d48', '#f43f5e', '#0284c7', '#f59e0b', '#8b5cf6', '#10b981', '#64748b'],
  },
};

export const SUPPORTED_LANGUAGES = ['en', 'te', 'hi'];

const ThemeContext = createContext(null);

function readStored(key, allowed, fallback) {
  try {
    const val = localStorage.getItem(key);
    return allowed.includes(val) ? val : fallback;
  } catch {
    return fallback;
  }
}

export function ThemeProvider({ children }) {
  const { user, profile, refreshProfile } = useAuth();
  const { i18n } = useTranslation();

  const [appearanceMode, setAppearanceMode] = useState(() =>
    readStored(STORAGE_KEYS.appearanceMode, APPEARANCE_MODES, 'light')
  );
  const [accentColor, setAccentColor] = useState(() =>
    readStored(STORAGE_KEYS.accentColor, Object.keys(ACCENT_PALETTES), 'blue')
  );
  const [language, setLanguage] = useState(() =>
    readStored(STORAGE_KEYS.language, SUPPORTED_LANGUAGES, 'en')
  );
  const [systemPrefersDark, setSystemPrefersDark] = useState(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return false;
    return window.matchMedia('(prefers-color-scheme: dark)').matches;
  });

  // Listen to OS/device dark-mode changes when System Default is selected
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (e) => setSystemPrefersDark(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const resolvedMode =
    appearanceMode === 'system' ? (systemPrefersDark ? 'dark' : 'light') : appearanceMode;

  // Apply DOM attributes and CSS theme attributes
  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-theme', resolvedMode);
    root.setAttribute('data-bs-theme', resolvedMode);
    root.setAttribute('data-accent', accentColor);
  }, [resolvedMode, accentColor]);

  // Apply language to i18next & <html lang="...">
  useEffect(() => {
    document.documentElement.lang = language;
    if (i18n.language !== language) {
      i18n.changeLanguage(language);
    }
  }, [language, i18n]);

  // Sync from authenticated Firestore profile on login / refresh
  useEffect(() => {
    if (!user || !profile) return;

    const nextMode = APPEARANCE_MODES.includes(profile.appearanceMode)
      ? profile.appearanceMode
      : 'light';
    const nextAccent = ACCENT_PALETTES[profile.accentColor] ? profile.accentColor : 'blue';
    const nextLang = SUPPORTED_LANGUAGES.includes(profile.language) ? profile.language : 'en';

    setAppearanceMode(nextMode);
    setAccentColor(nextAccent);
    setLanguage(nextLang);
    try {
      localStorage.setItem(STORAGE_KEYS.appearanceMode, nextMode);
      localStorage.setItem(STORAGE_KEYS.accentColor, nextAccent);
      localStorage.setItem(STORAGE_KEYS.language, nextLang);
    } catch {
      // ignore storage errors
    }
  }, [user?.uid, profile?.appearanceMode, profile?.accentColor, profile?.language]);

  const updatePreferences = async (updates, { syncRemote = true } = {}) => {
    const payload = {};
    if (updates.appearanceMode && APPEARANCE_MODES.includes(updates.appearanceMode)) {
      setAppearanceMode(updates.appearanceMode);
      payload.appearanceMode = updates.appearanceMode;
      try {
        localStorage.setItem(STORAGE_KEYS.appearanceMode, updates.appearanceMode);
      } catch {
        // ignore
      }
    }
    if (updates.accentColor && ACCENT_PALETTES[updates.accentColor]) {
      setAccentColor(updates.accentColor);
      payload.accentColor = updates.accentColor;
      try {
        localStorage.setItem(STORAGE_KEYS.accentColor, updates.accentColor);
      } catch {
        // ignore
      }
    }
    if (updates.language && SUPPORTED_LANGUAGES.includes(updates.language)) {
      setLanguage(updates.language);
      payload.language = updates.language;
      try {
        localStorage.setItem(STORAGE_KEYS.language, updates.language);
      } catch {
        // ignore
      }
    }

    if (syncRemote && user && Object.keys(payload).length > 0) {
      await authApi.updateProfile(payload);
      await refreshProfile();
    }
  };

  const palette = ACCENT_PALETTES[accentColor] || ACCENT_PALETTES.blue;

  const value = useMemo(
    () => ({
      appearanceMode,
      resolvedMode,
      accentColor,
      language,
      palette,
      isDark: resolvedMode === 'dark',
      updatePreferences,
    }),
    [appearanceMode, resolvedMode, accentColor, language, palette]
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error('useTheme must be used within ThemeProvider');
  return ctx;
}
