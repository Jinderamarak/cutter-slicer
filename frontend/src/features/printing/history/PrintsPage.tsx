import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, errorMessage, type Print, type PrinterStatus } from "../../../api/client";
import { useServerEvents } from "../../../api/events";
import { Navigation } from "../../../shared/Navigation";
import { ActivePrint } from "./ActivePrint";
import { PastPrint } from "./PastPrint";
import { PrinterLine } from "./PrinterLine";

const isActive = (print: Print) => print.finished === null;

export function PrintsPage() {
  const { t } = useTranslation();
  const [prints, setPrints] = useState<Print[] | null>(null);
  const [printer, setPrinter] = useState<PrinterStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.listPrints().then(setPrints, (e) => setError(errorMessage(e)));
  }, []);
  useEffect(load, [load]);
  useServerEvents("print", load);

  const active = prints?.find(isActive);
  const idle = prints !== null && !active;
  useEffect(() => {
    if (idle) api.printer().then(setPrinter, (e) => setError(errorMessage(e)));
  }, [idle]);

  async function cancel(print: Print) {
    if (!window.confirm(t("prints.cancelConfirm", { name: print.cutter_name })))
      return;
    setError(null);
    try {
      await api.cancelPrint(print.id);
    } catch (e) {
      setError(errorMessage(e));
    }
    load();
  }

  const history = prints?.filter((print) => !isActive(print));
  return (
    <main className="library">
      <Navigation current="prints" />
      <h1>{t("prints.title")}</h1>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {active && <ActivePrint print={active} onCancel={() => void cancel(active)} />}
      {idle && printer && <PrinterLine printer={printer} />}
      {history && history.length > 0 && (
        <section>
          <h2>{t("prints.earlier")}</h2>
          <ul className="prints">
            {history.map((print) => (
              <PastPrint key={print.id} print={print} />
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}
