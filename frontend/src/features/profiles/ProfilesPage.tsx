import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, errorMessage, type Profile, type ProfileFields, type Status } from "../../api/client";
import { useServerEvents } from "../../api/events";
import { formatLocale } from "../../i18n/i18n";
import { serverText } from "../../i18n/serverText";
import { formatNozzle } from "../../shared/format";
import { Navigation } from "../../shared/Navigation";
import { EditProfile } from "./EditProfile";
import { FileButton } from "./FileButton";
import { MATERIALS_ID } from "./fields";
import { NewProfile } from "./NewProfile";
import { uniqueMaterials } from "./profileChoice";

const COMMON_MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU"];

export function ProfilesPage() {
  const { t } = useTranslation();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState<string | null>(null);
  // What is being done now: "new", or the id of a profile
  const [busy, setBusy] = useState<string | null>(null);
  // The id of the profile whose fields are open
  const [editing, setEditing] = useState<string | null>(null);

  const load = useCallback(() => {
    api.listProfiles().then(setProfiles, (e) => setError(errorMessage(e)));
  }, []);
  useEffect(load, [load]);
  useEffect(() => {
    api.status().then(setStatus, (e) => setError(errorMessage(e)));
  }, []);
  useServerEvents("profile", load);

  async function run(what: string, action: () => Promise<unknown>): Promise<boolean> {
    setError(null);
    setBusy(what);
    try {
      await action();
      load();
      return true;
    } catch (e) {
      setError(errorMessage(e));
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function save(id: string, fields: ProfileFields) {
    if (await run(id, () => api.updateProfile(id, fields))) setEditing(null);
  }

  function remove(profile: Profile) {
    if (window.confirm(t("profiles.deleteConfirm", { name: profile.name })))
      void run(profile.id, () => api.deleteProfile(profile.id));
  }

  return (
    <main className="library">
      <Navigation current="profiles" />
      <h1>{t("profiles.title")}</h1>
      {status &&
        (status.slicer_version ? (
          <p className="quiet">{t("profiles.slicerVersion", { version: status.slicer_version })}</p>
        ) : (
          <p className="error">{t("profiles.noSlicer")}</p>
        ))}

      <NewProfile
        busy={busy !== null}
        uploading={busy === "new"}
        onUpload={(fields, file) => run("new", () => api.uploadProfile(fields, file))}
      />
      <datalist id={MATERIALS_ID}>
        {[
          ...new Set([...uniqueMaterials(profiles ?? []), ...COMMON_MATERIALS]),
        ].map((material) => (
          <option key={material} value={material} />
        ))}
      </datalist>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {profiles?.length === 0 && <p className="quiet">{t("profiles.empty")}</p>}
      <ul className="profiles">
        {profiles?.map((profile) => (
          <li key={profile.id} className="panel">
            <h2>
              {profile.name}{" "}
              <span className="badge">
                {profile.material} · {formatNozzle(profile.nozzle_mm)}
              </span>
            </h2>
            <p className="quiet">
              {[
                t("profiles.bed", {
                  width: Math.round(profile.bed_width_mm),
                  depth: Math.round(profile.bed_depth_mm),
                }),
                profile.slicer_version &&
                  t("profiles.fromVersion", { version: profile.slicer_version }),
                t(profile.revision > 1 ? "profiles.replaced" : "profiles.uploaded", {
                  date: new Date(profile.updated).toLocaleDateString(formatLocale()),
                }),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {profile.warning && <p className="warning">{serverText(profile.warning)}</p>}
            {editing === profile.id && (
              <EditProfile
                profile={profile}
                busy={busy !== null}
                onSave={(fields) => void save(profile.id, fields)}
                onCancel={() => setEditing(null)}
              />
            )}
            <div className="row">
              <FileButton
                label={busy === profile.id ? t("profiles.working") : t("profiles.replace")}
                description={t("profiles.replaceFile", { name: profile.name })}
                disabled={busy !== null}
                onFile={(file) =>
                  void run(profile.id, () => api.replaceProfile(profile.id, file))
                }
              />
              {editing !== profile.id && (
                <button disabled={busy !== null} onClick={() => setEditing(profile.id)}>
                  {t("profiles.edit")}
                </button>
              )}
              <button disabled={busy !== null} onClick={() => remove(profile)}>
                {t("common.delete")}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
