import type { components } from "../api/api.gen";
import i18n, { formatLocale } from "./i18n";

type Message = components["schemas"]["Message"];

/** What the server said, in the app's language, or in English if that isn't translated. */
export function serverText({ code, params, text }: Message): string {
  if (!code || !i18n.exists(code, { ns: "server" })) return text;
  const values = Object.entries(params).map(([name, value]) => [
    name,
    typeof value === "object"
      ? serverText(value)
      : typeof value === "number"
        ? value.toLocaleString(formatLocale(), { maximumFractionDigits: 1 })
        : value,
  ]);
  return i18n.t(code, { ns: "server", ...Object.fromEntries(values) });
}
