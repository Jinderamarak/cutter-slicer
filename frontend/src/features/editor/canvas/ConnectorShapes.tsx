import { Line } from "react-konva";
import type { Outline } from "../../../api/client";
import { COLORS, flat } from "./drawing";

interface Props {
  connectors: Outline[];
  selection: string[];
}

/** The wide lines under connectors, which show where they are */
export function ConnectorShapes({ connectors, selection }: Props) {
  return (
    <>
      {connectors.map((outline) => (
        <Line
          key={outline.id}
          points={flat(outline.points)}
          stroke={selection.includes(outline.id) ? COLORS.selected : COLORS.connector}
          strokeWidth={12}
          opacity={selection.includes(outline.id) ? 0.9 : 0.4}
          strokeScaleEnabled={false}
          lineJoin="round"
          lineCap="round"
        />
      ))}
    </>
  );
}
