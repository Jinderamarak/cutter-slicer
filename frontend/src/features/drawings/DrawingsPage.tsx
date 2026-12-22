import { type DragEvent, useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type DrawingSummary, errorMessage } from "../../api/client";
import { useServerEvents } from "../../api/events";
import { formatLocale } from "../../i18n/i18n";
import { drawingHref } from "../../shared/links";
import { Navigation } from "../../shared/Navigation";
import { ScanButton } from "../scanning/ScanButton";
import { ScanProblem } from "../scanning/ScanProblem";
import { ScanProgress } from "../scanning/ScanProgress";
import { useScanner } from "../scanning/useScanner";

export function DrawingsPage() {
  const { t } = useTranslation();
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
    const name = window.prompt(t("drawings.renamePrompt"), drawing.name)?.trim();
    if (name && name !== drawing.name) void run(api.renameDrawing(drawing.id, name));
  }

  function remove(drawing: DrawingSummary) {
    if (window.confirm(t("drawings.deleteConfirm", { name: drawing.name })))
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
      <h1>{t("drawings.title")}</h1>

      <section className={dragging ? "upload over" : "upload"}>
        <div>
          <h2>{t("drawings.new")}</h2>
          <p>{t("drawings.instructions")}</p>
          {scanner.configured && <p>{t("drawings.scanInstructions")}</p>}
        </div>
        <div className="row actions">
          <ScanButton scanner={scanner} disabled={uploading} />
          <button className="primary" disabled={uploading} onClick={() => input.current?.click()}>
            {uploading ? t("drawings.uploading") : t("drawings.upload")}
          </button>
        </div>
        <ScanProgress scanner={scanner} />
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png"
          aria-label={t("drawings.file")}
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

      {drawings?.length === 0 && <p className="quiet">{t("drawings.empty")}</p>}
      <ul className="cards">
        {drawings?.map((drawing) => (
          <li key={drawing.id} className="card">
            <a href={drawingHref(drawing.id)}>
              <img src={api.thumbnailUrl(drawing.id)} alt="" loading="lazy" />
              <strong>{drawing.name}</strong>
            </a>
            <p className="quiet">
              {drawing.detection_state === "running"
                ? t("drawings.detecting")
                : drawing.mm_per_px === null
                  ? t("drawings.sizeNotSet")
                  : new Date(drawing.created).toLocaleDateString(formatLocale())}
            </p>
            <div className="row">
              <button onClick={() => rename(drawing)}>{t("common.rename")}</button>
              <button onClick={() => remove(drawing)}>{t("common.delete")}</button>
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
