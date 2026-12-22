import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api, errorMessage, type Profile, type ProfileFields, type Status } from "./api";
import { useServerEvents } from "./events";
import { formatLocale } from "./i18n";
import { formatNozzle } from "./links";
import { Navigation } from "./Navigation";
import { uniqueMaterials } from "./profileChoice";
import { serverText } from "./serverText";

const COMMON_MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU"];
const MATERIALS_ID = "materials";
const MAX_NOZZLE_MM = 5;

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

/** As typed */
interface Texts {
  name: string;
  material: string;
  nozzle: string;
}

/** Null if something is missing or wrong. */
function parseFields({ name, material, nozzle }: Texts): ProfileFields | null {
  const size = Number(nozzle.trim().replace(",", "."));
  if (!name.trim() || !material.trim() || !(size > 0 && size <= MAX_NOZZLE_MM)) return null;
  return { name: name.trim(), material: material.trim(), nozzle_mm: size };
}

function Fields({ texts, onChange }: { texts: Texts; onChange: (texts: Texts) => void }) {
  const { t } = useTranslation();
  return (
    <>
      <label>
        {t("common.name")}
        <input
          className="text"
          value={texts.name}
          maxLength={200}
          required
          autoFocus
          onChange={(event) => onChange({ ...texts, name: event.target.value })}
        />
      </label>
      <label>
        {t("profiles.material")}
        <input
          className="text"
          value={texts.material}
          maxLength={50}
          required
          list={MATERIALS_ID}
          onChange={(event) => onChange({ ...texts, material: event.target.value })}
        />
      </label>
      <label>
        {t("profiles.nozzle")}
        <span className="unit">
          <input
            inputMode="decimal"
            value={texts.nozzle}
            required
            onChange={(event) => onChange({ ...texts, nozzle: event.target.value })}
          />
          mm
        </span>
      </label>
    </>
  );
}

interface EditProfileProps {
  profile: Profile;
  busy: boolean;
  onSave: (fields: ProfileFields) => void;
  onCancel: () => void;
}

function EditProfile({ profile, busy, onSave, onCancel }: EditProfileProps) {
  const { t } = useTranslation();
  const [texts, setTexts] = useState<Texts>({
    name: profile.name,
    material: profile.material,
    nozzle: profile.nozzle_mm.toLocaleString(formatLocale()),
  });
  const fields = parseFields(texts);
  return (
    <form
      className="fields"
      onSubmit={(event) => {
        event.preventDefault();
        if (fields) onSave(fields);
      }}
    >
      <Fields texts={texts} onChange={setTexts} />
      <div className="row">
        <button className="primary" disabled={busy || !fields}>
          {t("profiles.saveChanges")}
        </button>
        <button type="button" disabled={busy} onClick={onCancel}>
          {t("profiles.cancel")}
        </button>
      </div>
    </form>
  );
}

interface NewProfileProps {
  busy: boolean;
  uploading: boolean;
  onUpload: (fields: ProfileFields, file: File) => Promise<boolean>;
}

function NewProfile({ busy, uploading, onUpload }: NewProfileProps) {
  const { t } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  const [texts, setTexts] = useState<Texts>({ name: "", material: "", nozzle: "" });
  const fields = parseFields(texts);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || !fields || !(await onUpload(fields, file))) return;
    setFile(null);
    setTexts({ name: "", material: "", nozzle: "" });
  }

  return (
    <form className="panel" onSubmit={(event) => void submit(event)}>
      <h2>{t("profiles.new")}</h2>
      <p>
        <Trans i18nKey="profiles.instructions" components={{ strong: <strong /> }} />
      </p>
      {file && <Fields texts={texts} onChange={setTexts} />}
      <div className="row">
        {file && (
          <button className="primary" disabled={busy || !fields}>
            {uploading ? t("profiles.checking") : t("profiles.save")}
          </button>
        )}
        <FileButton
          label={file ? t("profiles.chooseAnother") : t("profiles.chooseFile")}
          description={t("profiles.file")}
          disabled={busy}
          onFile={(chosen) => {
            setFile(chosen);
            setTexts({ ...texts, name: chosen.name.replace(/\.ini$/i, "").slice(0, 200) });
          }}
        />
      </div>
    </form>
  );
}

interface FileButtonProps {
  label: string;
  description: string;
  disabled: boolean;
  onFile: (file: File) => void;
}

function FileButton({ label, description, disabled, onFile }: FileButtonProps) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" disabled={disabled} onClick={() => input.current?.click()}>
        {label}
      </button>
      <input
        ref={input}
        type="file"
        accept=".ini"
        aria-label={description}
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onFile(file);
          event.target.value = "";
        }}
      />
    </>
  );
}
