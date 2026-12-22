import { afterEach, expect, test } from "vitest";
import i18n from "./i18n";
import { serverText } from "./serverText";

afterEach(() => i18n.changeLanguage("en"));

const range = {
  code: "parameterRange" as const,
  params: {
    name: { code: "bladeThickness" as const, params: {}, text: "Blade thickness" },
    min: 0.6,
    max: 3,
  },
  text: "Blade thickness must be between 0.6 and 3 mm.",
};

test("the server's own text is used in English", () => {
  expect(serverText(range)).toBe(range.text);
});

test("a message and the message inside it are translated", async () => {
  await i18n.changeLanguage("cs");
  expect(serverText(range)).toBe("Tloušťka čepele musí být od 0,6 do 3 mm.");
});

test("a message without a code stays as it is", async () => {
  await i18n.changeLanguage("cs");
  expect(serverText({ code: null, params: {}, text: "Old {{text}}" })).toBe("Old {{text}}");
});

test("PrusaSlicer's own words aren't taken for placeholders", async () => {
  await i18n.changeLanguage("cs");
  const output = "bad {{output}} $t(notFound)";
  expect(serverText({ code: "slicerReported", params: { output }, text: "" })).toBe(
    `PrusaSlicer hlásí: ${output}`,
  );
});
