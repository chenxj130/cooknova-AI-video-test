import { createI18n } from "vue-i18n";
import zhCN from "./zh-CN";
import zhHK from "./zh-HK";
import en from "./en";
import ja from "./ja";
import ko from "./ko";

export type LocaleCode = "zh-CN" | "zh-HK" | "en" | "ja" | "ko";

export const SUPPORTED_LOCALES: ReadonlyArray<{ code: LocaleCode; label: string; flag: string }> = [
  { code: "zh-CN", label: "简体中文", flag: "🇨🇳" },
  { code: "zh-HK", label: "繁體中文（香港）", flag: "🇭🇰" },
  { code: "en", label: "English", flag: "🇺🇸" },
  { code: "ja", label: "日本語", flag: "🇯🇵" },
  { code: "ko", label: "한국어", flag: "🇰🇷" },
];

export function isSupportedLocale(s: string | null | undefined): s is LocaleCode {
  return !!s && SUPPORTED_LOCALES.some((l) => l.code === s);
}

function readStoredLocale(): LocaleCode {
  try {
    const v = localStorage.getItem("locale");
    return isSupportedLocale(v) ? v : "zh-CN";
  } catch {
    return "zh-CN";
  }
}

export const i18n = createI18n({
  legacy: false,
  locale: readStoredLocale(),
  fallbackLocale: "zh-CN",
  messages: {
    "zh-CN": zhCN,
    "zh-HK": zhHK,
    en,
    ja,
    ko,
  },
});

// 暴露到 window 以便在事件处理器里访问（vue-i18n 9.x 是 ref）
if (typeof window !== "undefined") {
  (window as any).__AI_I18N__ = i18n;
  const code = readStoredLocale();
  document.documentElement.setAttribute("lang", code);
}

/**
 * 切换语言并持久化。
 *   import i18n, { switchLocale } from "@/i18n";
 *   switchLocale("ja");
 */
export function switchLocale(code: LocaleCode): void {
  if (!isSupportedLocale(code)) return;
  const anyI18n: any = i18n as any;
  if (anyI18n?.locale && typeof anyI18n.locale === "object" && "value" in anyI18n.locale) {
    anyI18n.locale.value = code;
  } else if (anyI18n?.locale) {
    anyI18n.locale = code;
  }
  try {
    localStorage.setItem("locale", code);
  } catch {
    /* private mode: 忽略 */
  }
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("lang", code);
  }
}

export default i18n;