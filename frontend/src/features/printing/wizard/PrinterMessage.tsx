import { useTranslation } from "react-i18next";
import type { PrinterStatus } from "../../../api/client";
import { serverText } from "../../../i18n/serverText";
import { Details } from "../../../shared/Details";

export function PrinterMessage({ status }: { status: PrinterStatus | null }) {
  const { t } = useTranslation();
  if (!status) return null;
  if (!status.configured) return <p className="quiet">{t("wizard.noPrinter")}</p>;
  if (!status.message) return null;
  return (
    <div className={status.ready ? "quiet" : "warning"}>
      {serverText(status.message)}{" "}
      {!status.ready && <a href="#/prints">{t("wizard.showPrints")}</a>}
      <Details text={status.details} />
    </div>
  );
}
