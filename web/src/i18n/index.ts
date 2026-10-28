// Language setup: German by default, English as second language. The choice is kept in
// localStorage (a preference, no cookie); <html lang> follows it (screen readers).
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { de } from './de';
import { en } from './en';

const KEY = 'freight.language';

function saved(): 'de' | 'en' {
  try {
    return window.localStorage.getItem(KEY) === 'en' ? 'en' : 'de';
  } catch {
    return 'de';
  }
}

void i18n.use(initReactI18next).init({
  resources: { de: { translation: de }, en: { translation: en } },
  lng: typeof window === 'undefined' ? 'de' : saved(),
  fallbackLng: 'de',
  interpolation: { escapeValue: false },
  returnNull: false,
});

i18n.on('languageChanged', (lng) => {
  try {
    window.localStorage.setItem(KEY, lng);
  } catch {
    // ignore
  }
  if (typeof document !== 'undefined') document.documentElement.lang = lng;
});
if (typeof document !== 'undefined') document.documentElement.lang = i18n.language;

export default i18n;

/** The API's German or English text for the current language (fallback: the other one). */
export function apiText(item: { message_de: string; message_en: string }, language: string) {
  return (language.startsWith('en') ? item.message_en : item.message_de) || item.message_de;
}
