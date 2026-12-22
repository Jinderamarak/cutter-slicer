import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, errorMessage, type Slice } from "./api";
import { useServerEvents } from "./events";

interface Props {
  cutterId: string;
  /** While the saved model isn't the one on screen, or there is none */
  disabled: boolean;
  /** The print wizard is open, which may calculate a print */
  printing: boolean;
}

/** The files of a cutter, for those who print it in another way. */
export function MoreOptions({ cutterId, disabled, printing }: Props) {
  const { t } = useTranslation();
  const [slices, setSlices] = useState<Slice[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.listSlices(cutterId).then(
      (found) => {
        setSlices(found);
        setError(null);
      },
      (e) => setError(errorMessage(e)),
    );
  }, [cutterId]);
  useEffect(load, [load, printing]);
  useServerEvents("slice", load);
  useServerEvents("profile", load);
  useServerEvents("cutter", (id) => {
    if (id === null || id === cutterId) load();
  });

  const last = slices?.find((slice) => slice.state === "done" && !slice.outdated);
  return (
    <details className="more">
      <summary>{t("cutter.more")}</summary>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <Download href={api.modelUrl(cutterId)} disabled={disabled}>
        {t("cutter.downloadStl")}
      </Download>
      <Download href={last ? api.gcodeUrl(last.id) : ""} disabled={disabled || !last}>
        {t("cutter.downloadGcode")}
      </Download>
      {slices && (
        <p className="hint">
          {last ? t("cutter.gcodeProfile", { name: last.profile_name }) : t("cutter.noGcode")}
        </p>
      )}
    </details>
  );
}

interface DownloadProps {
  href: string;
  disabled: boolean;
  children: string;
}

function Download({ href, disabled, children }: DownloadProps) {
  if (disabled) return <button disabled>{children}</button>;
  return (
    <a className="button" href={href} download>
      {children}
    </a>
  );
}
