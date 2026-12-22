import { useCallback, useEffect, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api, type Cutter, errorMessage } from "../../api/client";
import { useServerEvents } from "../../api/events";
import { serverText } from "../../i18n/serverText";
import { formatMm } from "../../shared/format";
import { cutterHref } from "../../shared/links";
import { Navigation } from "../../shared/Navigation";

export function CuttersPage() {
  const { t } = useTranslation();
  const [cutters, setCutters] = useState<Cutter[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.listCutters().then(setCutters, (e) => setError(errorMessage(e)));
  }, []);
  useEffect(load, [load]);
  useServerEvents("cutter", load);

  return (
    <main className="library">
      <Navigation current="cutters" />
      <h1>{t("cutters.title")}</h1>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {cutters?.length === 0 && (
        <p className="quiet">
          <Trans i18nKey="cutters.empty" components={{ a: <a href="#/" /> }} />
        </p>
      )}
      <ul className="cards">
        {cutters?.map((cutter) => (
          <li key={cutter.id} className="card">
            <a href={cutterHref(cutter.id)}>
              <img
                src={api.cutterThumbnailUrl(cutter.id, cutter.stl_hash)}
                className="cutter"
                alt=""
                loading="lazy"
              />
              <strong>{cutter.name}</strong>
            </a>
            {cutter.error ? (
              <p className="warn">{serverText(cutter.error)}</p>
            ) : (
              cutter.width_mm !== null &&
              cutter.height_mm !== null && (
                <p className="quiet">
                  {t("common.sizeMm", {
                    width: formatMm(cutter.width_mm),
                    height: formatMm(cutter.height_mm),
                  })}
                </p>
              )
            )}
          </li>
        ))}
      </ul>
    </main>
  );
}
