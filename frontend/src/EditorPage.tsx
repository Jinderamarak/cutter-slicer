import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, type Drawing, errorMessage, type Outline } from "./api";
import { EditorCanvas, type SelectedPoint, type Tool } from "./EditorCanvas";
import { useServerEvents } from "./events";
import {
  canClose,
  closeOutline,
  distance,
  drawnOutline,
  joinOutlines,
  type Point,
  selfCrossings,
  size,
} from "./geometry";
import { change, type History, redo, startHistory, undo } from "./history";
import { formatMm, newCuttersHref } from "./links";
import { Saver, type SaveState } from "./saver";

const MIN_CALIBRATION_PX = 20;

/** Savers of editors that were left while still saving, so that reopening waits for them. */
const leaving = new Map<string, Promise<unknown>>();

export function EditorPage({ id }: { id: string }) {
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
      <a href="#/">← Drawings</a>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : (
        <p className="quiet">Loading…</p>
      )}
    </main>
  );
}

const TOOLS: [Tool, string, string][] = [
  ["select", "Select and edit", "Click an outline to select it, then drag its points. Drag a small dot between points to add one. Shift-click selects several; on a touch screen, just tap them."],
  ["freehand", "Draw freehand", "Hold and draw. Finish near the start to close the outline."],
  ["points", "Draw points", "Click to place points. Click the first point to close the outline, or double-click to leave it open."],
  ["calibrate", "Set size", "Mark two points whose real distance you know. Zoom in for precision."],
];

const SAVE_TEXT: Record<SaveState, string> = {
  saved: "Saved",
  saving: "Saving…",
  retrying: "Not saved. Trying again…",
  conflict: "Not saved",
};

