export const drawingHref = (id: string) => `#/drawings/${id}`;
export const cutterHref = (id: string) => `#/cutters/${id}`;
export const newCuttersHref = (drawingId: string, outlineIds: string[]) =>
  `#/drawings/${drawingId}/cutters?outlines=${outlineIds.join(",")}`;

export const formatMm = (value: number) => value.toFixed(1);
