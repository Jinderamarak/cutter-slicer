import { useTranslation } from "react-i18next";
import type { Tool } from "../canvas/types";

/** Calibrating has its own panel */
type PanelTool = Exclude<Tool, "calibrate">;

const TOOLS: PanelTool[] = ["select", "freehand", "points", "connector"];

interface Props {
  tool: PanelTool;
  locked: boolean;
  /** Points placed so far with the "points" tool */
  placedCount: number;
  canUndo: boolean;
  canRedo: boolean;
  onChooseTool(tool: Tool): void;
  onFinishPlacing(): void;
  onUndo(): void;
  onRedo(): void;
}

export function ToolsPanel(props: Props) {
  const { t } = useTranslation();
  const { tool, locked, placedCount, canUndo, canRedo } = props;
  const { onChooseTool, onFinishPlacing, onUndo, onRedo } = props;
  return (
    <section>
      <div className="tools main-first" role="group" aria-label={t("editor.tools")}>
        {TOOLS.map((value) => (
          <button
            key={value}
            aria-pressed={tool === value}
            disabled={locked}
            onClick={() => onChooseTool(value)}
          >
            {t(`editor.tool.${value}.label`)}
          </button>
        ))}
      </div>
      <p className="hint">{t(`editor.tool.${tool}.hint`)}</p>
      {tool === "points" && placedCount > 1 && (
        <button onClick={onFinishPlacing}>{t("editor.finishOpen")}</button>
      )}
      <div className="row">
        <button disabled={locked || !canUndo} onClick={onUndo}>
          {t("editor.undo")}
        </button>
        <button disabled={locked || !canRedo} onClick={onRedo}>
          {t("editor.redo")}
        </button>
      </div>
    </section>
  );
}
