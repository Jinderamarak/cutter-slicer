import type Konva from "konva";
import {
  type PointerEvent as ReactPointerEvent,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { Circle, Image as KonvaImage, Layer, Line, Rect, Stage } from "react-konva";
import { useTranslation } from "react-i18next";
import type { Outline } from "./api";
import type { CalibrateBy } from "./CalibrationWizard";
import {
  distance,
  distanceToOutline,
  drawnOutline,
  farthestPoints,
  nearestPoint,
  newConnector,
  type Point,
  segments,
  selfCrossings,
  simplify,
  snapToLines,
} from "./geometry";

export type Tool = "select" | "freehand" | "points" | "connector" | "calibrate";

export interface SelectedPoint {
  outline: string;
  index: number;
}

interface Props {
  image: HTMLImageElement | null;
  width: number;
  height: number;
  /** 0 hides the image */
  imageOpacity: number;
  outlines: Outline[];
  /** The outlines in groups that touch, which a click selects together */
  shapes: Outline[][];
  selection: string[];
  selectedPoint: SelectedPoint | null;
  tool: Tool;
  locked: boolean;
  /** Points placed so far with the "points" tool */
  placed: Point[];
  calibration: Point[];
  /** Whether a click with the "calibrate" tool picks a line or places a point */
  calibrateBy: CalibrateBy;
  /** With the outline that was clicked, if there is one */
  onSelect(selection: string[], point: SelectedPoint | null, clicked?: string): void;
  onChange(outline: Outline): void;
  onDrawn(outline: Outline): void;
  onPlaced(points: Point[]): void;
  onCalibration(points: Point[]): void;
}

const COLORS = {
  closed: "#1d5fd1",
  open: "#d9480f",
  invalid: "#c2185b",
  connector: "#7048e8",
  selected: "#ffd43b",
  calibration: "#0b7a4b",
};

interface View {
  scale: number;
  x: number;
  y: number;
}

type Gesture =
  | { kind: "pan"; from: Point; view: View; moved: boolean; click: Point | null }
  | { kind: "pinch"; view: View; center: Point; spread: number }
  | { kind: "move"; outline: Outline; index: number; from: Point; moved: boolean; added: boolean }
  | { kind: "freehand"; points: Point[] }
  | { kind: "connector"; from: Point }
  | { kind: "calibration"; index: number };

const flat = (points: Point[]) => points.flat();
const middle = (a: Point, b: Point): Point => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];

// Sizes in screen pixels
const HIT = { mouse: 9, touch: 20 };
const CLICK_SLACK = 4;
const MIN_SEGMENT_FOR_ADDING = 28;

