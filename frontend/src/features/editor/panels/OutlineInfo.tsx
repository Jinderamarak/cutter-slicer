import { useTranslation } from "react-i18next";
import type { Outline } from "../../../api/client";
import { selfCrossings } from "../model/geometry";
import { SizeInfo } from "./SizeInfo";

export function OutlineInfo({ outline, mmPerPx }: { outline: Outline; mmPerPx: number | null }) {
  const { t } = useTranslation();
  if (outline.connector) return <p className="hint">{t("editor.outline.connector")}</p>;
  return (
    <>
      <SizeInfo points={outline.points} mmPerPx={mmPerPx} />
      {!outline.closed ? (
        <p className="hint">{t("editor.outline.open")}</p>
      ) : selfCrossings(outline).length ? (
        <p className="warn">{t("editor.outline.crossing")}</p>
      ) : (
        <p className="hint">{t("editor.outline.closed")}</p>
      )}
    </>
  );
}
