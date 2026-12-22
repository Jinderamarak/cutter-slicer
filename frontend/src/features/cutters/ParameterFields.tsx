import { useTranslation } from "react-i18next";
import type { ParameterDefaults } from "../../api/client";
import { formatLocale } from "../../i18n/i18n";
import { NAMES, type ParameterTexts } from "./parameters";

interface FieldsProps {
  defaults: ParameterDefaults;
  texts: ParameterTexts;
  onChange(texts: ParameterTexts): void;
}

export function ParameterFields({ defaults, texts, onChange }: FieldsProps) {
  const { t } = useTranslation();
  return (
    <>
      {NAMES.map((name) => {
        const { default: normal, min, max } = defaults[name];
        const text = texts[name] ?? String(normal);
        const value = Number(text.replace(",", "."));
        const wrong = !text.trim() || !(value >= min && value <= max);
        return (
          <div key={name} className="parameter">
            <label htmlFor={name}>{t(`parameters.${name}.label`)}</label>
            <span className="unit">
              <input
                id={name}
                inputMode="decimal"
                value={text}
                aria-invalid={wrong}
                aria-describedby={wrong ? `${name}-range` : undefined}
                onChange={(event) => onChange({ ...texts, [name]: event.target.value })}
              />
              mm
              {value !== normal && (
                <button
                  type="button"
                  aria-label={t(`parameters.${name}.reset`, {
                    value: normal.toLocaleString(formatLocale()),
                  })}
                  onClick={() => {
                    const { [name]: _, ...rest } = texts;
                    onChange(rest);
                  }}
                >
                  {t("parameters.reset")}
                </button>
              )}
            </span>
            {wrong && (
              <p id={`${name}-range`} className="hint warn">
                {t("parameters.range", {
                  min: min.toLocaleString(formatLocale()),
                  max: max.toLocaleString(formatLocale()),
                })}
              </p>
            )}
          </div>
        );
      })}
    </>
  );
}
