import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api, errorMessage, type Profile, type Status } from "./api";
import { useServerEvents } from "./events";
import { formatLocale } from "./i18n";
import { Navigation } from "./Navigation";
import { serverText } from "./serverText";

export function ProfilesPage() {
  const { t } = useTranslation();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState<string | null>(null);
  // What is being done now: "new", or the id of a profile
  const [busy, setBusy] = useState<string | null>(null);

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

  function rename(profile: Profile) {
    const name = window.prompt(t("profiles.renamePrompt"), profile.name)?.trim();
    if (name && name !== profile.name)
      void run(profile.id, () => api.updateProfile(profile.id, { name }));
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
        onUpload={(name, file) => run("new", () => api.uploadProfile(name, file))}
      />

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
              {profile.is_default && <span className="badge">{t("profiles.default")}</span>}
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
            <div className="row">
              {!profile.is_default && (
                <button
                  disabled={busy !== null}
                  onClick={() =>
                    void run(profile.id, () => api.updateProfile(profile.id, { is_default: true }))
                  }
                >
                  {t("profiles.makeDefault")}
                </button>
              )}
              <FileButton
                label={busy === profile.id ? t("profiles.working") : t("profiles.replace")}
                description={t("profiles.replaceFile", { name: profile.name })}
                disabled={busy !== null}
                onFile={(file) =>
                  void run(profile.id, () => api.replaceProfile(profile.id, file))
                }
              />
              <button disabled={busy !== null} onClick={() => rename(profile)}>
                {t("common.rename")}
              </button>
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

interface NewProfileProps {
  busy: boolean;
  uploading: boolean;
  onUpload: (name: string, file: File) => Promise<boolean>;
}

function NewProfile({ busy, uploading, onUpload }: NewProfileProps) {
  const { t } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (file && (await onUpload(name.trim(), file))) setFile(null);
  }

  return (
    <form className="panel" onSubmit={(event) => void submit(event)}>
      <h2>{t("profiles.new")}</h2>
      <p>
        <Trans i18nKey="profiles.instructions" components={{ strong: <strong /> }} />
      </p>
      {file && (
        <label>
          {t("common.name")}
          <input
            className="text"
            value={name}
            maxLength={200}
            required
            autoFocus
            onChange={(event) => setName(event.target.value)}
          />
        </label>
      )}
      <div className="row">
        {file && (
          <button className="primary" disabled={busy || !name.trim()}>
            {uploading ? t("profiles.checking") : t("profiles.save")}
          </button>
        )}
        <FileButton
          label={file ? t("profiles.chooseAnother") : t("profiles.chooseFile")}
          description={t("profiles.file")}
          disabled={busy}
          onFile={(chosen) => {
            setFile(chosen);
            setName(chosen.name.replace(/\.ini$/i, "").slice(0, 200));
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
