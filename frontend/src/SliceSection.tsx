import { useCallback, useEffect, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api, errorMessage, type Profile, type Slice } from "./api";
import { useServerEvents } from "./events";
import { formatDuration, formatNumber } from "./links";
import { PrintControls } from "./PrintControls";
import { serverText } from "./serverText";

interface Props {
  cutterId: string;
  /** While the cutter has unsaved changes, its saved model isn't the one on screen */
  disabled: boolean;
}

/** Slices a saved cutter with a profile, offers the G-code, and prints it. */
export function SliceSection({ cutterId, disabled }: Props) {
  const { t } = useTranslation();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [slices, setSlices] = useState<Slice[] | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadProfiles = useCallback(() => {
    api.listProfiles().then(setProfiles, (e) => setError(errorMessage(e)));
  }, []);
  const loadSlices = useCallback(() => {
    api.listSlices(cutterId).then(setSlices, (e) => setError(errorMessage(e)));
  }, [cutterId]);
  useEffect(loadProfiles, [loadProfiles]);
  useEffect(loadSlices, [loadSlices]);
  useServerEvents("slice", loadSlices);
  useServerEvents("cutter", (id) => {
    if (id === null || id === cutterId) loadSlices();
  });
  useServerEvents("profile", () => {
    loadProfiles();
    loadSlices();
  });

  const profile =
    profiles?.find((p) => p.id === chosen) ?? profiles?.find((p) => p.is_default) ?? profiles?.[0];
  const slice = slices?.find((s) => s.profile_id === profile?.id && !s.outdated);
  const busy = starting || slice?.state === "slicing";

  async function start() {
    if (!profile) return;
    setError(null);
    setStarting(true);
    try {
      const started = await api.slice(cutterId, profile.id);
      setSlices((list) => [started, ...(list ?? []).filter((s) => s.id !== started.id)]);
      loadSlices(); // it may have finished before the line above
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setStarting(false);
    }
  }

  return (
    <section>
      <h2>{t("slicing.title")}</h2>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {profiles?.length === 0 && (
        <p className="hint">
          <Trans i18nKey="slicing.noProfiles" components={{ a: <a href="#/profiles" /> }} />
        </p>
      )}
      {profile && slices && (
        <>
          <label>
            {t("slicing.profile")}
            <select value={profile.id} onChange={(event) => setChosen(event.target.value)}>
              {profiles?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          {profile.warning && <p className="warning">{serverText(profile.warning)}</p>}
          {slice?.state === "failed" && slice.error && (
            <p className="error">{serverText(slice.error)}</p>
          )}
          {slice?.state === "done" ? (
            <>
              <Estimates slice={slice} />
              <div className="row">
                {disabled ? (
                  <button disabled>{t("slicing.download")}</button>
                ) : (
                  <a className="button" href={api.gcodeUrl(slice.id)} download>
                    {t("slicing.download")}
                  </a>
                )}
              </div>
            </>
          ) : (
            <div className="row">
              <button disabled={busy || disabled} onClick={() => void start()}>
                {busy ? t("slicing.slicing") : slice ? t("slicing.sliceAgain") : t("slicing.slice")}
              </button>
            </div>
          )}
          <PrintControls cutterId={cutterId} profileId={profile.id} disabled={disabled} />
        </>
      )}
    </section>
  );
}

function Estimates({ slice }: { slice: Slice }) {
  const { t } = useTranslation();
  const filament = [
    slice.filament_g !== null && t("slicing.grams", { value: formatNumber(slice.filament_g, 1) }),
    slice.filament_mm !== null &&
      t("slicing.metres", { value: formatNumber(slice.filament_mm / 1000, 2) }),
  ].filter(Boolean);
  return (
    <div>
      {slice.print_seconds !== null && (
        <p className="size">{formatDuration(slice.print_seconds)}</p>
      )}
      <p className="hint">
        {[
          t("slicing.printTime"),
          filament.length > 0 && t("slicing.filament", { amount: filament.join(", ") }),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </div>
  );
}
