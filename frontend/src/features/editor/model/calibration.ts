import type { Drawing } from "../../../api/client";
import type { Point } from "./geometry";

const STORAGE_KEY = "calibration-length";

/** How the two ends of the known length are marked. */
export type CalibrateBy = "line" | "points";

/** The length that was entered last, because people tend to use the same line again. */
function lastLength(): string {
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

export const calibrationPoints = ({ calibration }: Drawing): Point[] =>
  calibration ? [calibration.a, calibration.b] : [];

export const calibrationLength = ({ calibration }: Drawing): string =>
  calibration ? String(calibration.distance_mm) : lastLength();
