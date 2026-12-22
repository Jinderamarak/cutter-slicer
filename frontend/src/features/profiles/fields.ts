import type { ProfileFields } from "../../api/client";

export const MATERIALS_ID = "materials";
const MAX_NOZZLE_MM = 5;

/** As typed */
export interface Texts {
  name: string;
  material: string;
  nozzle: string;
}

/** Null if something is missing or wrong. */
export function parseFields({ name, material, nozzle }: Texts): ProfileFields | null {
  const size = Number(nozzle.trim().replace(",", "."));
  if (!name.trim() || !material.trim() || !(size > 0 && size <= MAX_NOZZLE_MM)) return null;
  return { name: name.trim(), material: material.trim(), nozzle_mm: size };
}
