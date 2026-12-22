import { useCallback, useEffect, useMemo, useState } from "react";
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
    const name = window.prompt("Name of the cutter", cutter?.name)?.trim();
    if (name && name !== cutter?.name)
      void run(async () => setCutter(await api.updateCutter(id, { name })));
  }
  function remove() {
    if (window.confirm(`Delete the cutter "${cutter?.name}"? This can't be undone.`))
      void run(async () => {
        await api.deleteCutter(id);
        window.location.hash = "#/cutters";
      });
  }

  return (
    <CutterWorkspace
      back={{ href: "#/cutters", label: "Cutters" }}
      title={cutter?.name ?? ""}
      status={changed && <span className="warn">Parameters not saved</span>}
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
                  Download STL
                </a>
              )}
              <button disabled={saving} onClick={rename}>
                Rename
              </button>
              <button disabled={saving} onClick={remove}>
                Delete
              </button>
            </div>
          </section>
          <SliceSection cutterId={id} disabled={changed || !!cutter.error} />
          <section>
            <h2>Parameters</h2>
            {defaults && <ParameterFields defaults={defaults} texts={texts} onChange={setEdits} />}
            {changed && (
              <div className="row">
                <button
                  className="primary"
                  disabled={saving || !overrides || !!previewError}
                  onClick={() => void save()}
                >
                  Save changes
                </button>
                <button disabled={saving} onClick={() => setEdits(null)}>
                  Discard
                </button>
              </div>
            )}
          </section>
          {cutter.drawing_id && (
            <section>
              <h2>Drawing</h2>
              <p className="hint">
                This cutter has its own copy of the outline. To change the shape or size, edit the
                drawing and make a new cutter.
              </p>
              <p>
                <a href={drawingHref(cutter.drawing_id)}>Open the drawing</a>
              </p>
            </section>
          )}
        </>
      )}
    </CutterWorkspace>
  );
}
