import { useTranslation } from "react-i18next";

interface Props {
  /** Around the middle of the canvas */
  onZoom(factor: number): void;
  onFit(): void;
}

export function ZoomButtons({ onZoom, onFit }: Props) {
  const { t } = useTranslation();
  return (
    <div className="zoom" onPointerDown={(event) => event.stopPropagation()}>
      <button aria-label={t("editor.zoomIn")} onClick={() => onZoom(1.5)}>
        +
      </button>
      <button aria-label={t("editor.zoomOut")} onClick={() => onZoom(1 / 1.5)}>
        −
      </button>
      <button onClick={onFit}>{t("editor.zoomFit")}</button>
    </div>
  );
}
