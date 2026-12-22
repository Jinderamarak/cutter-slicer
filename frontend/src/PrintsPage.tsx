import { useCallback, useEffect, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api, errorMessage, type Print, type PrinterStatus } from "./api";
import { Details } from "./Details";
import { useServerEvents } from "./events";
import { formatLocale } from "./i18n";
import { cutterHref, formatDuration } from "./links";
import { Navigation } from "./Navigation";
import { serverText } from "./serverText";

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

function PrinterLine({ printer }: { printer: PrinterStatus }) {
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

function CutterName({ print }: { print: Print }) {
  return print.cutter_id ? (
    <a href={cutterHref(print.cutter_id)}>{print.cutter_name}</a>
  ) : (
    <>{print.cutter_name}</>
  );
}

function titleKey(print: Print) {
  if (print.cancelling) return "prints.cancelling";
  if (print.state === "slicing") return "prints.slicing";
  if (print.state === "uploading") return "prints.uploading";
  return print.paused ? "prints.paused" : "prints.printing";
}

function ActivePrint({ print, onCancel }: { print: Print; onCancel: () => void }) {
  const { t } = useTranslation();
  const times = [
    print.elapsed_seconds !== null &&
      t("prints.elapsed", { duration: formatDuration(print.elapsed_seconds) }),
    print.remaining_seconds !== null &&
      t("prints.remaining", { duration: formatDuration(print.remaining_seconds) }),
  ].filter(Boolean);
  return (
    <section className="panel">
      <h2>
        <CutterName print={print} /> <span className="badge">{t(titleKey(print))}</span>
      </h2>
      {print.state === "printing" && (
        <p className="percent">
          {print.percent === null
            ? t("prints.progressUnknown")
            : t("prints.percent", { percent: Math.floor(print.percent) })}
        </p>
      )}
      {/* Without a value, the bar shows that something is going on */}
      <progress aria-label={t("prints.progress")} max={100} value={print.percent ?? undefined} />
      {times.length > 0 && <p className="quiet">{times.join(" · ")}</p>}
      {print.connection_problem && (
        <p className="warning">
          {serverText(print.connection_problem)} {t("prints.probablyWorking")}{" "}
          {print.progress_updated &&
            t("prints.lastNews", {
              time: new Date(print.progress_updated).toLocaleTimeString(formatLocale()),
            })}
        </p>
      )}
      <p className="quiet">{t("prints.profile", { name: print.profile_name })}</p>
      <div className="row">
        <button disabled={print.cancelling} onClick={onCancel}>
          {t("prints.cancel")}
        </button>
      </div>
    </section>
  );
}

/** A print that has finished is in one of these states. */
type Ending = "done" | "failed" | "cancelled";

function PastPrint({ print }: { print: Print }) {
  const { t } = useTranslation();
  const ending = print.state as Ending;
  return (
    <li>
      <strong>
        <CutterName print={print} />
      </strong>
      <span className="quiet">
        {[
          print.print_seconds === null
            ? t(`prints.ended.${ending}`)
            : t(`prints.endedIn.${ending}`, { duration: formatDuration(print.print_seconds) }),
          new Date(print.created).toLocaleString(formatLocale(), {
            dateStyle: "medium",
            timeStyle: "short",
          }),
          t("prints.withProfile", { name: print.profile_name }),
        ].join(" · ")}
      </span>
      {print.error && <p className="error">{serverText(print.error)}</p>}
      <Details text={print.error_details} />
    </li>
  );
}
