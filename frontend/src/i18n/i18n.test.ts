import { expect, test } from "vitest";
import cs from "./locales/cs.json";
import en from "./locales/en.json";

type Texts = { [key: string]: string | Texts };

/** Every key with the placeholders and tags in its text; plural forms count as one key. */
function shape(texts: Texts, prefix = ""): Record<string, string[]> {
  return Object.assign(
    {},
    ...Object.entries(texts).map(([key, value]) => {
      const path = prefix + key;
      if (typeof value !== "string") return shape(value, `${path}.`);
      const marks = value.match(/\{\{(?!count\}\})\w+\}\}|<\/?\w+>/g) ?? [];
      return { [path.replace(/_(one|few|other)$/, "_plural")]: marks.sort() };
    }),
  );
}

function pluralForms(texts: Texts, prefix = ""): string[] {
  return Object.entries(texts).flatMap(([key, value]) =>
    typeof value === "string" ? [prefix + key] : pluralForms(value, `${prefix}${key}.`),
  );
}

test("Czech has the same texts as English, with the same placeholders", () => {
  expect(shape(cs)).toEqual(shape(en));
});

test("Czech has every plural form that whole numbers need", () => {
  const keys = new Set(pluralForms(cs));
  const plurals = [...keys].filter((key) => key.endsWith("_other"));
  expect(plurals.length).toBeGreaterThan(0);
  for (const key of plurals)
    for (const form of ["one", "few"]) expect(keys).toContain(key.replace(/other$/, form));
});
