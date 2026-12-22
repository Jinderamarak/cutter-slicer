import { useCallback, useEffect, useState } from "react";
import { api, errorMessage, type Print, type PrinterStatus } from "./api";
import { Details } from "./Details";
import { useServerEvents } from "./events";
import { cutterHref, formatDuration } from "./links";
import { Navigation } from "./Navigation";

const isActive = (print: Print) => print.finished === null;

export function PrintsPage() {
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
    if (!window.confirm(`Cancel the print of "${print.cutter_name}"? It can't be continued.`))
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
      <h1>Prints</h1>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {active && <ActivePrint print={active} onCancel={() => void cancel(active)} />}
      {idle && printer && <PrinterLine printer={printer} />}
      {history && history.length > 0 && (
        <section>
          <h2>Earlier prints</h2>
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

function PrinterLine({ printer }: { printer: PrinterStatus }) {
  if (!printer.configured)
    return (
      <p className="quiet">
        Printing isn't set up. Set OCTOPRINT_URL and OCTOPRINT_API_KEY on the server. You can still
        slice cutters and download the G-code.
      </p>
    );
  if (!printer.ready)
    return (
      <div className="warning">
        {printer.message}
        <Details text={printer.details} />
      </div>
    );
  return (
    <div className="quiet">
      {printer.message ?? "The printer is ready."} Open a <a href="#/cutters">cutter</a> to print it.
      <Details text={printer.details} />
    </div>
  );
}

function CutterName({ print }: { print: Print }) {
  return print.cutter_id ? (
    <a href={cutterHref(print.cutter_id)}>{print.cutter_name}</a>
  ) : (
    <>{print.cutter_name}</>
  );
}

function title(print: Print): string {
  if (print.cancelling) return "Cancelling…";
  if (print.state === "slicing") return "Slicing…";
  if (print.state === "uploading") return "Sending to the printer…";
  return print.paused ? "Paused" : "Printing";
}

function ActivePrint({ print, onCancel }: { print: Print; onCancel: () => void }) {
  const times = [
    print.elapsed_seconds !== null && `${formatDuration(print.elapsed_seconds)} so far`,
    print.remaining_seconds !== null && `about ${formatDuration(print.remaining_seconds)} left`,
  ].filter(Boolean);
  return (
    <section className="panel">
      <h2>
        <CutterName print={print} /> <span className="badge">{title(print)}</span>
      </h2>
      {print.state === "printing" && (
        <p className="percent">
          {print.percent === null ? "Progress unknown" : `${Math.floor(print.percent)} %`}
        </p>
      )}
      {/* Without a value, the bar shows that something is going on */}
      <progress aria-label="Progress" max={100} value={print.percent ?? undefined} />
      {times.length > 0 && <p className="quiet">{times.join(" · ")}</p>}
      {print.connection_problem && (
        <p className="warning">
          {print.connection_problem} The printer is probably still working.
          {print.progress_updated &&
            ` Last news at ${new Date(print.progress_updated).toLocaleTimeString()}.`}
        </p>
      )}
      <p className="quiet">Profile {print.profile_name}</p>
      <div className="row">
        <button disabled={print.cancelling} onClick={onCancel}>
          Cancel print
        </button>
      </div>
    </section>
  );
}

const ENDINGS = { done: "Finished", failed: "Failed", cancelled: "Cancelled" } as const;

function PastPrint({ print }: { print: Print }) {
  const ending = ENDINGS[print.state as keyof typeof ENDINGS];
  return (
    <li>
      <strong>
        <CutterName print={print} />
      </strong>
      <span className="quiet">
        {ending}
        {print.print_seconds !== null && ` in ${formatDuration(print.print_seconds)}`} ·{" "}
        {new Date(print.created).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })} ·
        profile {print.profile_name}
      </span>
      {print.error && <p className="error">{print.error}</p>}
      <Details text={print.error_details} />
    </li>
  );
}
