import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError, type Drawing, errorMessage, type Outline } from "../../api/client";
import { useServerEvents } from "../../api/events";
import { serverText } from "../../i18n/serverText";
import { newCuttersHref } from "../../shared/links";
import { EditorCanvas } from "./canvas/EditorCanvas";
import type { SelectedPoint, Tool } from "./canvas/types";
import {
  type CalibrateBy,
  calibrationLength,
  calibrationPoints,
  rememberLength,
} from "./model/calibration";
import {
  connectedShapes,
  drawnOutline,
  joinOutlines,
  newConnector,
  type Point,
} from "./model/geometry";
import { change, type History, redo, startHistory, undo } from "./model/history";
import { Saver, type SaveState } from "./model/saver";
import { CalibrationWizard } from "./panels/CalibrationWizard";
import { Legend } from "./panels/Legend";
import { MorePanel } from "./panels/MorePanel";
import { SelectionPanel } from "./panels/SelectionPanel";
import { ToolsPanel } from "./panels/ToolsPanel";

interface Props {
  initial: Drawing;
  image: HTMLImageElement | null;
  /** Savers of editors that were left while still saving */
  leaving: Map<string, Promise<unknown>>;
}

export function Editor({ initial, image, leaving }: Props) {
  const { t } = useTranslation();
  const id = initial.id;
  const [drawing, setDrawing] = useState(initial);
  const [history, setHistory] = useState<History<Outline[]>>(() => startHistory(initial.outlines));
  const [selection, setSelection] = useState<string[]>([]);
  const [clicked, setClicked] = useState<string | null>(null);
  const [selectedPoint, setSelectedPoint] = useState<SelectedPoint | null>(null);
  const [tool, setTool] = useState<Tool>(initial.mm_per_px === null ? "calibrate" : "select");
  const [placed, setPlaced] = useState<Point[]>([]);
  const [opacity, setOpacity] = useState(1);
  const [calibration, setCalibration] = useState<Point[]>(() => calibrationPoints(initial));
  const [chosenBy, setChosenBy] = useState<CalibrateBy | null>(null);
  const [length, setLength] = useState(() => calibrationLength(initial));
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const [saver] = useState(() => new Saver(id, initial.outlines_version));
  const [saveState, setSaveState] = useState<SaveState>("saved");
  useEffect(() => {
    saver.onState = setSaveState;
    return () => {
      saver.onState = () => {};
      const saving = saver.flush();
      leaving.set(id, saving);
      void saving.finally(() => leaving.get(id) === saving && leaving.delete(id));
    };
  }, [id, saver]);
  useEffect(() => {
    if (saveState === "saved") return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [saveState]);

  const outlines = history.present;
  const shapes = useMemo(
    () => connectedShapes(outlines, drawing.join_distance),
    [outlines, drawing.join_distance],
  );
  const detecting = drawing.detection_state === "running";
  const locked = detecting || starting || saveState === "conflict";

  function update(next: History<Outline[]>) {
    if (locked || next === history) return;
    setHistory(next);
    setSelectedPoint(null);
    setSelection((current) => current.filter((s) => next.present.some((o) => o.id === s)));
    saver.save(next.present);
  }
  const commit = (next: Outline[]) => update(change(history, next));
  const replace = (outline: Outline) =>
    commit(outlines.map((o) => (o.id === outline.id ? outline : o)));

  // --- Detection ---

  const detectingRef = useRef(detecting);
  detectingRef.current = detecting;
  const checkDetection = useCallback(async () => {
    if (!detectingRef.current) return;
    try {
      const loaded = await api.getDrawing(id);
      if (loaded.detection_state === "running" || !detectingRef.current) return;
      detectingRef.current = false;
      saver.reset(loaded.outlines_version);
      setDrawing(loaded);
      // As one step, so that detecting again can be undone
      setHistory((current) =>
        current.present.length || current.past.length
          ? change(current, loaded.outlines)
          : startHistory(loaded.outlines),
      );
      setSelection([]);
      setSelectedPoint(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setError(e.message);
      // Otherwise the event stream reconnects and this runs again
    }
  }, [id, saver]);
  useServerEvents("drawing", (changed) => {
    if (changed === null || changed === id) void checkDetection();
  });

  async function detectAgain() {
    setError(null);
    setStarting(true);
    try {
      if (!(await saver.flush())) throw new Error(t("editor.notSavedYet"));
      const started = await api.detect(id);
      detectingRef.current = true;
      setDrawing(started);
      void checkDetection();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setStarting(false);
    }
  }

  // --- Actions ---

  const selected = useMemo(
    () => outlines.filter((outline) => selection.includes(outline.id)),
    [outlines, selection],
  );
  // Only from what is selected, so that a line can be left out
  const selectedShapes = useMemo(
    () => connectedShapes(selected, drawing.join_distance),
    [selected, drawing.join_distance],
  );
  // Connectors alone don't make a cutter
  const cutters = selectedShapes.filter((shape) => shape.some((outline) => !outline.connector));
  const single = selected.length === 1 ? selected[0] : undefined;
  const point = selectedPoint && single?.id === selectedPoint.outline ? selectedPoint : null;
  const canDeletePoint = !!point && !!single && single.points.length > (single.closed ? 3 : 2);
  const canJoin = selected.length === 2 && selected.every((outline) => !outline.closed && !outline.connector);

  function deletePoint() {
    if (!canDeletePoint || !single || !point) return;
    replace({ ...single, points: single.points.toSpliced(point.index, 1), edited: true });
  }
  function deleteSelected() {
    if (selected.length) commit(outlines.filter((outline) => !selection.includes(outline.id)));
  }
  function join() {
    const [a, b] = selected;
    if (!canJoin || !a || !b) return;
    commit(outlines.filter((o) => o.id !== b.id).map((o) => (o.id === a.id ? joinOutlines(a, b) : o)));
    setSelection([a.id]);
  }
  function addDrawn(outline: Outline) {
    const next = [...outlines, outline];
    commit(next);
    // With what a connector connects, since that is what becomes the cutter
    const shape =
      outline.connector &&
      connectedShapes(next, drawing.join_distance).find((shape) => shape.includes(outline));
    setSelection(shape ? shape.map(({ id }) => id) : [outline.id]);
  }
  function finishPlacing() {
    const outline = drawnOutline(placed, 0.01);
    setPlaced([]);
    if (outline) addDrawn(outline);
  }
  function chooseTool(next: Tool) {
    if (tool === "points" && placed.length) finishPlacing();
    setTool(next);
  }

  async function connect() {
    setError(null);
    setStarting(true);
    try {
      // The server suggests them for the saved outlines
      if (!(await saver.flush())) throw new Error(t("editor.notSavedYet"));
      const { connectors } = await api.suggestConnectors(id, selection);
      const added = connectors.map(([a, b]) => newConnector(a, b));
      if (added.length) commit([...outlines, ...added]);
      setSelection([...selection, ...added.map((connector) => connector.id)]);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setStarting(false);
    }
  }

  async function makeCutters() {
    setError(null);
    setStarting(true);
    // The server makes them from the saved outlines
    if (await saver.flush()) {
      window.location.hash = newCuttersHref(
        id,
        cutters.map((shape) => shape.map((outline) => outline.id)),
      );
    } else {
      setError(t("editor.notSavedYet"));
      setStarting(false);
    }
  }

  const onKey = (event: KeyboardEvent) => {
    if (calibrating) {
      // Nothing here may change the outlines, which can't be edited meanwhile
      if (event.key !== "Escape") return;
      if (drawing.mm_per_px === null) setCalibration([]);
      else cancelCalibration();
      return;
    }
    if ((event.target as HTMLElement).closest("input")) return;
    const key = event.key.toLowerCase();
    if ((event.ctrlKey || event.metaKey) && (key === "z" || key === "y")) {
      event.preventDefault();
      if (key === "z" && !event.shiftKey && placed.length) setPlaced(placed.slice(0, -1));
      else update(key === "y" || event.shiftKey ? redo(history) : undo(history));
    } else if (key === "delete" || key === "backspace") {
      event.preventDefault();
      if (point) deletePoint();
      else deleteSelected();
    } else if (key === "enter" && placed.length) {
      event.preventDefault();
      finishPlacing();
    } else if (key === "escape") {
      if (placed.length) setPlaced([]);
      else if (tool !== "select") chooseTool("select");
      else {
        setSelection([]);
        setSelectedPoint(null);
      }
    }
  };
  const latestKey = useRef(onKey);
  latestKey.current = onKey;
  useEffect(() => {
    const listener = (event: KeyboardEvent) => latestKey.current(event);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);

  // --- Calibration ---

  const calibrating = tool === "calibrate";
  const calibrateBy = chosenBy ?? (detecting || outlines.length ? "line" : "points");

  function recalibrate() {
    chooseTool("calibrate");
    setSelection([]);
    setSelectedPoint(null);
    setChosenBy(null);
    setCalibration(calibrationPoints(drawing));
    setLength(calibrationLength(drawing));
  }
  function cancelCalibration() {
    setCalibration(calibrationPoints(drawing));
    setTool("select");
  }

  async function saveCalibration(a: Point, b: Point, millimetres: number) {
    setError(null);
    try {
      const saved = await api.calibrate(id, { a, b, distance_mm: millimetres });
      rememberLength(millimetres);
      setDrawing((current) => ({
        ...current,
        mm_per_px: saved.mm_per_px,
        calibration: saved.calibration,
      }));
      setTool("select");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <div className="editor">
      <header>
        <a href="#/">← {t("editor.back")}</a>
        <h1>{drawing.name}</h1>
        <span className={saveState === "saved" ? "quiet" : "warn"} role="status">
          {t(`editor.save.${saveState}`)}
        </span>
      </header>

      <div className="workspace">
        <EditorCanvas
          image={image}
          width={drawing.width}
          height={drawing.height}
          imageOpacity={opacity}
          outlines={outlines}
          shapes={shapes}
          selection={selection}
          selectedPoint={point}
          tool={tool}
          locked={locked}
          placed={placed}
          calibration={calibration}
          calibrateBy={calibrateBy}
          onSelect={(next, nextPoint, nextClicked) => {
            setSelection(next);
            setClicked(nextClicked ?? null);
            setSelectedPoint(nextPoint);
          }}
          onChange={replace}
          onDrawn={addDrawn}
          onPlaced={setPlaced}
          onCalibration={setCalibration}
        />
        {detecting && (
          <p className="busy" role="status">
            {t("editor.detecting")}
          </p>
        )}
        <Legend />
      </div>

      <aside>
        {saveState === "conflict" && (
          <div className="error" role="alert">
            <p>{t("editor.conflict")}</p>
            <button onClick={() => window.location.reload()}>{t("editor.reload")}</button>
          </div>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {drawing.detection_state === "failed" && drawing.detection_error && (
          <p className="error">{serverText(drawing.detection_error)}</p>
        )}
        {drawing.detection_state === "done" && outlines.length === 0 && (
          <p className="hint">
            {t(calibrating ? "editor.calibration.noLines" : "editor.noLines")}
          </p>
        )}

        {calibrating ? (
          <CalibrationWizard
            points={calibration}
            by={calibrateBy}
            length={length}
            hasLines={outlines.length > 0}
            detecting={detecting}
            locked={locked}
            onBy={setChosenBy}
            onLength={setLength}
            onClear={() => setCalibration([])}
            onSubmit={(a, b, millimetres) => void saveCalibration(a, b, millimetres)}
            onCancel={drawing.mm_per_px === null ? undefined : cancelCalibration}
          />
        ) : (
          <>
            <ToolsPanel
              tool={tool}
              locked={locked}
              placedCount={placed.length}
              canUndo={history.past.length > 0}
              canRedo={history.future.length > 0}
              onChooseTool={chooseTool}
              onFinishPlacing={finishPlacing}
              onUndo={() => update(undo(history))}
              onRedo={() => update(redo(history))}
            />
            <SelectionPanel
              outlines={outlines}
              selection={selection}
              selected={selected}
              cutters={cutters}
              single={single}
              hasPoint={!!point}
              canDeletePoint={canDeletePoint}
              canJoin={canJoin}
              clicked={clicked}
              mmPerPx={drawing.mm_per_px}
              locked={locked}
              onMake={() => void makeCutters()}
              onConnect={() => void connect()}
              onSelectOnly={(only) => setSelection([only])}
              onReplace={replace}
              onJoin={join}
              onDeletePoint={deletePoint}
              onDelete={deleteSelected}
            />
          </>
        )}

        <MorePanel
          drawing={drawing}
          calibrating={calibrating}
          locked={locked}
          opacity={opacity}
          onOpacity={setOpacity}
          onRecalibrate={recalibrate}
          onDetectAgain={() => void detectAgain()}
        />
      </aside>
    </div>
  );
}
