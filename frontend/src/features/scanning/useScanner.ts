import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, errorMessage, type ScannerStatus } from "../../api/client";
import { useServerEvents } from "../../api/events";
import { serverText } from "../../i18n/serverText";
import { drawingHref } from "../../shared/links";

interface Problem {
  message: string;
  details: string | null;
}

/** When the page is expected, on this browser's clock in milliseconds. */
interface Timing {
  since: number;
  expectedSeconds: number;
}

export interface Scanner {
  configured: boolean;
  scanning: boolean;
  /** Null until the scanner has begun. */
  timing: Timing | null;
  problem: Problem | null;
  start: () => Promise<void>;
}

/** Follows scans, and opens the drawing when a scan that was started here is done. */
export function useScanner(): Scanner {
  const { t } = useTranslation();
  const [status, setStatus] = useState<ScannerStatus | null>(null);
  const [timing, setTiming] = useState<Timing | null>(null);
  /** The scan that this page has seen running. Older failures aren't shown again. */
  const [watched, setWatched] = useState<string | null>(null);
  const [started, setStarted] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [refused, setRefused] = useState<string | null>(null);

  const load = useCallback(() => {
    // Without an answer from the app's own server, other parts of the page show the problem
    return api.scanner().then(
      (next) => {
        setStatus(next);
        const { elapsed_seconds: elapsed, expected_seconds: expected } = next.scan ?? {};
        setTiming(
          elapsed != null && expected != null
            ? { since: performance.now() - elapsed * 1000, expectedSeconds: expected }
            : null,
        );
        if (next.scan?.state === "running") {
          setWatched(next.scan.id);
          setRefused(null);
        }
      },
      () => undefined,
    );
  }, []);
  useEffect(() => void load(), [load]);
  useServerEvents("scan", () => void load());

  const scan = status?.scan ?? null;
  const result = scan && scan.id === started ? scan.drawing_id : null;
  useEffect(() => {
    if (result) window.location.hash = drawingHref(result);
  }, [result]);

  async function start() {
    setRefused(null);
    setStarting(true);
    try {
      const { id } = await api.scan();
      setStarted(id);
      setWatched(id);
    } catch (e) {
      setRefused(errorMessage(e));
    }
    await load();
    setStarting(false);
  }

  const failed = scan?.state === "failed" && scan.id === watched ? scan : null;
  const scanning = starting || scan?.state === "running";
  const problem = refused
    ? { message: refused, details: null }
    : failed && {
        message: failed.error ? serverText(failed.error) : t("scanning.failed"),
        details: failed.details,
      };
  return {
    configured: status?.configured ?? false,
    scanning,
    timing,
    problem: scanning ? null : problem,
    start,
  };
}
