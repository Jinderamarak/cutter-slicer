import { Circle } from "react-konva";
import type { Outline } from "../../../api/client";
import type { Point } from "../model/geometry";
import { COLORS } from "./drawing";
import type { SelectedPoint } from "./types";

interface Props {
  /** The outline being edited */
  outline: Outline;
  /** Where a point can be added */
  middles: { before: number; point: Point }[];
  selectedPoint: SelectedPoint | null;
  scale: number;
}

export function PointHandles({ outline, middles, selectedPoint, scale }: Props) {
  return (
    <>
      {middles.map(({ before, point: [x, y] }) => (
        <Circle
          key={`middle-${before}`}
          x={x}
          y={y}
          radius={3 / scale}
          fill="white"
          stroke="#868e96"
          strokeWidth={1}
          strokeScaleEnabled={false}
        />
      ))}
      {outline.points.map(([x, y], i) => {
        const active = selectedPoint?.outline === outline.id && selectedPoint.index === i;
        return (
          <Circle
            key={i}
            x={x}
            y={y}
            radius={(active ? 6 : 4.5) / scale}
            fill={active ? COLORS.selected : "white"}
            stroke="#212529"
            strokeWidth={1.5}
            strokeScaleEnabled={false}
          />
        );
      })}
    </>
  );
}
