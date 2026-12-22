import { Circle, Line } from "react-konva";
import type { Point } from "../model/geometry";
import { COLORS, flat } from "./drawing";

interface Props {
  placed: Point[];
  /** Where the mouse is, which the line follows */
  cursor: Point | null;
  /** Whether a click would close the outline */
  nearStart: boolean;
  scale: number;
}

export function PlacedPoints({ placed, cursor, nearStart, scale }: Props) {
  return (
    <>
      <Line
        points={flat(cursor ? [...placed, cursor] : placed)}
        stroke={COLORS.open}
        strokeWidth={2.5}
        strokeScaleEnabled={false}
      />
      {placed.map(([x, y], i) => (
        <Circle
          key={i}
          x={x}
          y={y}
          radius={(i === 0 && nearStart ? 9 : 4.5) / scale}
          fill={i === 0 && nearStart ? COLORS.selected : "white"}
          stroke="#212529"
          strokeWidth={1.5}
          strokeScaleEnabled={false}
        />
      ))}
    </>
  );
}
