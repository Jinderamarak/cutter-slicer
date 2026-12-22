import { useTranslation } from "react-i18next";
import type { Preview } from "../../api/client";
import { serverText } from "../../i18n/serverText";
import { formatMm } from "../../shared/format";

export function PreviewInfo({ preview, error }: { preview: Preview | null; error: string | null }) {
  const { t } = useTranslation();
  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!preview) return null;
  return (
    <>
      <p className="size">
        {t("common.sizeMm", {
          width: formatMm(preview.width_mm),
          height: formatMm(preview.height_mm),
        })}
      </p>
      {preview.warnings.map((warning) => (
        <p key={warning.text} className="warning">
          {serverText(warning)}
        </p>
      ))}
    </>
  );
}
