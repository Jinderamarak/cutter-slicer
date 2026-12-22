import { useTranslation } from "react-i18next";
import type { Print } from "../../../api/client";
import { formatLocale } from "../../../i18n/i18n";
import { serverText } from "../../../i18n/serverText";
import { Details } from "../../../shared/Details";
import { formatDuration } from "../../../shared/format";
import { CutterName } from "./CutterName";

/** A print that has finished is in one of these states. */
type Ending = "done" | "failed" | "cancelled";

export function PastPrint({ print }: { print: Print }) {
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
