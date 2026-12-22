import type { components } from "./api.gen";
import i18n from "../i18n/i18n";
import { serverText } from "../i18n/serverText";

type Schemas = components["schemas"];
export type Message = Schemas["Message"];
export type Drawing = Schemas["Drawing"];
export type DrawingSummary = Schemas["DrawingSummary"];
export type Outline = Schemas["Outline"];
export type Calibration = Schemas["Calibration"];
export type Cutter = Schemas["Cutter"];
export type Preview = Schemas["Preview"];
export type ParameterDefaults = Schemas["ParameterDefaults"];
export type Profile = Schemas["Profile"];
export type Slice = Schemas["Slice"];
export type Print = Schemas["Print"];
export type PrinterStatus = Schemas["PrinterStatus"];
export type ScannerStatus = Schemas["ScannerStatus"];
export type Status = Schemas["Status"];
export type ParameterOverrides = Cutter["parameters"];
type ChangedParameters = Partial<ParameterOverrides>;

export type PreviewSource = { drawing_id: string; outline_ids: string[] } | { cutter_id: string };

/** What the user says about a profile. The rest is in its config. */
export type ProfileFields = Pick<Profile, "name" | "material" | "nozzle_mm">;

interface NewCutter {
  drawing_id: string;
  outline_ids: string[];
  name: string;
  parameters: ChangedParameters;
}

export class ApiError extends Error {
  constructor(
    message: string,
    /** 0 when the server couldn't be reached */
    readonly status: number,
  ) {
    super(message);
  }
}

/** Requests that make no sense, which the app never sends, are answered with something else. */
const isMessage = (detail: unknown): detail is Message =>
  typeof detail === "object" && detail !== null && "code" in detail && "text" in detail;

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
    throw new ApiError(i18n.t("errors.unreachable"), 0);
  }
  if (!response.ok) {
    const detail = await response.json().then(
      (json: { detail?: unknown }) => json.detail,
      () => undefined,
    );
    throw new ApiError(
      isMessage(detail) ? serverText(detail) : i18n.t("errors.status", { status: response.status }),
      response.status,
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const drawing = (id: string) => `/drawings/${encodeURIComponent(id)}`;
const profile = (id: string) => `/profiles/${encodeURIComponent(id)}`;
const cutter = (id: string) => `/cutters/${encodeURIComponent(id)}`;

export const api = {
  listDrawings: () => request<DrawingSummary[]>("GET", "/drawings"),
  uploadDrawing: (image: File) => {
    const form = new FormData();
    form.append("image", image);
    return request<Drawing>("POST", "/drawings", form);
  },
  scanner: () => request<ScannerStatus>("GET", "/scanner"),
  /** Runs in the background, see scanner() for the result */
  scan: () => request<Schemas["Scan"]>("POST", "/drawings/scan"),
  getDrawing: (id: string) => request<Drawing>("GET", drawing(id)),
  renameDrawing: (id: string, name: string) => request<Drawing>("PATCH", drawing(id), { name }),
  deleteDrawing: (id: string) => request<void>("DELETE", drawing(id)),
  detect: (id: string) => request<Drawing>("POST", `${drawing(id)}/detect`),
  saveOutlines: (id: string, version: number, outlines: Outline[]) =>
    request<Schemas["SavedOutlines"]>("PUT", `${drawing(id)}/outlines`, { version, outlines }),
  /** Suggests connectors that would make one cutter of the outlines, from end to end */
  suggestConnectors: (id: string, outlineIds: string[]) =>
    request<Schemas["Connectors"]>("POST", `${drawing(id)}/connectors`, {
      outline_ids: outlineIds,
    }),
  calibrate: (id: string, calibration: Calibration) =>
    request<Drawing>("PUT", `${drawing(id)}/calibration`, calibration),
  imageUrl: (id: string) => `/api${drawing(id)}/image`,
  thumbnailUrl: (id: string) => `/api${drawing(id)}/thumbnail`,

  cutterDefaults: () => request<ParameterDefaults>("GET", "/cutters/defaults"),
  previewCutter: (source: PreviewSource & { parameters: ChangedParameters }) =>
    request<Preview>("POST", "/cutters/preview", source),
  listCutters: () => request<Cutter[]>("GET", "/cutters"),
  createCutter: (body: NewCutter) => request<Cutter>("POST", "/cutters", body),
  getCutter: (id: string) => request<Cutter>("GET", cutter(id)),
  updateCutter: (id: string, changes: { name?: string; parameters?: ChangedParameters }) =>
    request<Cutter>("PATCH", cutter(id), changes),
  deleteCutter: (id: string) => request<void>("DELETE", cutter(id)),
  modelUrl: (id: string) => `/api${cutter(id)}/model.stl`,
  /** The hash is only there to load the picture again when the model changes */
  cutterThumbnailUrl: (id: string, hash: string | null) =>
    `/api${cutter(id)}/thumbnail?v=${hash?.slice(0, 12) ?? ""}`,

  status: () => request<Status>("GET", "/status"),
  listProfiles: () => request<Profile[]>("GET", "/profiles"),
  uploadProfile: (fields: ProfileFields, config: File) => {
    const form = new FormData();
    form.append("name", fields.name);
    form.append("material", fields.material);
    form.append("nozzle_mm", String(fields.nozzle_mm));
    form.append("config", config);
    return request<Profile>("POST", "/profiles", form);
  },
  replaceProfile: (id: string, config: File) => {
    const form = new FormData();
    form.append("config", config);
    return request<Profile>("PUT", profile(id), form);
  },
  updateProfile: (id: string, changes: ProfileFields) =>
    request<Profile>("PATCH", profile(id), changes),
  deleteProfile: (id: string) => request<void>("DELETE", profile(id)),

  listSlices: (cutterId: string) => request<Slice[]>("GET", `${cutter(cutterId)}/slices`),
  slice: (cutterId: string, profileId: string) =>
    request<Slice>("POST", "/slices", { cutter_id: cutterId, profile_id: profileId }),
  getSlice: (id: string) => request<Slice>("GET", `/slices/${encodeURIComponent(id)}`),
  printer: () => request<PrinterStatus>("GET", "/printer"),
  listPrints: () => request<Print[]>("GET", "/prints"),
  /** Only call this after the user has confirmed that the bed is clear */
  print: (cutterId: string, profileId: string) =>
    request<Print>("POST", "/prints", {
      cutter_id: cutterId,
      profile_id: profileId,
      bed_clear: true,
    }),
  cancelPrint: (id: string) =>
    request<Print>("POST", `/prints/${encodeURIComponent(id)}/cancel`),
  gcodeUrl: (sliceId: string) => `/api/slices/${encodeURIComponent(sliceId)}/gcode`,
};

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : i18n.t("errors.unknown");
}
