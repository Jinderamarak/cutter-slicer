import { useEffect, useState } from "react";
import { api, errorMessage, type Preview, type PreviewSource } from "./api";
import type { ParameterDefaults, ParameterOverrides } from "./api";

export type ParameterName = keyof ParameterDefaults;
export type Overrides = Partial<Record<ParameterName, number>>;
/** What the user typed, for the parameters that were touched */
export type ParameterTexts = Partial<Record<ParameterName, string>>;

const LABELS: Record<ParameterName, [string, string]> = {
  blade_thickness: ["Blade thickness", "Thinner cuts more cleanly"],
  total_height: ["Total height", "Including the flange"],
  flange_width: ["Flange width", "The rim you press on, from the inside of the blade"],
  flange_height: ["Flange height", ""],
};
const NAMES = Object.keys(LABELS) as ParameterName[];

/** The changed parameters, or null if something isn't a number. */
export function parseParameters(
  texts: ParameterTexts,
  defaults: ParameterDefaults,
): Overrides | null {
  const overrides: Overrides = {};
  for (const name of NAMES) {
    const text = texts[name];
    if (text === undefined) continue;
    const value = Number(text.trim().replace(",", "."));
    if (!text.trim() || !Number.isFinite(value)) return null;
    // Going back to the default means following it again
    if (value !== defaults[name].default) overrides[name] = value;
  }
  return overrides;
}

export function toTexts(overrides: ParameterOverrides): ParameterTexts {
  const texts: ParameterTexts = {};
  for (const name of NAMES) {
    const value = overrides[name];
    if (value != null) texts[name] = String(value);
  }
  return texts;
}

export const sameOverrides = (a: Overrides, b: Overrides) =>
  NAMES.every((name) => a[name] === b[name]);

interface FieldsProps {
  defaults: ParameterDefaults;
  texts: ParameterTexts;
  onChange(texts: ParameterTexts): void;
}

export function ParameterFields({ defaults, texts, onChange }: FieldsProps) {
  return (
    <>
      {NAMES.map((name) => {
        const { default: normal, min, max } = defaults[name];
        const [label, hint] = LABELS[name];
        const text = texts[name] ?? String(normal);
        const value = Number(text.replace(",", "."));
        const wrong = !text.trim() || !(value >= min && value <= max);
        return (
          <div key={name} className="parameter">
            <label htmlFor={name}>{label}</label>
            <span className="unit">
              <input
                id={name}
                inputMode="decimal"
                value={text}
                aria-invalid={wrong}
                aria-describedby={`${name}-hint`}
                onChange={(event) => onChange({ ...texts, [name]: event.target.value })}
              />
              mm
              {value !== normal && (
                <button
                  type="button"
                  aria-label={`Reset ${label.toLowerCase()} to ${normal} mm`}
                  onClick={() => {
                    const { [name]: _, ...rest } = texts;
                    onChange(rest);
                  }}
                >
                  Reset
                </button>
              )}
            </span>
            <p id={`${name}-hint`} className={wrong ? "hint warn" : "hint"}>
              {wrong ? `Enter ${min} to ${max} mm.` : hint}
            </p>
          </div>
        );
      })}
    </>
  );
}

export function useParameterDefaults(onError: (message: string) => void) {
  const [defaults, setDefaults] = useState<ParameterDefaults | null>(null);
  useEffect(() => {
    api.cutterDefaults().then(setDefaults, (e) => onError(errorMessage(e)));
    // Loaded once
  }, []);
  return defaults;
}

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
