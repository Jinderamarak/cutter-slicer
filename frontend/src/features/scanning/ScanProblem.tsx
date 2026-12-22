import { useTranslation } from "react-i18next";
import { Details } from "../../shared/Details";
import type { Scanner } from "./useScanner";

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
