export type Tool = "select" | "freehand" | "points" | "connector" | "calibrate";

export interface SelectedPoint {
  outline: string;
  index: number;
}
