/** How far something of a known usual duration should be. It never claims to be finished. */
export function estimateProgress(elapsed: number, expected: number) {
  const left = Math.ceil(expected - elapsed);
  return {
    percent: Math.min(95, Math.max(0, (100 * elapsed) / expected)),
    text: left > 0 ? `About ${left} s left (estimate)` : "Almost done…",
  };
}
