import { type FormEvent, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import type { ProfileFields as FieldValues } from "../../api/client";
import { FileButton } from "./FileButton";
import { parseFields, type Texts } from "./fields";
import { ProfileFields } from "./ProfileFields";

interface NewProfileProps {
  busy: boolean;
  uploading: boolean;
  onUpload: (fields: FieldValues, file: File) => Promise<boolean>;
}

export function NewProfile({ busy, uploading, onUpload }: NewProfileProps) {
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
      {file && <ProfileFields texts={texts} onChange={setTexts} />}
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
