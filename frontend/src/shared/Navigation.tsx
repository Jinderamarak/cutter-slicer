import { useTranslation } from "react-i18next";
import { type Language, LANGUAGES, pickLanguage } from "../i18n/i18n";

export function Navigation({ current }: { current: "drawings" | "cutters" | "prints" | "profiles" }) {
  const { t, i18n } = useTranslation();
  return (
    <nav>
      <a href="#/" aria-current={current === "drawings" ? "page" : undefined}>
        {t("navigation.drawings")}
      </a>
      <a href="#/cutters" aria-current={current === "cutters" ? "page" : undefined}>
        {t("navigation.cutters")}
      </a>
      <a href="#/prints" aria-current={current === "prints" ? "page" : undefined}>
        {t("navigation.prints")}
      </a>
      <a href="#/profiles" aria-current={current === "profiles" ? "page" : undefined}>
        {t("navigation.profiles")}
      </a>
      <select
        aria-label={t("navigation.language")}
        value={i18n.language}
        onChange={(event) => pickLanguage(event.target.value as Language)}
      >
        {Object.entries(LANGUAGES).map(([language, name]) => (
          <option key={language} value={language} lang={language}>
            {name}
          </option>
        ))}
      </select>
    </nav>
  );
}
