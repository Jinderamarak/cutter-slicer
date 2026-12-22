import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { estimateProgress } from "./estimate";
import type { Scanner } from "./useScanner";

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
