import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type Cutter, errorMessage } from "./api";
import { CutterWorkspace, PreviewInfo } from "./CutterWorkspace";
import { useServerEvents } from "./events";
import { drawingHref } from "./links";
import { SliceSection } from "./SliceSection";
import {
  ParameterFields,
  type ParameterTexts,
  parseParameters,
  sameOverrides,
  toTexts,
  useParameterDefaults,
  usePreview,
} from "./parameters";

/** A saved cutter. */
export function CutterPage({ id }: { id: string }) {
  const { t } = useTranslation();
  const [cutter, setCutter] = useState<Cutter | null>(null);
  // Null until something is changed, so that changes made elsewhere show up
  const [edits, setEdits] = useState<ParameterTexts | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const defaults = useParameterDefaults(setError);

  const load = useCallback(() => {
    api.getCutter(id).then(setCutter, (e) => setError(errorMessage(e)));
  }, [id]);
  useEffect(load, [load]);
  useServerEvents("cutter", (changed) => {
    if (changed === null || changed === id) load();
  });

  const texts = edits ?? (cutter ? toTexts(cutter.parameters) : {});
  const [overrides, saved] = useMemo(
    () =>
      defaults && cutter
        ? [parseParameters(texts, defaults), parseParameters(toTexts(cutter.parameters), defaults)]
        : [null, null],
    [defaults, cutter, edits],
  );
  const changed = edits !== null && !(overrides && saved && sameOverrides(overrides, saved));
  const { preview, error: previewError, loading } = usePreview(
    cutter ? { cutter_id: id } : null,
    overrides,
  );

  useEffect(() => {
    if (!changed) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed]);

  async function run(action: () => Promise<void>) {
    setError(null);
    setSaving(true);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSaving(false);
    }
  }
  const save = () =>
    run(async () => {
      if (!overrides) return;
      setCutter(await api.updateCutter(id, { parameters: overrides }));
      setEdits(null);
    });
  function rename() {
    const name = window.prompt(t("cutter.renamePrompt"), cutter?.name)?.trim();
    if (name && name !== cutter?.name)
      void run(async () => setCutter(await api.updateCutter(id, { name })));
  }
  function remove() {
    if (window.confirm(t("cutter.deleteConfirm", { name: cutter?.name })))
      void run(async () => {
        await api.deleteCutter(id);
        window.location.hash = "#/cutters";
      });
  }

  return (
    <CutterWorkspace
      back={{ href: "#/cutters", label: t("cutter.back") }}
      title={cutter?.name ?? ""}
      status={changed && <span className="warn">{t("cutter.notSaved")}</span>}
      preview={preview}
      loading={loading}
    >
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {cutter && (
        <>
          <section>
            <PreviewInfo preview={preview} error={previewError} />
            <div className="row">
              {!changed && !previewError && (
                <a className="button" href={api.modelUrl(id)} download>
                  {t("cutter.downloadStl")}
                </a>
              )}
              <button disabled={saving} onClick={rename}>
                {t("common.rename")}
              </button>
              <button disabled={saving} onClick={remove}>
                {t("common.delete")}
              </button>
            </div>
          </section>
          <SliceSection cutterId={id} disabled={changed || !!cutter.error} />
          <section>
            <h2>{t("parameters.title")}</h2>
            {defaults && <ParameterFields defaults={defaults} texts={texts} onChange={setEdits} />}
            {changed && (
              <div className="row">
                <button
                  className="primary"
                  disabled={saving || !overrides || !!previewError}
                  onClick={() => void save()}
                >
                  {t("cutter.saveChanges")}
                </button>
                <button disabled={saving} onClick={() => setEdits(null)}>
                  {t("cutter.discard")}
                </button>
              </div>
            )}
          </section>
          {cutter.drawing_id && (
            <section>
              <h2>{t("cutter.drawing")}</h2>
              <p className="hint">{t("cutter.drawingHint")}</p>
              <p>
                <a href={drawingHref(cutter.drawing_id)}>{t("cutter.openDrawing")}</a>
              </p>
            </section>
          )}
        </>
      )}
    </CutterWorkspace>
  );
}
