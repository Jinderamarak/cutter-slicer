import { Trans, useTranslation } from "react-i18next";
import type { PrinterStatus } from "../../../api/client";
import { serverText } from "../../../i18n/serverText";
import { Details } from "../../../shared/Details";

export function PrinterLine({ printer }: { printer: PrinterStatus }) {
  const { t } = useTranslation();
  if (!printer.configured)
    return <p className="quiet">{t("prints.notConfigured")}</p>;
  if (!printer.ready)
    return (
      <div className="warning">
        {printer.message && serverText(printer.message)}
        <Details text={printer.details} />
      </div>
    );
  return (
    <div className="quiet">
      {printer.message ? serverText(printer.message) : t("prints.ready")}{" "}
      <Trans i18nKey="prints.openCutter" components={{ a: <a href="#/cutters" /> }} />
      <Details text={printer.details} />
    </div>
  );
}
