import type { Profile } from "../../api/client";

const STORAGE_KEY = "last-profile";

/** What was picked so far, which may no longer fit together or exist. */
export interface Choice {
  material: string | null;
  nozzle: number | null;
  profileId: string | null;
}

/** People write the same material in different ways. */
const sameMaterial = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();

/** What can be picked, and what is picked. If there is only one option, it is picked by itself. */
export function resolveChoice(profiles: Profile[], choice: Choice) {
  const only = <T>(options: T[]): T | null => (options.length === 1 ? options[0]! : null);

  const materials = uniqueMaterials(profiles);
  const wanted = choice.material;
  const material =
    (wanted !== null && materials.find((m) => sameMaterial(m, wanted))) || only(materials);

  const withMaterial = profiles.filter((p) => material && sameMaterial(p.material, material));
  const nozzles = [...new Set(withMaterial.map((p) => p.nozzle_mm))].sort((a, b) => a - b);
  const nozzle = nozzles.find((n) => n === choice.nozzle) ?? only(nozzles);

  const matching = withMaterial.filter((p) => p.nozzle_mm === nozzle);
  const profile = matching.find((p) => p.id === choice.profileId) ?? only(matching);
  return { materials, material, nozzles, nozzle, matching, profile };
}

export function uniqueMaterials(profiles: Profile[]): string[] {
  const materials: string[] = [];
  for (const { material } of profiles)
    if (!materials.some((m) => sameMaterial(m, material))) materials.push(material);
  return materials;
}

/** Starts from the profile that was used last. */
export function firstChoice(profiles: Profile[]): Choice {
  let id: string | null = null;
  try {
    id = window.localStorage.getItem(STORAGE_KEY);
  } catch {
    // Storage is blocked
  }
  const last = profiles.find((p) => p.id === id);
  return {
    material: last?.material ?? null,
    nozzle: last?.nozzle_mm ?? null,
    profileId: last?.id ?? null,
  };
}

export function rememberProfile(id: string) {
  try {
    window.localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // Then it just isn't picked next time
  }
}
