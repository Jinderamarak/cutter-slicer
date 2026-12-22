import { Circle, Line } from "react-konva";
import type { Outline } from "../../../api/client";
import { selfCrossings } from "../model/geometry";
import { COLORS, flat } from "./drawing";

interface Props {
  outline: Outline;
  selected: boolean;
  scale: number;
}

/** A connector's thin middle line, or an outline with its selection and crossings */
export function OutlineShape({ outline, selected, scale }: Props) {
  if (outline.connector)
    return (
      <Line
        key={`${outline.id}-middle`}
        points={flat(outline.points)}
        stroke={COLORS.connector}
        strokeWidth={2}
        strokeScaleEnabled={false}
        lineJoin="round"
      />
    );
  const crossings = selfCrossings(outline);
  const color = crossings.length ? COLORS.invalid : outline.closed ? COLORS.closed : COLORS.open;
  const points = flat(outline.points);
  return (
    <>
      {selected && (
        <Line
          key={`${outline.id}-selected`}
          points={points}
          closed={outline.closed}
          stroke={COLORS.selected}
          strokeWidth={9}
          strokeScaleEnabled={false}
          lineJoin="round"
          lineCap="round"
        />
      )}
      <Line
        key={outline.id}
        points={points}
        closed={outline.closed}
        stroke={color}
        strokeWidth={2.5}
        strokeScaleEnabled={false}
        dash={outline.closed ? undefined : [9, 5]}
        lineJoin="round"
      />
      {crossings.map(([x, y], i) => (
        <Circle
          key={`${outline.id}-crossing-${i}`}
          x={x}
          y={y}
          radius={11 / scale}
          stroke={COLORS.invalid}
          strokeWidth={3}
          strokeScaleEnabled={false}
        />
      ))}
    </>
  );
}
