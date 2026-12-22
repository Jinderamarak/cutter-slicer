import { useTranslation } from "react-i18next";
import type { Print } from "../../../api/client";
import { formatLocale } from "../../../i18n/i18n";
import { serverText } from "../../../i18n/serverText";
import { formatDuration } from "../../../shared/format";
import { CutterName } from "./CutterName";

function titleKey(print: Print) {
  if (print.cancelling) return "prints.cancelling";
  if (print.state === "slicing") return "prints.slicing";
  if (print.state === "uploading") return "prints.uploading";
  return print.paused ? "prints.paused" : "prints.printing";
}

export function ActivePrint({ print, onCancel }: { print: Print; onCancel: () => void }) {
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
