import { afterEach, expect, test, vi } from "vitest";
import type { Profile } from "../../api/client";
import { type Choice, firstChoice, rememberProfile, resolveChoice } from "./profileChoice";

const profile = (id: string, material: string, nozzle_mm: number) =>
  ({ id, name: id, material, nozzle_mm }) as Profile;
const PROFILES = [
  profile("abs", "ABS", 0.4),
  profile("fine", "PLA", 0.4),
  profile("fast", "pla", 0.4),
  profile("big", "PLA", 0.6),
];
const NOTHING: Choice = { material: null, nozzle: null, profileId: null };

afterEach(() => vi.unstubAllGlobals());

test("nothing is picked while there are several options", () => {
  const found = resolveChoice(PROFILES, NOTHING);
  expect(found.materials).toEqual(["ABS", "PLA"]);
  expect(found).toMatchObject({ material: null, nozzles: [], nozzle: null, profile: null });
});

test("only options are picked by themselves", () => {
  const abs = resolveChoice(PROFILES, { ...NOTHING, material: "ABS" });
  expect([abs.nozzle, abs.profile?.id]).toEqual([0.4, "abs"]);
  expect(resolveChoice([PROFILES[3]!], NOTHING).profile?.id).toBe("big");
});

test("a profile must be picked if several match", () => {
  const choice = { material: "PLA", nozzle: 0.4, profileId: null };
  const found = resolveChoice(PROFILES, choice);
  expect(found.nozzles).toEqual([0.4, 0.6]);
  expect(found.matching.map((p) => p.id)).toEqual(["fine", "fast"]);
  expect(found.profile).toBeNull();
  expect(resolveChoice(PROFILES, { ...choice, profileId: "fast" }).profile?.id).toBe("fast");
});

test("what no longer fits is dropped", () => {
  const found = resolveChoice(PROFILES, { material: "ABS", nozzle: 0.6, profileId: "big" });
  expect([found.nozzle, found.profile?.id]).toEqual([0.4, "abs"]);
  expect(resolveChoice(PROFILES, { ...NOTHING, material: "TPU" }).material).toBeNull();
  expect(resolveChoice([], NOTHING).profile).toBeNull();
});

test("the last profile is picked again if it still exists", () => {
  const saved = new Map<string, string>();
  const localStorage = {
    getItem: (key: string) => saved.get(key) ?? null,
    setItem: (key: string, value: string) => saved.set(key, value),
  };
  vi.stubGlobal("window", { localStorage });
  expect(firstChoice(PROFILES)).toEqual(NOTHING);
  rememberProfile("fast");
  expect(resolveChoice(PROFILES, firstChoice(PROFILES)).profile?.id).toBe("fast");
  expect(firstChoice(PROFILES.slice(0, 2))).toEqual(NOTHING);
});
