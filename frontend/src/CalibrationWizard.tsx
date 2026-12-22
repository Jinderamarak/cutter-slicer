import { useTranslation } from "react-i18next";
import { distance, type Point } from "./geometry";

const MIN_CALIBRATION_PX = 20;
const STORAGE_KEY = "calibration-length";

/** How the two ends of the known length are marked. */
export type CalibrateBy = "line" | "points";

/** The length that was entered last, because people tend to use the same line again. */
export function lastLength(): string {
  try {
    return window.localStorage.getItem(STORAGE_KEY) ?? "";
  } catch {
    return ""; // storage is blocked
  }
}

export function rememberLength(millimetres: number) {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(millimetres));
  } catch {
    // Then it just isn't filled in next time
  }
}

interface Props {
  points: Point[];
  by: CalibrateBy;
  length: string;
  /** Whether there is any line to pick */
  hasLines: boolean;
  /** Lines are being detected */
  detecting: boolean;
  locked: boolean;
  onBy(by: CalibrateBy): void;
  onLength(length: string): void;
  onClear(): void;
  onSubmit(a: Point, b: Point, millimetres: number): void;
  /** Missing when the drawing has no size yet, because then it needs one */
  onCancel?: () => void;
}

export function CalibrationWizard(props: Props) {
  const { t } = useTranslation();
  const { by, locked } = props;
  const [a, b] = props.points;
  const tooClose = !!a && !!b && distance(a, b) < MIN_CALIBRATION_PX;
  const millimetres = Number(props.length.replace(",", "."));
  const marked = !!a && !!b && !tooClose;
  const ready = !locked && marked && millimetres > 0 && Number.isFinite(millimetres);

  return (
    <section>
      <h2>{t(props.onCancel ? "editor.calibration.again" : "editor.calibration.title")}</h2>
      <p className="hint">{t("editor.calibration.intro")}</p>
      {props.detecting ? (
        <p>{t("editor.calibration.detecting")}</p>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (ready) props.onSubmit(a!, b!, millimetres);
          }}
        >
          <h3>{t("editor.calibration.mark")}</h3>
          <div className="tools" role="group" aria-label={t("editor.calibration.mark")}>
            {(["line", "points"] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={by === value}
                disabled={locked || (value === "line" && !props.hasLines)}
                onClick={() => props.onBy(value)}
              >
                {t(`editor.calibration.by.${value}`)}
              </button>
            ))}
          </div>
          <p className="hint" role="status">
            {a && b
              ? t("editor.calibration.adjust")
              : by === "line"
                ? t("editor.calibration.pickLine")
                : t(a ? "editor.calibration.second" : "editor.calibration.first")}
          </p>
          {tooClose && <p className="warn">{t("editor.calibration.tooClose")}</p>}
          <button type="button" disabled={locked || !a} onClick={props.onClear}>
            {t("editor.calibration.markAgain")}
          </button>

          <h3>{t("editor.calibration.enter")}</h3>
          <label>
            {t("editor.calibration.distance")}
            <span className="unit">
              <input
                inputMode="decimal"
                value={props.length}
                onChange={(event) => props.onLength(event.target.value)}
              />
              mm
            </span>
          </label>
          <div className="row">
            <button className="primary" disabled={!ready}>
              {t("editor.calibration.submit")}
            </button>
            {props.onCancel && (
              <button type="button" onClick={props.onCancel}>
                {t("editor.calibration.cancel")}
              </button>
            )}
          </div>
        </form>
      )}
    </section>
  );
}
