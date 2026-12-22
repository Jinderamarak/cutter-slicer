import type { ReactNode } from "react";
import { Trans, useTranslation } from "react-i18next";
import type { Profile } from "../../../api/client";
import { serverText } from "../../../i18n/serverText";
import { formatNozzle } from "../../../shared/format";
import type { Choice, resolveChoice } from "../../profiles/profileChoice";
import { Options } from "./Options";

interface Props {
  profiles: Profile[] | null;
  chosen: ReturnType<typeof resolveChoice> | null;
  cancel: ReactNode;
  onChoice(choice: Choice): void;
  onCalculate(profile: Profile): void;
}

export function ChooseStep({ profiles, chosen, cancel, onChoice, onCalculate }: Props) {
  const { t } = useTranslation();
  return (
    <>
      {profiles?.length === 0 && (
        <p>
          <Trans i18nKey="wizard.noProfiles" components={{ a: <a href="#/profiles" /> }} />
        </p>
      )}
      {chosen && chosen.materials.length > 0 && (
        <Options
          label={t("profiles.material")}
          options={chosen.materials.map((m) => ({ key: m, text: m }))}
          picked={chosen.material}
          onPick={(material) =>
            onChoice({ material, nozzle: chosen.nozzle, profileId: chosen.profile?.id ?? null })
          }
        />
      )}
      {chosen && chosen.nozzles.length > 0 && (
        <Options
          label={t("profiles.nozzle")}
          options={chosen.nozzles.map((n) => ({ key: n, text: formatNozzle(n) }))}
          picked={chosen.nozzle}
          onPick={(nozzle) =>
            onChoice({
              material: chosen.material,
              nozzle,
              profileId: chosen.profile?.id ?? null,
            })
          }
        />
      )}
      {chosen && chosen.matching.length > 1 && (
        <Options
          label={t("wizard.profile")}
          options={chosen.matching.map((p) => ({ key: p.id, text: p.name }))}
          picked={chosen.profile?.id ?? null}
          onPick={(profileId) =>
            onChoice({ material: chosen.material, nozzle: chosen.nozzle, profileId })
          }
        />
      )}
      {chosen?.profile?.warning && (
        <p className="warning">{serverText(chosen.profile.warning)}</p>
      )}
      <div className="row">
        {cancel}
        <button
          className="primary"
          disabled={!chosen?.profile}
          onClick={() => chosen?.profile && onCalculate(chosen.profile)}
        >
          {t("wizard.calculate")}
        </button>
      </div>
    </>
  );
}
