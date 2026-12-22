import { useTranslation } from "react-i18next";
import { MATERIALS_ID, type Texts } from "./fields";

export function ProfileFields({ texts, onChange }: { texts: Texts; onChange: (texts: Texts) => void }) {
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
