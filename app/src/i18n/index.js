// UI language. Strings in the code are the Chinese source text; t() looks up the active
// language dictionary (falling back to English, then Chinese). Placeholders: t("共 {n} 个", { n: 3 }).
import { useEffect, useState } from "react";
import EN from "./en/index.js";
import FR from "./fr/index.js";

export const LANGUAGES = [
  { id: "zh", label: "中文" },
  { id: "en", label: "English" },
  { id: "fr", label: "Français" },
];

const DICTIONARIES = { en: EN, fr: FR };
const HTML_LANG = { zh: "zh-CN", en: "en", fr: "fr" };

function detect() {
  try {
    const saved = window.localStorage.getItem("toplocal-language");
    if (LANGUAGES.some((l) => l.id === saved)) return saved;
  } catch {
    /* storage unavailable */
  }
  const nav = (navigator.language || "zh").toLowerCase();
  if (nav.startsWith("zh")) return "zh";
  if (nav.startsWith("fr")) return "fr";
  return "en";
}

let current = detect();
const listeners = new Set();
document.documentElement.lang = HTML_LANG[current] || "en";

export function t(text, values) {
  let out = current === "zh" ? text : DICTIONARIES[current]?.[text] ?? EN[text] ?? text;
  if (values) out = out.replace(/\{(\w+)\}/g, (_, k) => (values[k] ?? ""));
  return out;
}

export function getLanguage() {
  return current;
}

export function setLanguage(lang) {
  if (lang === current || !LANGUAGES.some((l) => l.id === lang)) return;
  current = lang;
  document.documentElement.lang = HTML_LANG[lang] || "en";
  try {
    window.localStorage.setItem("toplocal-language", lang);
  } catch {
    /* storage unavailable */
  }
  listeners.forEach((fn) => fn(lang));
}

// Re-renders the calling component (the app root) when the language changes.
export function useLanguage() {
  const [lang, setLang] = useState(current);
  useEffect(() => {
    listeners.add(setLang);
    return () => listeners.delete(setLang);
  }, []);
  return [lang, setLanguage];
}
