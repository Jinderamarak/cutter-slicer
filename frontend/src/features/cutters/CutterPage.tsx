import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type Cutter, errorMessage } from "../../api/client";
import { useServerEvents } from "../../api/events";
import { PrintWizard } from "../printing/wizard/PrintWizard";
import { CutterWorkspace } from "./CutterWorkspace";
import { MoreOptions } from "./MoreOptions";
import { ParameterFields } from "./ParameterFields";
import { type ParameterTexts, parseParameters, sameOverrides, toTexts } from "./parameters";
import { PreviewInfo } from "./PreviewInfo";
import { useParameterDefaults } from "./useParameterDefaults";
import { usePreview } from "./usePreview";

/** A saved cutter. */
export function CutterPage({ id }: { id: string }) {
  const { t } = useTranslation();
  const [cutter, setCutter] = useState<Cutter | null>(null);
  // Null until something is changed, so that changes made elsewhere show up
  const [edits, setEdits] = useState<ParameterTexts | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [printing, setPrinting] = useState(false);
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
            <button
              className="primary"
              disabled={changed || !!cutter.error || !!previewError}
              onClick={() => setPrinting(true)}
            >
              {t("cutter.print")}
            </button>
            <div className="tools">
              <button disabled={saving} onClick={rename}>
                {t("common.rename")}
              </button>
              <button disabled={saving} onClick={remove}>
                {t("common.delete")}
              </button>
            </div>
          </section>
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
          <MoreOptions
            cutterId={id}
            disabled={changed || !!cutter.error || !!previewError}
            printing={printing}
          />
          {printing && <PrintWizard cutterId={id} onClose={() => setPrinting(false)} />}
        </>
      )}
    </CutterWorkspace>
  );
}
