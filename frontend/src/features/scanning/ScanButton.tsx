import { useTranslation } from "react-i18next";
import type { Scanner } from "./useScanner";

export function ScanButton({ scanner, disabled }: { scanner: Scanner; disabled: boolean }) {
  const { t } = useTranslation();
  if (!scanner.configured) return null;
  return (
    <button disabled={disabled || scanner.scanning} onClick={() => void scanner.start()}>
      {scanner.scanning ? t("scanning.scanning") : t("scanning.scan")}
    </button>
  );
}
