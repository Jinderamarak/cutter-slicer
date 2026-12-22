import { useTranslation } from "react-i18next";
import type { Profile, Slice } from "../../../api/client";
import { formatDuration, formatNozzle, formatNumber } from "../../../shared/format";

export function Summary({ profile, slice }: { profile: Profile; slice: Slice | null }) {
  const { t } = useTranslation();
  const rows: [string, string][] = [
    [t("profiles.material"), profile.material],
    [t("profiles.nozzle"), formatNozzle(profile.nozzle_mm)],
    [t("wizard.profile"), profile.name],
  ];
  if (slice) {
    const { print_seconds: seconds, filament_g: grams, filament_mm: length } = slice;
    const unknown = t("wizard.unknown");
    rows.push(
      [t("wizard.time"), seconds === null ? unknown : formatDuration(seconds)],
      [
        t("wizard.weight"),
        grams === null ? unknown : t("wizard.grams", { value: formatNumber(grams, 1) }),
      ],
      [
        t("wizard.length"),
        length === null ? unknown : t("wizard.metres", { value: formatNumber(length / 1000, 2) }),
      ],
    );
  }
  return (
    <dl>
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
