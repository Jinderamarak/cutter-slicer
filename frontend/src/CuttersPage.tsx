import { useCallback, useEffect, useState } from "react";
import { api, type Cutter, errorMessage } from "./api";
import { useServerEvents } from "./events";
import { cutterHref, formatMm } from "./links";
import { Navigation } from "./Navigation";

export function CuttersPage() {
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
      <h1>Cutters</h1>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {cutters?.length === 0 && (
        <p className="quiet">
          No cutters yet. Open a <a href="#/">drawing</a>, select a closed outline and press “Make
          cutter”.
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
              <p className="warn">{cutter.error}</p>
            ) : (
              cutter.width_mm !== null &&
              cutter.height_mm !== null && (
                <p className="quiet">
                  {formatMm(cutter.width_mm)} × {formatMm(cutter.height_mm)} mm
                </p>
              )
            )}
          </li>
        ))}
      </ul>
    </main>
  );
}
