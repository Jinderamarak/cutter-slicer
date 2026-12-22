import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { PrinterStatus, Profile, Slice } from "../../../api/client";
import { serverText } from "../../../i18n/serverText";
import { PrinterMessage } from "./PrinterMessage";
import { Summary } from "./Summary";

interface Props {
  /** The profile that the print is calculated with */
  picked: Profile;
  slice: Slice | null;
  failed: boolean;
  status: PrinterStatus | null;
  cancel: ReactNode;
  onBack(): void;
  onRetry(): void;
  onContinue(): void;
  onClose(): void;
}

export function CheckStep(props: Props) {
  const { t } = useTranslation();
  const { picked, slice, failed, status, cancel, onBack, onRetry, onContinue, onClose } = props;
  return (
    <>
      {slice?.state === "failed" && slice.error && (
        <p className="error" role="alert">
          {serverText(slice.error)}
        </p>
      )}
      <Summary profile={picked} slice={slice?.state === "done" ? slice : null} />
      {!failed && slice?.state !== "done" && (
        <div role="status">
          <p>{t("wizard.calculating")}</p>
          <progress aria-label={t("wizard.calculating")} />
        </div>
      )}
      {slice?.state === "done" && <PrinterMessage status={status} />}
      <div className="row">
        {status?.configured !== false && cancel}
        <button onClick={onBack}>{t("wizard.back")}</button>
        {failed ? (
          <button className="primary" onClick={onRetry}>
            {t("wizard.tryAgain")}
          </button>
        ) : status && !status.configured ? (
          <button className="primary" disabled={slice?.state !== "done"} onClick={onClose}>
            {t("wizard.close")}
          </button>
        ) : (
          <button
            className="primary"
            disabled={slice?.state !== "done" || !status?.ready}
            onClick={onContinue}
          >
            {t("wizard.continue")}
          </button>
        )}
      </div>
    </>
  );
}
