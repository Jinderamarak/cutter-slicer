import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, errorMessage, type ScannerStatus } from "./api";
import { Details } from "./Details";
import { estimateProgress } from "./estimate";
import { useServerEvents } from "./events";
import { drawingHref } from "./links";
import { serverText } from "./serverText";

interface Problem {
  message: string;
  details: string | null;
}

/** When the page is expected, on this browser's clock in milliseconds. */
interface Timing {
  since: number;
  expectedSeconds: number;
}

interface Scanner {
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

export function ScanButton({ scanner, disabled }: { scanner: Scanner; disabled: boolean }) {
  const { t } = useTranslation();
  if (!scanner.configured) return null;
  return (
    <button disabled={disabled || scanner.scanning} onClick={() => void scanner.start()}>
      {scanner.scanning ? t("scanning.scanning") : t("scanning.scan")}
    </button>
  );
}

export function ScanProgress({ scanner }: { scanner: Scanner }) {
  const { t } = useTranslation();
  const { scanning, timing } = scanner;
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!timing) return;
    setNow(performance.now());
    const timer = window.setInterval(() => setNow(performance.now()), 200);
    return () => window.clearInterval(timer);
  }, [timing]);

  if (!scanning) return null;
  const estimate =
    timing && estimateProgress((now - timing.since) / 1000, timing.expectedSeconds);
  return (
    <div className="scan-progress">
      {/* Without a value, the bar shows that something is going on */}
      <progress aria-label={t("scanning.progress")} max={100} value={estimate?.percent} />
      <p className="quiet">
        <span role="status">{estimate ? t("scanning.running") : t("scanning.waiting")}</span>{" "}
        {estimate?.text}
      </p>
    </div>
  );
}

export function ScanProblem({ scanner }: { scanner: Scanner }) {
  const { t } = useTranslation();
  if (!scanner.problem) return null;
  return (
    <div className="error" role="alert">
      {scanner.problem.message} {t("scanning.uploadInstead")}
      <Details text={scanner.problem.details} />
    </div>
  );
}