export function EditorCanvas(props: Props) {
  const { t } = useTranslation();
  const { width, height, outlines, selection, tool, locked } = props;
  const container = useRef<HTMLDivElement>(null);
  const stage = useRef<Konva.Stage>(null);
  const [area, setArea] = useState({ width: 0, height: 0 });
  const [view, setView] = useState<View | null>(null);
  const [draft, setDraft] = useState<Outline | null>(null);
  const [stroke, setStroke] = useState<Point[]>([]);
  const [connector, setConnector] = useState<Outline | null>(null);
  const [cursor, setCursor] = useState<Point | null>(null);
  const [spaceHeld, setSpaceHeld] = useState(false);
  const pointers = useRef(new Map<number, Point>());
  const gesture = useRef<Gesture | null>(null);

  const fitView = useCallback(
    (size: { width: number; height: number }): View => {
      const scale = 0.94 * Math.min(size.width / width, size.height / height);
      return {
        scale,
        x: (size.width - width * scale) / 2,
        y: (size.height - height * scale) / 2,
      };
    },
    [width, height],
  );

  useLayoutEffect(() => {
    const element = container.current!;
    const measure = () => {
      const size = { width: element.clientWidth, height: element.clientHeight };
      if (!size.width || !size.height) return;
      setArea(size);
      setView((current) => current ?? fitView(size));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [fitView]);

  const zoom = useCallback(
    (factor: number, at: Point) => {
      setView((current) => {
        if (!current) return current;
        const fit = fitView(area).scale;
        const scale = Math.min(Math.max(current.scale * factor, fit / 3), Math.max(fit * 60, 20));
        const ratio = scale / current.scale;
        return {
          scale,
          x: at[0] - (at[0] - current.x) * ratio,
          y: at[1] - (at[1] - current.y) * ratio,
        };
      });
    },
    [area, fitView],
  );

  // React's own wheel listener can't stop the page from scrolling or zooming
  useEffect(() => {
    const element = container.current!;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const box = element.getBoundingClientRect();
      const delta = event.deltaMode === 1 ? event.deltaY * 30 : event.deltaY;
      const speed = event.ctrlKey ? 0.01 : 0.0015;
      zoom(Math.exp(-delta * speed), [event.clientX - box.left, event.clientY - box.top]);
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [zoom]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.code !== "Space") return;
      const target = event.target as HTMLElement;
      if (target.closest("button, input, a, label")) return;
      event.preventDefault();
      setSpaceHeld(event.type === "keydown");
    };
    const release = () => setSpaceHeld(false);
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKey);
    window.addEventListener("blur", release);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKey);
      window.removeEventListener("blur", release);
    };
  }, []);

  const scale = view?.scale ?? 1;
  const onScreen = (event: ReactPointerEvent): Point => {
    const box = container.current!.getBoundingClientRect();
    return [event.clientX - box.left, event.clientY - box.top];
  };
  const toImage = ([x, y]: Point): Point => [
    (x - (view?.x ?? 0)) / scale,
    (y - (view?.y ?? 0)) / scale,
  ];
  const reach = (event: ReactPointerEvent) =>
    (event.pointerType === "mouse" ? HIT.mouse : HIT.touch) / scale;

  const snapped = (event: ReactPointerEvent) =>
    snapToLines(toImage(onScreen(event)), outlines, reach(event) * 1.5);
  /** Where a dragged point goes: the ends of a connector hold on to lines */
  const dragged = (event: ReactPointerEvent, outline: Outline, index: number) =>
    outline.connector && (index === 0 || index === outline.points.length - 1)
      ? snapped(event)
      : toImage(onScreen(event));

  const single =
    selection.length === 1 ? outlines.find((outline) => outline.id === selection[0]) : undefined;
  const editing = tool === "select" && !locked ? single : undefined;

  /** Middles of segments that are long enough on screen, where a point can be added */
  const middles = (outline: Outline) =>
    segments(outline)
      .filter(
        ([i, j]) =>
          distance(outline.points[i]!, outline.points[j]!) * scale > MIN_SEGMENT_FOR_ADDING,
      )
      .map(([i, j]) => ({
        before: i,
        point: middle(outline.points[i]!, outline.points[j]!),
      }));

  function startPinch() {
    const [a, b] = [...pointers.current.values()];
    if (!view || !a || !b) return;
    gesture.current = {
      kind: "pinch",
      view,
      center: middle(a, b),
      spread: Math.max(distance(a, b), 1),
    };
  }

  function onPointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if (!view || (event.pointerType === "mouse" && event.button > 1)) return;
    event.preventDefault(); // no text selection, no autoscroll with the middle button
    (document.activeElement as HTMLElement | null)?.blur();
    event.currentTarget.setPointerCapture(event.pointerId);
    const screen = onScreen(event);
    pointers.current.set(event.pointerId, screen);

    if (pointers.current.size === 2) {
      // A second finger means zooming, so drop whatever the first one began
      setDraft(null);
      setStroke([]);
      setConnector(null);
      startPinch();
      return;
    }
    if (pointers.current.size > 2) return;

    const pan = (click: boolean): Gesture => ({
      kind: "pan",
      from: screen,
      view,
      moved: false,
      click: click ? screen : null,
    });
    if (event.button === 1 || spaceHeld || locked) {
      gesture.current = pan(false);
      return;
    }

    const at = toImage(screen);
    if (tool === "freehand") {
      gesture.current = { kind: "freehand", points: [at] };
      setStroke([at]);
      return;
    }
    if (tool === "connector") {
      gesture.current = { kind: "connector", from: snapped(event) };
      return;
    }
    if (tool === "calibrate") {
      const index = nearestPoint(at, props.calibration, reach(event) * 1.5);
      gesture.current = index === null ? pan(true) : { kind: "calibration", index };
      return;
    }
    if (editing) {
      const index = nearestPoint(at, editing.points, reach(event));
      if (index !== null) {
        gesture.current = {
          kind: "move",
          outline: editing,
          index,
          from: screen,
          moved: false,
          added: false,
        };
        props.onSelect(selection, { outline: editing.id, index });
        return;
      }
      const options = middles(editing);
      const chosen = nearestPoint(
        at,
        options.map((option) => option.point),
        reach(event),
      );
      if (chosen !== null) {
        const { before, point } = options[chosen]!;
        const outline = {
          ...editing,
          points: editing.points.toSpliced(before + 1, 0, point),
          edited: true,
        };
        gesture.current = {
          kind: "move",
          outline,
          index: before + 1,
          from: screen,
          moved: false,
          added: true,
        };
        setDraft(outline);
        return;
      }
    }
    gesture.current = pan(true);
  }

  function onPointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    const screen = onScreen(event);
    if (tool === "points") setCursor(toImage(screen));
    if (!pointers.current.has(event.pointerId)) return;
    pointers.current.set(event.pointerId, screen);

    const current = gesture.current;
    switch (current?.kind) {
      case "pinch": {
        const [a, b] = [...pointers.current.values()];
        if (!a || !b) return;
        const center = middle(a, b);
        const fit = fitView(area).scale;
        const wanted = (current.view.scale * distance(a, b)) / current.spread;
        const next = Math.min(Math.max(wanted, fit / 3), Math.max(fit * 60, 20));
        const ratio = next / current.view.scale;
        setView({
          scale: next,
          x: center[0] - (current.center[0] - current.view.x) * ratio,
          y: center[1] - (current.center[1] - current.view.y) * ratio,
        });
        return;
      }
      case "pan":
        current.moved ||= distance(screen, current.from) > CLICK_SLACK;
        if (current.moved)
          setView({
            ...current.view,
            x: current.view.x + screen[0] - current.from[0],
            y: current.view.y + screen[1] - current.from[1],
          });
        return;
      case "move":
        current.moved ||= distance(screen, current.from) > CLICK_SLACK / 2;
        if (current.moved)
          setDraft({
            ...current.outline,
            points: current.outline.points.with(
              current.index,
              dragged(event, current.outline, current.index),
            ),
            edited: true,
          });
        return;
      case "freehand": {
        const at = toImage(screen);
        if (distance(at, current.points.at(-1)!) * scale >= 2) {
          current.points.push(at);
          setStroke([...current.points]);
        }
        return;
      }
      case "connector":
        setConnector(newConnector(current.from, snapped(event)));
        return;
      case "calibration":
        props.onCalibration(props.calibration.with(current.index, toImage(screen)));
    }
  }

  function onPointerUp(event: ReactPointerEvent<HTMLDivElement>) {
    if (!pointers.current.delete(event.pointerId)) return;
    const current = gesture.current;
    if (current?.kind === "pinch") {
      // Lifting one finger ends the gesture; the other does nothing until it is lifted too
      if (pointers.current.size === 0) gesture.current = null;
      else if (pointers.current.size === 1) gesture.current = null;
      return;
    }
    if (pointers.current.size > 0) return;
    gesture.current = null;
    const cancelled = event.type === "pointercancel";

    if (current?.kind === "move") {
      if (!cancelled && (current.moved || current.added)) {
        const outline = current.moved
          ? {
              ...current.outline,
              points: current.outline.points.with(
                current.index,
                dragged(event, current.outline, current.index),
              ),
              edited: true,
            }
          : current.outline;
        props.onChange(outline);
        props.onSelect([outline.id], { outline: outline.id, index: current.index });
      }
      setDraft(null);
    } else if (current?.kind === "freehand") {
      setStroke([]);
      if (cancelled) return;
      const outline = drawnOutline(simplify(current.points, 1 / scale), 16 / scale);
      if (outline) props.onDrawn(outline);
    } else if (current?.kind === "connector") {
      setConnector(null);
      const to = snapped(event);
      if (!cancelled && distance(current.from, to) * scale > 2 * CLICK_SLACK)
        props.onDrawn(newConnector(current.from, to));
    } else if (current?.kind === "pan" && current.click && !current.moved && !cancelled) {
      onClick(event, toImage(current.click));
    }
  }

  function outlineAt(at: Point, within: number, among = outlines): Outline | null {
    let hit: Outline | null = null;
    let nearest = within;
    for (const outline of among) {
      const d = distanceToOutline(at, outline);
      if (d < nearest) {
        nearest = d;
        hit = outline;
      }
    }
    return hit;
  }

  function onClick(event: ReactPointerEvent, at: Point) {
    if (tool === "points") {
      const { placed } = props;
      const last = placed.at(-1);
      if (last && distance(last, at) * scale < 5) return finishPlacing(); // double click
      if (placed.length >= 3 && distance(placed[0]!, at) <= reach(event) * 1.3)
        return finishPlacing(true);
      props.onPlaced([...placed, at]);
    } else if (tool === "calibrate") {
      if (props.calibrateBy === "line") {
        const line = outlineAt(
          at,
          reach(event),
          outlines.filter((outline) => !outline.connector),
        );
        if (line) props.onCalibration(farthestPoints(line.points));
      } else if (props.calibration.length < 2) props.onCalibration([...props.calibration, at]);
    } else {
      const outline = outlineAt(at, reach(event));
      const hit = outline?.id ?? null;
      const toggle =
        event.shiftKey ||
        event.ctrlKey ||
        event.metaKey ||
        (event.pointerType === "touch" && !outline?.connector);
      if (hit === null) {
        props.onSelect(toggle && event.pointerType !== "touch" ? selection : [], null);
        return;
      }
      const shape = props.shapes.find((outlines) => outlines.some(({ id }) => id === hit));
      const ids = event.altKey || !shape || outline?.connector ? [hit] : shape.map(({ id }) => id);
      const others = selection.filter((id) => !ids.includes(id));
      if (!toggle) props.onSelect(ids, null, hit);
      else if (selection.includes(hit)) props.onSelect(others, null);
      else props.onSelect([...others, ...ids], null, hit);
    }
  }

  function finishPlacing(close = false) {
    const { placed } = props;
    const outline = drawnOutline(close ? [...placed, placed[0]!] : placed, 1 / scale);
    if (outline) props.onDrawn(outline);
    props.onPlaced([]);
  }

  const shown = draft ? outlines.map((o) => (o.id === draft.id ? draft : o)) : outlines;
  const edited = draft ?? editing;
  const nearStart =
    cursor && props.placed.length >= 3 && distance(cursor, props.placed[0]!) * scale <= HIT.mouse * 1.3;

  return (
    <div
      ref={container}
      className={`canvas tool-${tool}${tool === "calibrate" ? ` by-${props.calibrateBy}` : ""}${spaceHeld || locked ? " panning" : ""}`}
      role="application"
      aria-label={t("editor.canvas")}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onPointerLeave={() => setCursor(null)}
    >
      {view && (
        <Stage ref={stage} width={area.width} height={area.height} listening={false}>
          <Layer x={view.x} y={view.y} scaleX={scale} scaleY={scale} listening={false}>
            <Rect width={width} height={height} fill="white" />
            {props.image && props.imageOpacity > 0 && (
              <KonvaImage
                image={props.image}
                width={width}
                height={height}
                opacity={props.imageOpacity}
              />
            )}
          </Layer>
          <Layer x={view.x} y={view.y} scaleX={scale} scaleY={scale} listening={false}>
            {[...shown.filter((outline) => outline.connector), ...(connector ? [connector] : [])].map(
              (outline) => (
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
              ),
            )}
            {shown.map((outline) => {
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
              const color = crossings.length
                ? COLORS.invalid
                : outline.closed
                  ? COLORS.closed
                  : COLORS.open;
              const points = flat(outline.points);
              return [
                selection.includes(outline.id) && (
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
                ),
                <Line
                  key={outline.id}
                  points={points}
                  closed={outline.closed}
                  stroke={color}
                  strokeWidth={2.5}
                  strokeScaleEnabled={false}
                  dash={outline.closed ? undefined : [9, 5]}
                  lineJoin="round"
                />,
                ...crossings.map(([x, y], i) => (
                  <Circle
                    key={`${outline.id}-crossing-${i}`}
                    x={x}
                    y={y}
                    radius={11 / scale}
                    stroke={COLORS.invalid}
                    strokeWidth={3}
                    strokeScaleEnabled={false}
                  />
                )),
              ];
            })}

            {edited &&
              middles(edited).map(({ before, point: [x, y] }) => (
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
            {edited?.points.map(([x, y], i) => {
              const active =
                props.selectedPoint?.outline === edited.id && props.selectedPoint.index === i;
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

            {stroke.length > 1 && (
              <Line
                points={flat(stroke)}
                stroke={COLORS.open}
                strokeWidth={2.5}
                strokeScaleEnabled={false}
                lineJoin="round"
              />
            )}
            {tool === "points" && props.placed.length > 0 && (
              <>
                <Line
                  points={flat(cursor ? [...props.placed, cursor] : props.placed)}
                  stroke={COLORS.open}
                  strokeWidth={2.5}
                  strokeScaleEnabled={false}
                />
                {props.placed.map(([x, y], i) => (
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
            )}

            {tool === "calibrate" && (
              <>
                {props.calibration.length === 2 && (
                  <Line
                    points={flat(props.calibration)}
                    stroke={COLORS.calibration}
                    strokeWidth={2}
                    strokeScaleEnabled={false}
                  />
                )}
                {props.calibration.flatMap(([x, y], i) => {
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
            )}
          </Layer>
        </Stage>
      )}
      <div className="zoom" onPointerDown={(event) => event.stopPropagation()}>
        <button
          aria-label={t("editor.zoomIn")}
          onClick={() => zoom(1.5, [area.width / 2, area.height / 2])}
        >
          +
        </button>
        <button
          aria-label={t("editor.zoomOut")}
          onClick={() => zoom(1 / 1.5, [area.width / 2, area.height / 2])}
        >
          −
        </button>
        <button onClick={() => setView(fitView(area))}>{t("editor.zoomFit")}</button>
      </div>
    </div>
  );
}
