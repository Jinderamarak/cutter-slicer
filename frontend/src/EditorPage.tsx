import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError, type Drawing, errorMessage, type Outline } from "./api";
import { EditorCanvas, type SelectedPoint, type Tool } from "./EditorCanvas";
import {
  type CalibrateBy,
  CalibrationWizard,
  lastLength,
  rememberLength,
} from "./CalibrationWizard";
import { useServerEvents } from "./events";
import {
  canClose,
  closeOutline,
  connectedShapes,
  drawnOutline,
  joinOutlines,
  newConnector,
  type Point,
  selfCrossings,
  size,
} from "./geometry";
import { change, type History, redo, startHistory, undo } from "./history";
import { formatMm, newCuttersHref } from "./links";
import { Saver, type SaveState } from "./saver";
import { serverText } from "./serverText";

/** Savers of editors that were left while still saving, so that reopening waits for them. */
const leaving = new Map<string, Promise<unknown>>();

export function EditorPage({ id }: { id: string }) {
  const { t } = useTranslation();
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    void (leaving.get(id) ?? Promise.resolve())
      .then(() => api.getDrawing(id))
      .then(
        (loaded) => !stale && setDrawing(loaded),
        (e) => !stale && setError(errorMessage(e)),
      );
    const element = new Image();
    element.onload = () => !stale && setImage(element);
    element.src = api.imageUrl(id);
    return () => {
      stale = true;
    };
  }, [id]);

  if (drawing) return <Editor initial={drawing} image={image} />;
  return (
    <main className="library">
      <a href="#/">← {t("editor.back")}</a>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : (
        <p className="quiet">{t("editor.loading")}</p>
      )}
    </main>
  );
}

const TOOLS: Exclude<Tool, "calibrate">[] = ["select", "freehand", "points", "connector"];

