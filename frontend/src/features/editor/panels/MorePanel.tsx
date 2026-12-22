import { useTranslation } from "react-i18next";
import type { Drawing } from "../../../api/client";
import { formatMm } from "../../../shared/format";

interface Props {
  drawing: Drawing;
  calibrating: boolean;
  locked: boolean;
  /** Of the image under the outlines */
  opacity: number;
  onOpacity(opacity: number): void;
  onRecalibrate(): void;
  onDetectAgain(): void;
}

export function MorePanel(props: Props) {
  const { t } = useTranslation();
  const { drawing, calibrating, locked, opacity, onOpacity, onRecalibrate, onDetectAgain } = props;
  return (
    <details className="more">
      <summary>{t("editor.more.title")}</summary>
      {drawing.mm_per_px !== null && (
        <p>
          {t(
            drawing.source === "scan" && !drawing.calibration
              ? "editor.more.sizeScanned"
              : "editor.more.size",
            {
              width: formatMm(drawing.width * drawing.mm_per_px),
              height: formatMm(drawing.height * drawing.mm_per_px),
            },
          )}
        </p>
      )}
      {!calibrating && (
        <button disabled={locked} onClick={onRecalibrate}>
          {t("editor.more.recalibrate")}
        </button>
      )}
      <label>
        {t("editor.more.visibility")}
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={opacity}
          onChange={(event) => onOpacity(Number(event.target.value))}
        />
      </label>
      <button disabled={locked} onClick={onDetectAgain}>
        {t("editor.more.detectAgain")}
      </button>
      <p className="hint">{t("editor.more.detectAgainHint")}</p>
    </details>
  );
}
