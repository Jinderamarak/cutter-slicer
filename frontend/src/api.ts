import type { components } from "./api.gen";

type Schemas = components["schemas"];
export type Drawing = Schemas["Drawing"];
export type DrawingSummary = Schemas["DrawingSummary"];
export type Outline = Schemas["Outline"];
export type Calibration = Schemas["Calibration"];

export class ApiError extends Error {
  constructor(
    message: string,
    /** 0 when the server couldn't be reached */
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined || form ? {} : { "Content-Type": "application/json" },
      body: form ? body : body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("The server can't be reached.", 0);
  }
  if (!response.ok) {
    const detail = await response.json().then(
      (json: { detail?: unknown }) => json.detail,
      () => undefined,
    );
    throw new ApiError(
      typeof detail === "string" ? detail : `Something went wrong (error ${response.status}).`,
      response.status,
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const drawing = (id: string) => `/drawings/${encodeURIComponent(id)}`;

export const api = {
  listDrawings: () => request<DrawingSummary[]>("GET", "/drawings"),
  uploadDrawing: (image: File) => {
    const form = new FormData();
    form.append("image", image);
    return request<Drawing>("POST", "/drawings", form);
  },
  getDrawing: (id: string) => request<Drawing>("GET", drawing(id)),
  renameDrawing: (id: string, name: string) => request<Drawing>("PATCH", drawing(id), { name }),
  deleteDrawing: (id: string) => request<void>("DELETE", drawing(id)),
  detect: (id: string) => request<Drawing>("POST", `${drawing(id)}/detect`),
  saveOutlines: (id: string, version: number, outlines: Outline[]) =>
    request<Schemas["SavedOutlines"]>("PUT", `${drawing(id)}/outlines`, { version, outlines }),
  calibrate: (id: string, calibration: Calibration) =>
    request<Drawing>("PUT", `${drawing(id)}/calibration`, calibration),
  imageUrl: (id: string) => `/api${drawing(id)}/image`,
  thumbnailUrl: (id: string) => `/api${drawing(id)}/thumbnail`,
};

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}