function Editor({ initial, image }: { initial: Drawing; image: HTMLImageElement | null }) {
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
  const cutting = selected.filter((outline) => !outline.connector);
  const connected = cutting.length < selected.length;
  const combined = cutters.length === 1 && selected.length > 1;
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

  const usable = selected.filter((outline) => !selfCrossings(outline).length);
  const canMake = cutters.length > 0 && usable.length === selected.length;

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

  const closedCount = outlines.filter((outline) => outline.closed).length;
  const openCount = outlines.filter((outline) => !outline.closed && !outline.connector).length;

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
        <ul className="legend">
          <li className="closed">{t("editor.legend.closed")}</li>
          <li className="open">{t("editor.legend.open")}</li>
          <li className="connector">{t("editor.legend.connector")}</li>
          <li className="invalid">{t("editor.legend.invalid")}</li>
        </ul>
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
            <section>
              <div className="tools main-first" role="group" aria-label={t("editor.tools")}>
                {TOOLS.map((value) => (
                  <button
                    key={value}
                    aria-pressed={tool === value}
                    disabled={locked}
                    onClick={() => chooseTool(value)}
                  >
                    {t(`editor.tool.${value}.label`)}
                  </button>
                ))}
              </div>
              <p className="hint">{t(`editor.tool.${tool}.hint`)}</p>
              {tool === "points" && placed.length > 1 && (
                <button onClick={finishPlacing}>{t("editor.finishOpen")}</button>
              )}
              <div className="row">
                <button
                  disabled={locked || !history.past.length}
                  onClick={() => update(undo(history))}
                >
                  {t("editor.undo")}
                </button>
                <button
                  disabled={locked || !history.future.length}
                  onClick={() => update(redo(history))}
                >
                  {t("editor.redo")}
                </button>
              </div>
            </section>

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
              {single && <OutlineInfo outline={single} mmPerPx={drawing.mm_per_px} />}
              {combined && (
                <>
                  <SizeInfo
                    points={cutting.flatMap((outline) => outline.points)}
                    mmPerPx={drawing.mm_per_px}
                  />
                  <p className="hint">{t(connected ? "editor.selection.connected" : "editor.selection.combined")}</p>
                </>
              )}
              {selected.length > 1 && usable.length < selected.length && (
                <p className="warn">{t("editor.selection.someUnusable")}</p>
              )}
              {cutters.length > 0 && (
                <button
                  className="primary"
                  disabled={locked || !canMake}
                  onClick={() => void makeCutters()}
                >
                  {t("editor.selection.make", { count: cutters.length })}
                </button>
              )}
              {cutters.length > 1 && (
                <>
                  <button disabled={locked || !canMake} onClick={() => void connect()}>
                    {t("editor.selection.connect")}
                  </button>
                  <p className="hint">{t("editor.selection.connectHint")}</p>
                </>
              )}
              {selected.length > 0 && (
                <div className="row">
                  {combined && clicked && selection.includes(clicked) && (
                    <button disabled={locked} onClick={() => setSelection([clicked])}>
                      {t("editor.selection.onlyThis")}
                    </button>
                  )}
                  {single && !single.closed && !single.connector && (
                    <button
                      disabled={locked || !canClose(single)}
                      onClick={() => replace(closeOutline(single))}
                    >
                      {t("editor.selection.close")}
                    </button>
                  )}
                  {canJoin && (
                    <button disabled={locked} onClick={join}>
                      {t("editor.selection.join")}
                    </button>
                  )}
                  {point && (
                    <button disabled={locked || !canDeletePoint} onClick={deletePoint}>
                      {t("editor.selection.deletePoint")}
                    </button>
                  )}
                  <button disabled={locked} onClick={deleteSelected}>
                    {t("editor.selection.delete", { count: selected.length })}
                  </button>
                </div>
              )}
            </section>
          </>
        )}

        <details className="more">
          <summary>{t("editor.more.title")}</summary>
          {drawing.mm_per_px !== null && (
            <p>
              {t(
                drawing.source === "scan" && !drawing.calibration
                  ? "editor.more.sizeScanned"
                  : "editor.more.size",
                {
                  width: formatMm(drawing.width * drawing.mm_per_px),
                  height: formatMm(drawing.height * drawing.mm_per_px),
                },
              )}
            </p>
          )}
          {!calibrating && (
            <button disabled={locked} onClick={recalibrate}>
              {t("editor.more.recalibrate")}
            </button>
          )}
          <label>
            {t("editor.more.visibility")}
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={opacity}
              onChange={(event) => setOpacity(Number(event.target.value))}
            />
          </label>
          <button disabled={locked} onClick={() => void detectAgain()}>
            {t("editor.more.detectAgain")}
          </button>
          <p className="hint">{t("editor.more.detectAgainHint")}</p>
        </details>
      </aside>
    </div>
  );
}

function SizeInfo({ points, mmPerPx }: { points: Point[]; mmPerPx: number | null }) {
  const { t } = useTranslation();
  if (mmPerPx === null) return null;
  const { width, height } = size(points);
  return (
    <p className="size">
      {t("common.sizeMm", {
        width: formatMm(width * mmPerPx),
        height: formatMm(height * mmPerPx),
      })}
    </p>
  );
}

function OutlineInfo({ outline, mmPerPx }: { outline: Outline; mmPerPx: number | null }) {
  const { t } = useTranslation();
  if (outline.connector) return <p className="hint">{t("editor.outline.connector")}</p>;
  return (
    <>
      <SizeInfo points={outline.points} mmPerPx={mmPerPx} />
      {!outline.closed ? (
        <p className="hint">{t("editor.outline.open")}</p>
      ) : selfCrossings(outline).length ? (
        <p className="warn">{t("editor.outline.crossing")}</p>
      ) : (
        <p className="hint">{t("editor.outline.closed")}</p>
      )}
    </>
  );
}

const calibrationPoints = ({ calibration }: Drawing): Point[] =>
  calibration ? [calibration.a, calibration.b] : [];

const calibrationLength = ({ calibration }: Drawing): string =>
  calibration ? String(calibration.distance_mm) : lastLength();