function Editor({ initial, image }: { initial: Drawing; image: HTMLImageElement | null }) {
  const id = initial.id;
  const [drawing, setDrawing] = useState(initial);
  const [history, setHistory] = useState<History<Outline[]>>(() => startHistory(initial.outlines));
  const [selection, setSelection] = useState<string[]>([]);
  const [selectedPoint, setSelectedPoint] = useState<SelectedPoint | null>(null);
  const [tool, setTool] = useState<Tool>("select");
  const [placed, setPlaced] = useState<Point[]>([]);
  const [opacity, setOpacity] = useState(1);
  const [calibration, setCalibration] = useState<Point[]>(() => calibrationPoints(initial));
  const [distanceText, setDistanceText] = useState(() =>
    initial.calibration ? String(initial.calibration.distance_mm) : "",
  );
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
      if (!(await saver.flush())) throw new Error("Your changes aren't saved yet. Try again soon.");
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

  const selected = outlines.filter((outline) => selection.includes(outline.id));
  const single = selected.length === 1 ? selected[0] : undefined;
  const point = selectedPoint && single?.id === selectedPoint.outline ? selectedPoint : null;
  const canDeletePoint = !!point && !!single && single.points.length > (single.closed ? 3 : 2);
  const canJoin = selected.length === 2 && selected.every((outline) => !outline.closed);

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
    commit([...outlines, outline]);
    setSelection([outline.id]);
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

  const usable = selected.filter((outline) => outline.closed && !selfCrossings(outline).length);
  const canMake =
    selected.length > 0 && usable.length === selected.length && drawing.mm_per_px !== null;

  async function makeCutters() {
    setError(null);
    setStarting(true);
    // The server makes them from the saved outlines
    if (await saver.flush()) {
      window.location.hash = newCuttersHref(id, selection);
    } else {
      setError("Your changes aren't saved yet. Try again soon.");
      setStarting(false);
    }
  }

  const onKey = (event: KeyboardEvent) => {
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

  const [a, b] = calibration;
  const tooClose = !!a && !!b && distance(a, b) < MIN_CALIBRATION_PX;
  const millimetres = Number(distanceText.replace(",", "."));
  const canCalibrate = !!a && !!b && !tooClose && millimetres > 0 && Number.isFinite(millimetres);

  async function saveCalibration() {
    if (!canCalibrate || !a || !b) return;
    setError(null);
    try {
      const saved = await api.calibrate(id, { a, b, distance_mm: millimetres });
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

  return (
    <div className="editor">
      <header>
        <a href="#/">← Drawings</a>
        <h1>{drawing.name}</h1>
        <span className={saveState === "saved" ? "quiet" : "warn"} role="status">
          {SAVE_TEXT[saveState]}
        </span>
      </header>

      <div className="workspace">
        <EditorCanvas
          image={image}
          width={drawing.width}
          height={drawing.height}
          imageOpacity={opacity}
          outlines={outlines}
          selection={selection}
          selectedPoint={point}
          tool={tool}
          locked={locked}
          placed={placed}
          calibration={calibration}
          onSelect={(next, nextPoint) => {
            setSelection(next);
            setSelectedPoint(nextPoint);
          }}
          onChange={replace}
          onDrawn={addDrawn}
          onPlaced={setPlaced}
          onCalibration={setCalibration}
        />
        {detecting && (
          <p className="busy" role="status">
            Detecting lines…
          </p>
        )}
      </div>

      <aside>
        {saveState === "conflict" && (
          <div className="error" role="alert">
            <p>
              This drawing was changed or deleted somewhere else, so your latest changes can't be
              saved.
            </p>
            <button onClick={() => window.location.reload()}>Reload</button>
          </div>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {drawing.detection_state === "failed" && <p className="error">{drawing.detection_error}</p>}
        {drawing.detection_state === "done" && outlines.length === 0 && (
          <p className="hint">No lines were found. You can draw the outline over the image.</p>
        )}

        <section>
          <div className="tools" role="group" aria-label="Tools">
            {TOOLS.map(([value, label]) => (
              <button
                key={value}
                aria-pressed={tool === value}
                disabled={locked}
                onClick={() => chooseTool(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <p className="hint">{TOOLS.find(([value]) => value === tool)![2]}</p>
          {tool === "points" && placed.length > 1 && (
            <button onClick={finishPlacing}>Finish as open outline</button>
          )}
          <div className="row">
            <button
              disabled={locked || !history.past.length}
              onClick={() => update(undo(history))}
            >
              Undo
            </button>
            <button
              disabled={locked || !history.future.length}
              onClick={() => update(redo(history))}
            >
              Redo
            </button>
          </div>
        </section>

        {tool === "calibrate" ? (
          <section>
            <h2>Size</h2>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                void saveCalibration();
              }}
            >
              <label>
                Real distance between the points
                <span className="unit">
                  <input
                    inputMode="decimal"
                    value={distanceText}
                    onChange={(event) => setDistanceText(event.target.value)}
                  />
                  mm
                </span>
              </label>
              {tooClose && (
                <p className="warn">The points are too close together. Place them further apart.</p>
              )}
              <div className="row">
                <button className="primary" disabled={!canCalibrate}>
                  Set size
                </button>
                <button type="button" disabled={!a} onClick={() => setCalibration([])}>
                  Place again
                </button>
              </div>
            </form>
            <p className="hint">
              {!a
                ? "Click the first point."
                : !b
                  ? "Click the second point."
                  : "Drag a point to adjust it. The size applies to the whole drawing."}
            </p>
          </section>
        ) : (
          <section>
            <h2>Selection</h2>
            {selected.length === 0 && (
              <p className="hint">
                {outlines.length === 0
                  ? "No outlines."
                  : `Nothing selected. ${closedCount} closed, ${outlines.length - closedCount} open.`}
              </p>
            )}
            {selected.length > 1 && <p>{selected.length} outlines</p>}
            {single && <OutlineInfo outline={single} mmPerPx={drawing.mm_per_px} />}
            {selected.length > 1 && usable.length < selected.length && (
              <p className="warn">
                Only closed outlines that don't cross themselves can become cutters.
              </p>
            )}
            {selected.length > 0 && (
              <button
                className="primary"
                disabled={locked || !canMake}
                onClick={() => void makeCutters()}
              >
                {selected.length > 1 ? `Make ${selected.length} cutters` : "Make cutter"}
              </button>
            )}
            {usable.length > 0 && drawing.mm_per_px === null && (
              <p className="warn">Set the size of the drawing first.</p>
            )}
            {selected.length > 0 && (
              <div className="row">
                {single && !single.closed && (
                  <button
                    disabled={locked || !canClose(single)}
                    onClick={() => replace(closeOutline(single))}
                  >
                    Close
                  </button>
                )}
                {canJoin && (
                  <button disabled={locked} onClick={join}>
                    Join
                  </button>
                )}
                {point && (
                  <button disabled={locked || !canDeletePoint} onClick={deletePoint}>
                    Delete point
                  </button>
                )}
                <button disabled={locked} onClick={deleteSelected}>
                  {selected.length > 1 ? "Delete outlines" : "Delete outline"}
                </button>
              </div>
            )}
          </section>
        )}

        <section>
          <h2>Drawing</h2>
          <p>
            {drawing.mm_per_px === null ? (
              <span className="warn">Size not set. Use “Set size” before making a cutter.</span>
            ) : (
              <>
                Whole image: {formatMm(drawing.width * drawing.mm_per_px)} ×{" "}
                {formatMm(drawing.height * drawing.mm_per_px)} mm
                {drawing.source === "scan" && !drawing.calibration && ", as scanned"}
              </>
            )}
          </p>
          <label>
            Image visibility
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
            Detect lines again
          </button>
          <p className="hint">Keeps the outlines you have drawn or edited.</p>
        </section>

        <ul className="legend">
          <li className="closed">Closed</li>
          <li className="open">Open</li>
          <li className="invalid">Crosses itself</li>
        </ul>
      </aside>
    </div>
  );
}

function OutlineInfo({ outline, mmPerPx }: { outline: Outline; mmPerPx: number | null }) {
  const { width, height } = size(outline.points);
  return (
    <>
      {mmPerPx !== null && (
        <p className="size">
          {formatMm(width * mmPerPx)} × {formatMm(height * mmPerPx)} mm
        </p>
      )}
      {!outline.closed ? (
        <p className="warn">
          This outline is open, so it can't become a cutter. Close it to join its two ends with a
          straight line.
        </p>
      ) : selfCrossings(outline).length ? (
        <p className="warn">
          This outline crosses itself at the marked places, so it can't become a cutter. Move or
          delete points to fix it.
        </p>
      ) : (
        <p className="hint">Closed.</p>
      )}
    </>
  );
}

const calibrationPoints = ({ calibration }: Drawing): Point[] =>
  calibration ? [calibration.a, calibration.b] : [];
