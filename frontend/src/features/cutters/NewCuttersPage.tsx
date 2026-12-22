import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, errorMessage } from "../../api/client";
import { cutterHref, drawingHref } from "../../shared/links";
import { CutterWorkspace } from "./CutterWorkspace";
import { ParameterFields } from "./ParameterFields";
import { type ParameterTexts, parseParameters } from "./parameters";
import { PreviewInfo } from "./PreviewInfo";
import { useParameterDefaults } from "./useParameterDefaults";
import { usePreview } from "./usePreview";

interface Draft {
  outlines: string[];
  name: string;
  error: string | null;
}

/** Turns the chosen shapes of a drawing into cutters, one each. A shape is a list of outlines. */
export function NewCuttersPage(props: { drawingId: string; shapes: string[][] }) {
  const { t } = useTranslation();
  const { drawingId, shapes } = props;
  const [drafts, setDrafts] = useState<Draft[] | null>(null);
  const [chosen, setChosen] = useState(shapes[0]);
  const [texts, setTexts] = useState<ParameterTexts>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const defaults = useParameterDefaults(setError);

  useEffect(() => {
    api.getDrawing(drawingId).then(
      (drawing) =>
        setDrafts(
          shapes
            .filter((ids) =>
              ids.every((id) => drawing.outlines.some((outline) => outline.id === id)),
            )
            .map((outlines, i, all) => ({
              outlines,
              name: all.length > 1 ? `${drawing.name} ${i + 1}` : drawing.name,
              error: null,
            })),
        ),
      (e) => setError(errorMessage(e)),
    );
    // The page is made anew for other outlines
  }, []);

  const active = drafts?.find((draft) => draft.outlines === chosen) ?? drafts?.[0];
  const overrides = useMemo(
    () => (defaults ? parseParameters(texts, defaults) : null),
    [defaults, texts],
  );
  const { preview, error: previewError, loading } = usePreview(
    active ? { drawing_id: drawingId, outline_ids: active.outlines } : null,
    overrides,
  );

  const rename = (name: string) =>
    setDrafts(drafts!.map((draft) => (draft === active ? { ...draft, name } : draft)));

  async function save() {
    if (!drafts || !overrides) return;
    setSaving(true);
    const failed: Draft[] = [];
    const saved: string[] = [];
    for (const draft of drafts) {
      try {
        const cutter = await api.createCutter({
          drawing_id: drawingId,
          outline_ids: draft.outlines,
          name: draft.name.trim(),
          parameters: overrides,
        });
        saved.push(cutter.id);
      } catch (e) {
        failed.push({ ...draft, error: errorMessage(e) });
      }
    }
    if (failed.length === 0) {
      window.location.hash = saved.length === 1 ? cutterHref(saved[0]!) : "#/cutters";
      return;
    }
    // Only the ones that didn't work are left to try again
    setDrafts(failed);
    setSaving(false);
  }

  const count = drafts?.length ?? 0;
  const canSave =
    !saving &&
    overrides !== null &&
    count > 0 &&
    !(count === 1 && previewError) &&
    drafts!.every((draft) => draft.name.trim());

  return (
    <CutterWorkspace
      back={{ href: drawingHref(drawingId), label: t("newCutters.back") }}
      title={t("newCutters.title", { count: Math.max(count, 1) })}
      preview={preview}
      loading={loading}
    >
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {drafts && count === 0 && (
        <p className="hint">{t("newCutters.gone")}</p>
      )}
      {drafts && active && (
        <>
          {count > 1 && (
            <section>
              <h2>{t("newCutters.list")}</h2>
              <ul className="drafts">
                {drafts.map((draft) => (
                  <li key={draft.outlines.join()}>
                    <button
                      aria-pressed={draft === active}
                      onClick={() => setChosen(draft.outlines)}
                    >
                      {draft.name || t("newCutters.noName")}
                    </button>
                    <button
                      aria-label={t("newCutters.leaveOut", { name: draft.name })}
                      onClick={() => setDrafts(drafts.filter((other) => other !== draft))}
                    >
                      ×
                    </button>
                    {draft.error && <p className="error">{draft.error}</p>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section>
            <PreviewInfo preview={preview} error={previewError} />
            {count === 1 && active.error && active.error !== previewError && (
              <p className="error">{active.error}</p>
            )}
            <label>
              {t("common.name")}
              <input
                className="text"
                maxLength={200}
                value={active.name}
                onChange={(event) => rename(event.target.value)}
              />
            </label>
          </section>
          <section>
            <h2>{t("parameters.title")}</h2>
            {count > 1 && <p className="hint">{t("newCutters.sharedParameters", { count })}</p>}
            {defaults && <ParameterFields defaults={defaults} texts={texts} onChange={setTexts} />}
          </section>
          <button className="primary" disabled={!canSave} onClick={() => void save()}>
            {saving ? t("common.saving") : t("newCutters.save", { count })}
          </button>
        </>
      )}
    </CutterWorkspace>
  );
}
