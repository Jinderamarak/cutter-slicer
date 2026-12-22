import { useCallback, useEffect, useState } from "react";
import { api, errorMessage, type PrinterStatus } from "./api";
import { Details } from "./Details";
import { useServerEvents } from "./events";

const CHECK_SECONDS = 10;

interface Props {
  cutterId: string;
  profileId: string;
  disabled: boolean;
}

/** Starts a print, after the user has confirmed that the bed is clear. */
export function PrintControls({ cutterId, profileId, disabled }: Props) {
  const [printer, setPrinter] = useState<PrinterStatus | null>(null);
  const [bedClear, setBedClear] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    // Without an answer from the app's own server, other parts of the page show the problem
    api.printer().then(setPrinter, () => setPrinter(null));
  }, []);
  useEffect(() => {
    load();
    const timer = setInterval(load, CHECK_SECONDS * 1000);
    return () => clearInterval(timer);
  }, [load]);
  useServerEvents("print", () => {
    // While something is printing this comes every few seconds, and the timer is enough
    if (printer?.ready) load();
  });

  async function start() {
    setError(null);
    setStarting(true);
    try {
      await api.print(cutterId, profileId);
      window.location.hash = "#/prints";
    } catch (e) {
      setError(errorMessage(e));
      setBedClear(false);
      setStarting(false);
      load();
    }
  }

  if (!printer?.configured) return null;
  return (
    <>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {printer.message && (
        <div className={printer.ready ? "quiet" : "warning"}>
          {printer.message} {!printer.ready && <a href="#/prints">Show prints</a>}
          <Details text={printer.details} />
        </div>
      )}
      <label className="check">
        <input
          type="checkbox"
          checked={bedClear}
          disabled={starting || !printer.ready}
          onChange={(event) => setBedClear(event.target.checked)}
        />
        The printer's bed is clear
      </label>
      <div className="row">
        <button
          className="primary"
          disabled={disabled || starting || !bedClear || !printer.ready}
          onClick={() => void start()}
        >
          {starting ? "Starting…" : "Print"}
        </button>
      </div>
    </>
  );
}
