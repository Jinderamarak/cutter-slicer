import { useTranslation } from "react-i18next";
import type { Outline } from "../../../api/client";
import { canClose, closeOutline, selfCrossings } from "../model/geometry";
import { OutlineInfo } from "./OutlineInfo";
import { SizeInfo } from "./SizeInfo";

interface Props {
  outlines: Outline[];
  selection: string[];
  selected: Outline[];
  /** The shapes among the selected that each make a cutter */
  cutters: Outline[][];
  /** The only selected outline */
  single: Outline | undefined;
  /** Whether a point of it is selected */
  hasPoint: boolean;
  canDeletePoint: boolean;
  canJoin: boolean;
  /** The outline that was clicked last */
  clicked: string | null;
  mmPerPx: number | null;
  locked: boolean;
  onMake(): void;
  onConnect(): void;
  onSelectOnly(id: string): void;
  onReplace(outline: Outline): void;
  onJoin(): void;
  onDeletePoint(): void;
  onDelete(): void;
}

export function SelectionPanel(props: Props) {
  const { t } = useTranslation();
  const { outlines, selection, selected, cutters, single, hasPoint, canDeletePoint } = props;
  const { canJoin, clicked, mmPerPx, locked } = props;
  const { onMake, onConnect, onSelectOnly, onReplace, onJoin, onDeletePoint, onDelete } = props;
  const cutting = selected.filter((outline) => !outline.connector);
  const connected = cutting.length < selected.length;
  const combined = cutters.length === 1 && selected.length > 1;
  const usable = selected.filter((outline) => !selfCrossings(outline).length);
  const canMake = cutters.length > 0 && usable.length === selected.length;
  const closedCount = outlines.filter((outline) => outline.closed).length;
  const openCount = outlines.filter((outline) => !outline.closed && !outline.connector).length;

  return (
    <section>
      <h2>{t("editor.selection.title")}</h2>
      {selected.length === 0 && (
        <p className="hint">
          {outlines.length === 0
            ? t("editor.selection.noOutlines")
            : t("editor.selection.nothing", {
                closed: closedCount,
                open: openCount,
              })}
        </p>
      )}
      {selected.length > 1 && cutting.length > 0 && (
        <p>{t("editor.selection.count", { count: cutting.length })}</p>
      )}
      {single && <OutlineInfo outline={single} mmPerPx={mmPerPx} />}
      {combined && (
        <>
          <SizeInfo
            points={cutting.flatMap((outline) => outline.points)}
            mmPerPx={mmPerPx}
          />
          <p className="hint">{t(connected ? "editor.selection.connected" : "editor.selection.combined")}</p>
        </>
      )}
      {selected.length > 1 && usable.length < selected.length && (
        <p className="warn">{t("editor.selection.someUnusable")}</p>
      )}
      {cutters.length > 0 && (
        <button className="primary" disabled={locked || !canMake} onClick={onMake}>
          {t("editor.selection.make", { count: cutters.length })}
        </button>
      )}
      {cutters.length > 1 && (
        <>
          <button disabled={locked || !canMake} onClick={onConnect}>
            {t("editor.selection.connect")}
          </button>
          <p className="hint">{t("editor.selection.connectHint")}</p>
        </>
      )}
      {selected.length > 0 && (
        <div className="row">
          {combined && clicked && selection.includes(clicked) && (
            <button disabled={locked} onClick={() => onSelectOnly(clicked)}>
              {t("editor.selection.onlyThis")}
            </button>
          )}
          {single && !single.closed && !single.connector && (
            <button
              disabled={locked || !canClose(single)}
              onClick={() => onReplace(closeOutline(single))}
            >
              {t("editor.selection.close")}
            </button>
          )}
          {canJoin && (
            <button disabled={locked} onClick={onJoin}>
              {t("editor.selection.join")}
            </button>
          )}
          {hasPoint && (
            <button disabled={locked || !canDeletePoint} onClick={onDeletePoint}>
              {t("editor.selection.deletePoint")}
            </button>
          )}
          <button disabled={locked} onClick={onDelete}>
            {t("editor.selection.delete", { count: selected.length })}
          </button>
        </div>
      )}
    </section>
  );
}
