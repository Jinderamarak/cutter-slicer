export const drawingHref = (id: string) => `#/drawings/${id}`;
export const cutterHref = (id: string) => `#/cutters/${id}`;
export const newCuttersHref = (drawingId: string, outlineIds: string[]) =>
  `#/drawings/${drawingId}/cutters?outlines=${outlineIds.join(",")}`;

/** "1 h 5 min", or seconds when it's less than a minute. */
export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.round(seconds / 60);
  const hours = Math.floor(minutes / 60);
  return hours > 0 ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
}

export const formatMm = (value: number) => value.toFixed(1);
