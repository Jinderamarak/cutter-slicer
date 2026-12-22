import { useCallback, useEffect, useState } from "react";
import { api, type PrinterStatus } from "../../../api/client";
import { useServerEvents } from "../../../api/events";

const CHECK_SECONDS = 10;

/** Whether a print can be sent, checked again from time to time. */
export function usePrinter() {
  const [status, setStatus] = useState<PrinterStatus | null>(null);
  const reload = useCallback(() => {
    api.printer().then(setStatus, () => setStatus(null));
  }, []);
  useEffect(() => {
    reload();
    const timer = setInterval(reload, CHECK_SECONDS * 1000);
    return () => clearInterval(timer);
  }, [reload]);
  useServerEvents("print", () => {
    // While something is printing this comes every few seconds, and the timer is enough
    if (status?.ready) reload();
  });
  return { status, reload };
}
