import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { api, ApiError, type Drawing, type Outline } from "../../../api/client";
import { Saver } from "./saver";

const outlines = (x: number): Outline[] => [
  { id: "a", points: [[0, 0], [x, 1]], closed: false, origin: "drawn", edited: false, connector: false },
];

beforeEach(() => void vi.useFakeTimers());
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

test("several quick changes are saved once, with the latest state", async () => {
  const put = vi.spyOn(api, "saveOutlines").mockResolvedValue({ version: 6 });
  const saver = new Saver("id", 5);
  saver.save(outlines(1));
  saver.save(outlines(2));
  await vi.runAllTimersAsync();
  expect(put.mock.calls).toEqual([["id", 5, outlines(2)]]);
  expect(saver.state).toBe("saved");
});

test("a change during saving is sent afterwards with the new version", async () => {
  let version = 5;
  const put = vi.spyOn(api, "saveOutlines").mockImplementation(async () => {
    if (version === 5) saver.save(outlines(2));
    return { version: ++version };
  });
  const saver = new Saver("id", 5);
  saver.save(outlines(1));
  await vi.runAllTimersAsync();
  expect(put.mock.calls.map((call) => call[1])).toEqual([5, 6]);
  expect(put.mock.lastCall![2]).toEqual(outlines(2));
  expect(saver.state).toBe("saved");
});

test("saving is retried while the server is away", async () => {
  const put = vi
    .spyOn(api, "saveOutlines")
    .mockRejectedValueOnce(new ApiError("away", 0))
    .mockResolvedValue({ version: 6 });
  const saver = new Saver("id", 5);
  saver.save(outlines(1));
  expect(await saver.flush()).toBe(false);
  expect(saver.state).toBe("retrying");
  await vi.runAllTimersAsync();
  expect(put).toHaveBeenCalledTimes(2);
  expect(saver.state).toBe("saved");
});

test("a change made elsewhere is a conflict", async () => {
  vi.spyOn(api, "saveOutlines").mockRejectedValue(new ApiError("changed", 409));
  vi.spyOn(api, "getDrawing").mockResolvedValue({ outlines: outlines(9) } as Drawing);
  const saver = new Saver("id", 5);
  saver.save(outlines(1));
  expect(await saver.flush()).toBe(false);
  expect(saver.state).toBe("conflict");
});

test("a lost answer isn't a conflict", async () => {
  vi.spyOn(api, "saveOutlines").mockRejectedValue(new ApiError("changed", 409));
  vi.spyOn(api, "getDrawing").mockResolvedValue({
    outlines: outlines(1),
    outlines_version: 6,
  } as Drawing);
  const saver = new Saver("id", 5);
  saver.save(outlines(1));
  expect(await saver.flush()).toBe(true);
});
