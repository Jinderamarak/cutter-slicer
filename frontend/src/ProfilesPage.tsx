import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage, type Profile, type Status } from "./api";
import { useServerEvents } from "./events";
import { Navigation } from "./Navigation";

export function ProfilesPage() {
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
    const name = window.prompt("Name of the profile", profile.name)?.trim();
    if (name && name !== profile.name)
      void run(profile.id, () => api.updateProfile(profile.id, { name }));
  }

  function remove(profile: Profile) {
    if (
      window.confirm(
        `Delete the profile "${profile.name}" and the G-code made with it? This can't be undone.`,
      )
    )
      void run(profile.id, () => api.deleteProfile(profile.id));
  }

  return (
    <main className="library">
      <Navigation current="profiles" />
      <h1>Profiles</h1>
      {status &&
        (status.slicer_version ? (
          <p className="quiet">The server slices with PrusaSlicer {status.slicer_version}.</p>
        ) : (
          <p className="error">
            PrusaSlicer isn't available on the server, so nothing can be sliced.
          </p>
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

      {profiles?.length === 0 && <p className="quiet">No profiles yet.</p>}
      <ul className="profiles">
        {profiles?.map((profile) => (
          <li key={profile.id} className="panel">
            <h2>
              {profile.name} {profile.is_default && <span className="badge">Default</span>}
            </h2>
            <p className="quiet">
              Bed {Math.round(profile.bed_width_mm)} × {Math.round(profile.bed_depth_mm)} mm
              {profile.slicer_version && ` · from PrusaSlicer ${profile.slicer_version}`} ·{" "}
              {profile.revision > 1 ? "replaced" : "uploaded"}{" "}
              {new Date(profile.updated).toLocaleDateString()}
            </p>
            {profile.warning && <p className="warning">{profile.warning}</p>}
            <div className="row">
              {!profile.is_default && (
                <button
                  disabled={busy !== null}
                  onClick={() =>
                    void run(profile.id, () => api.updateProfile(profile.id, { is_default: true }))
                  }
                >
                  Make default
                </button>
              )}
              <FileButton
                label={busy === profile.id ? "Working…" : "Replace"}
                description={`New config for ${profile.name}`}
                disabled={busy !== null}
                onFile={(file) =>
                  void run(profile.id, () => api.replaceProfile(profile.id, file))
                }
              />
              <button disabled={busy !== null} onClick={() => rename(profile)}>
                Rename
              </button>
              <button disabled={busy !== null} onClick={() => remove(profile)}>
                Delete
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
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (file && (await onUpload(name.trim(), file))) setFile(null);
  }

  return (
    <form className="panel" onSubmit={(event) => void submit(event)}>
      <h2>New profile</h2>
      <p>
        In PrusaSlicer, select the printer, filament and print settings. Then use{" "}
        <strong>File → Export → Export Config</strong> and choose that file here.
      </p>
      {file && (
        <label>
          Name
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
            {uploading ? "Checking with a test slice…" : "Save profile"}
          </button>
        )}
        <FileButton
          label={file ? "Choose another file" : "Choose file"}
          description="PrusaSlicer config"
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
