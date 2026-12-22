import { Line } from "react-konva";
import type { Point } from "../model/geometry";
import { COLORS, flat } from "./drawing";

interface Props {
  calibration: Point[];
  scale: number;
}

export function CalibrationMarks({ calibration, scale }: Props) {
  return (
    <>
      {calibration.length === 2 && (
        <Line
          points={flat(calibration)}
          stroke={COLORS.calibration}
          strokeWidth={2}
          strokeScaleEnabled={false}
        />
      )}
      {calibration.flatMap(([x, y], i) => {
        const arm = 12 / scale;
        return [
          [x - arm, y, x + arm, y],
          [x, y - arm, x, y + arm],
        ].map((points, j) => (
          <Line
            key={`${i}-${j}`}
            points={points}
            stroke={COLORS.calibration}
            strokeWidth={2}
            strokeScaleEnabled={false}
          />
        ));
      })}
    </>
  );
}
