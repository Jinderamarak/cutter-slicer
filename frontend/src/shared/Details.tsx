import { useTranslation } from "react-i18next";

/** The technical cause of a problem, to expand. */
export function Details({ text }: { text: string | null }) {
  const { t } = useTranslation();
  if (!text) return null;
  return (
    <details>
      <summary>{t("common.technicalDetails")}</summary>
      <pre>{text}</pre>
    </details>
  );
}
