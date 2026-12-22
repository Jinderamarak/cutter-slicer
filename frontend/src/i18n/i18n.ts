import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import type { components } from "../api/api.gen";
import cs from "./locales/cs.json";
import en from "./locales/en.json";
import serverCs from "./locales/server.cs.json";

type ServerTexts = Record<NonNullable<components["schemas"]["Message"]["code"]>, string>;

/**
 * To add a language, translate en.json and the texts in the backend's messages.py to new files,
 * and list them here. The server sends its messages in English itself.
 */
const resources = {
  en: { translation: en },
  cs: { translation: cs, server: serverCs satisfies ServerTexts },
};
export type Language = keyof typeof resources;

/** Each language by its own name, for the picker. */
export const LANGUAGES: Record<Language, string> = { en: "English", cs: "Čeština" };

declare module "i18next" {
  interface CustomTypeOptions {
    resources: { translation: typeof en; server: ServerTexts };
  }
}

const STORAGE_KEY = "language";
const isSupported = (language: string | null): language is Language =>
  language !== null && Object.hasOwn(resources, language);
const primary = (tag: string) => tag.split("-")[0]!;

function storedLanguage(): Language | null {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return isSupported(stored) ? stored : null;
  } catch {
    return null; // storage can be blocked
  }
}

void i18n.use(initReactI18next).init({
  resources,
  // What was picked before, or else the first language of the browser that the app has
  lng: storedLanguage() ?? navigator.languages.map(primary).find(isSupported) ?? "en",
  fallbackLng: "en",
  // Everything is bundled, so texts are ready before the first render
  initAsync: false,
  // React escapes them already
  interpolation: { escapeValue: false },
});

/** Switches the language and remembers it in this browser. */
export function pickLanguage(language: Language) {
  void i18n.changeLanguage(language);
  try {
    window.localStorage.setItem(STORAGE_KEY, language);
  } catch {
    // It then only lasts until the page is loaded again
  }
}

/** For numbers and dates: the browser's own variant of the app's language, if it has one. */
export const formatLocale = () =>
  navigator.languages.find((tag) => primary(tag) === i18n.language) ?? i18n.language;

export default i18n;
