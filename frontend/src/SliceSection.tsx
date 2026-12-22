import { useCallback, useEffect, useState } from "react";
import { api, errorMessage, type Profile, type Slice } from "./api";
import { useServerEvents } from "./events";
import { formatDuration } from "./links";
import { PrintControls } from "./PrintControls";

interface Props {
  cutterId: string;
  /** While the cutter has unsaved changes, its saved model isn't the one on screen */
  disabled: boolean;
}

/** Slices a saved cutter with a profile, offers the G-code, and prints it. */
export function SliceSection({ cutterId, disabled }: Props) {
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
      <h2>Print</h2>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {profiles?.length === 0 && (
        <p className="hint">
          Upload a PrusaSlicer <a href="#/profiles">profile</a> first.
        </p>
      )}
      {profile && slices && (
        <>
          <label>
            Profile
            <select value={profile.id} onChange={(event) => setChosen(event.target.value)}>
              {profiles?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          {profile.warning && <p className="warning">{profile.warning}</p>}
          {slice?.state === "failed" && <p className="error">{slice.error}</p>}
          {slice?.state === "done" ? (
            <>
              <Estimates slice={slice} />
              <div className="row">
                {disabled ? (
                  <button disabled>Download G-code</button>
                ) : (
                  <a className="button" href={api.gcodeUrl(slice.id)} download>
                    Download G-code
                  </a>
                )}
              </div>
            </>
          ) : (
            <div className="row">
              <button disabled={busy || disabled} onClick={() => void start()}>
                {busy ? "Slicing…" : slice ? "Slice again" : "Slice"}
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
  const filament = [
    slice.filament_g !== null && `${slice.filament_g.toFixed(1)} g`,
    slice.filament_mm !== null && `${(slice.filament_mm / 1000).toFixed(2)} m`,
  ].filter(Boolean);
  return (
    <div>
      {slice.print_seconds !== null && (
        <p className="size">{formatDuration(slice.print_seconds)}</p>
      )}
      <p className="hint">
        {["Estimated print time", filament.length > 0 && `${filament.join(", ")} of filament`]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </div>
  );
}
