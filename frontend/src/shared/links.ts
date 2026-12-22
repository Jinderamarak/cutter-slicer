export const drawingHref = (id: string) => `#/drawings/${id}`;
export const cutterHref = (id: string) => `#/cutters/${id}`;
/** With the ids of the outlines that make up each cutter */
export const newCuttersHref = (drawingId: string, cutters: string[][]) =>
  `#/drawings/${drawingId}/cutters?${cutters.map((ids) => `outlines=${ids.join(",")}`).join("&")}`;
