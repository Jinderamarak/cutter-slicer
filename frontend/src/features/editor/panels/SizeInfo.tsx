import { useTranslation } from "react-i18next";
import { formatMm } from "../../../shared/format";
import { type Point, size } from "../model/geometry";

export function SizeInfo({ points, mmPerPx }: { points: Point[]; mmPerPx: number | null }) {
  const { t } = useTranslation();
  if (mmPerPx === null) return null;
  const { width, height } = size(points);
  return (
    <p className="size">
      {t("common.sizeMm", {
        width: formatMm(width * mmPerPx),
        height: formatMm(height * mmPerPx),
      })}
    </p>
  );
}
