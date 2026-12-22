import { type DragEvent, useCallback, useEffect, useRef, useState } from "react";
import { api, type DrawingSummary, errorMessage } from "./api";
import { useServerEvents } from "./events";
import { drawingHref } from "./links";
import { Navigation } from "./Navigation";
import { ScanButton, ScanProblem, ScanProgress, useScanner } from "./Scanning";

export function DrawingsPage() {
  const [drawings, setDrawings] = useState<DrawingSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const scanner = useScanner();

  const load = useCallback(() => {
    api.listDrawings().then(setDrawings, (e) => setError(errorMessage(e)));
  }, []);
  useEffect(load, [load]);
  useServerEvents("drawing", load);

  async function upload(file: File | undefined) {
    if (!file || uploading) return;
    setUploading(true);
    setError(null);
    try {
      const drawing = await api.uploadDrawing(file);
      window.location.hash = drawingHref(drawing.id);
    } catch (e) {
      setError(errorMessage(e));
      setUploading(false);
    }
  }

  async function run(action: Promise<unknown>) {
    setError(null);
    try {
      await action;
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  function rename(drawing: DrawingSummary) {
    const name = window.prompt("Name of the drawing", drawing.name)?.trim();
    if (name && name !== drawing.name) void run(api.renameDrawing(drawing.id, name));
  }

  function remove(drawing: DrawingSummary) {
    if (window.confirm(`Delete "${drawing.name}" and its outlines? This can't be undone.`))
      void run(api.deleteDrawing(drawing.id));
  }

  const isFile = (event: DragEvent) => event.dataTransfer.types.includes("Files");

  return (
    <main
      className="library"
      onDragOver={(event) => {
        if (!isFile(event)) return;
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        void upload(event.dataTransfer.files[0]);
      }}
    >
      <Navigation current="drawings" />
      <h1>Drawings</h1>

      <section className={dragging ? "upload over" : "upload"}>
        <div>
          <h2>New drawing</h2>
          <p>
            Use a thin dark pen on plain white paper, and scan it or photograph it straight from
            above. JPEG or PNG, up to 25 MB.
          </p>
          {scanner.configured && (
            <p>To scan, lay the paper face down on the scanner's glass. The size is set for you.</p>
          )}
        </div>
        <div className="row actions">
          <ScanButton scanner={scanner} disabled={uploading} />
          <button className="primary" disabled={uploading} onClick={() => input.current?.click()}>
            {uploading ? "Uploading…" : "Upload image"}
          </button>
        </div>
        <ScanProgress scanner={scanner} />
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png"
          aria-label="Image of a drawing"
          hidden
          onChange={(event) => {
            void upload(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
      </section>

      <ScanProblem scanner={scanner} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {drawings?.length === 0 && <p className="quiet">No drawings yet.</p>}
      <ul className="cards">
        {drawings?.map((drawing) => (
          <li key={drawing.id} className="card">
            <a href={drawingHref(drawing.id)}>
              <img src={api.thumbnailUrl(drawing.id)} alt="" loading="lazy" />
              <strong>{drawing.name}</strong>
            </a>
            <p className="quiet">
              {drawing.detection_state === "running"
                ? "Detecting lines…"
                : drawing.mm_per_px === null
                  ? "Size not set"
                  : new Date(drawing.created).toLocaleDateString()}
            </p>
            <div className="row">
              <button onClick={() => rename(drawing)}>Rename</button>
              <button onClick={() => remove(drawing)}>Delete</button>
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
