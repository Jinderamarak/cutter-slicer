import { useEffect, useState } from "react";
import { api, errorMessage, type Preview, type PreviewSource } from "../../api/client";
import type { Overrides } from "./parameters";

const PREVIEW_DELAY = 250;

/** Generates the model on the server shortly after each change. */
export function usePreview(source: PreviewSource | null, overrides: Overrides | null) {
  const [result, setResult] = useState<{
    key: string;
    preview: Preview | null;
    error: string | null;
  } | null>(null);
  const key = source && overrides ? JSON.stringify({ ...source, parameters: overrides }) : null;

  useEffect(() => {
    if (!key) return;
    let stale = false;
    const timer = setTimeout(() => {
      api.previewCutter(JSON.parse(key)).then(
        (preview) => !stale && setResult({ key, preview, error: null }),
        (e) => !stale && setResult({ key, preview: null, error: errorMessage(e) }),
      );
    }, PREVIEW_DELAY);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [key]);

  return {
    /** The latest model, also while the next one is being made */
    preview: result?.preview ?? null,
    error: result?.key === key ? (result?.error ?? null) : null,
    loading: key !== null && result?.key !== key,
  };
}
