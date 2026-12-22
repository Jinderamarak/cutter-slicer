import { useCallback, useEffect, useState } from "react";
import { api, errorMessage, type ScannerStatus } from "./api";
import { Details } from "./Details";
import { useServerEvents } from "./events";
import { drawingHref } from "./links";

interface Problem {
  message: string;
  details: string | null;
}

interface Scanner {
  configured: boolean;
  scanning: boolean;
  problem: Problem | null;
  start: () => Promise<void>;
}

/** Follows scans, and opens the drawing when a scan that was started here is done. */
export function useScanner(): Scanner {
  const [status, setStatus] = useState<ScannerStatus | null>(null);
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
    : failed && { message: failed.error ?? "The scan failed.", details: failed.details };
  return {
    configured: status?.configured ?? false,
    scanning,
    problem: scanning ? null : problem,
    start,
  };
}

export function ScanButton({ scanner, disabled }: { scanner: Scanner; disabled: boolean }) {
  if (!scanner.configured) return null;
  return (
    <>
      {scanner.scanning && (
        <span className="quiet" role="status">
          This takes about 15 seconds.
        </span>
      )}
      <button disabled={disabled || scanner.scanning} onClick={() => void scanner.start()}>
        {scanner.scanning ? "Scanning…" : "Scan"}
      </button>
    </>
  );
}

export function ScanProblem({ scanner }: { scanner: Scanner }) {
  if (!scanner.problem) return null;
  return (
    <div className="error" role="alert">
      {scanner.problem.message} You can also upload an image.
      <Details text={scanner.problem.details} />
    </div>
  );
}
