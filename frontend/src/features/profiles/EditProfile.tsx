import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Profile, ProfileFields as FieldValues } from "../../api/client";
import { formatLocale } from "../../i18n/i18n";
import { parseFields, type Texts } from "./fields";
import { ProfileFields } from "./ProfileFields";

interface EditProfileProps {
  profile: Profile;
  busy: boolean;
  onSave: (fields: FieldValues) => void;
  onCancel: () => void;
}

export function EditProfile({ profile, busy, onSave, onCancel }: EditProfileProps) {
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
      <ProfileFields texts={texts} onChange={setTexts} />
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
