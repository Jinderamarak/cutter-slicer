import { useTranslation } from "react-i18next";

export function Legend() {
  const { t } = useTranslation();
  return (
    <ul className="legend">
      <li className="closed">{t("editor.legend.closed")}</li>
      <li className="open">{t("editor.legend.open")}</li>
      <li className="connector">{t("editor.legend.connector")}</li>
      <li className="invalid">{t("editor.legend.invalid")}</li>
    </ul>
  );
}
