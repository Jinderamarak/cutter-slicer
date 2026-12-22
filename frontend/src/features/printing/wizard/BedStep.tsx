import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { PrinterStatus } from "../../../api/client";
import { PrinterMessage } from "./PrinterMessage";

interface Props {
  status: PrinterStatus | null;
  starting: boolean;
  cancel: ReactNode;
  onBack(): void;
  onStart(): void;
}

export function BedStep({ status, starting, cancel, onBack, onStart }: Props) {
  const { t } = useTranslation();
  return (
    <>
      <p>{t("wizard.bedHint")}</p>
      <PrinterMessage status={status} />
      <div className="row">
        {cancel}
        <button disabled={starting} onClick={onBack}>
          {t("wizard.back")}
        </button>
        <button
          className="primary"
          disabled={starting || !status?.ready}
          onClick={(event) => {
            // The second half of a double click on "Continue" must not start the printer
            if (event.detail <= 1) onStart();
          }}
        >
          {starting ? t("wizard.starting") : t("wizard.start")}
        </button>
      </div>
    </>
  );
}
