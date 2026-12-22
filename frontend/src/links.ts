import i18n, { formatLocale } from "./i18n";

export const drawingHref = (id: string) => `#/drawings/${id}`;
export const cutterHref = (id: string) => `#/cutters/${id}`;
/** With the ids of the outlines that make up each cutter */
export const newCuttersHref = (drawingId: string, cutters: string[][]) =>
  `#/drawings/${drawingId}/cutters?${cutters.map((ids) => `outlines=${ids.join(",")}`).join("&")}`;

/** "1 h 5 min", or seconds when it's less than a minute. */
export function formatDuration(seconds: number): string {
  if (seconds < 60) return i18n.t("duration.seconds", { seconds: Math.round(seconds) });
  const minutes = Math.round(seconds / 60);
  const hours = Math.floor(minutes / 60);
  return hours > 0
    ? i18n.t("duration.hours", { hours, minutes: minutes % 60 })
    : i18n.t("duration.minutes", { minutes });
}

/** With a fixed number of decimals, written as is usual in the app's language. */
export const formatNumber = (value: number, decimals: number) =>
  value.toLocaleString(formatLocale(), {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
    useGrouping: false,
  });

/** Nozzle sizes have one or two decimals. */
export const formatNozzle = (size: number) => `${size.toLocaleString(formatLocale())} mm`;

export const formatMm = (value: number) => formatNumber(value, 1);
