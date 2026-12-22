import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type Drawing, errorMessage } from "../../api/client";
import { Editor } from "./Editor";

/** Savers of editors that were left while still saving, so that reopening waits for them. */
const leaving = new Map<string, Promise<unknown>>();

export function EditorPage({ id }: { id: string }) {
  const { t } = useTranslation();
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    void (leaving.get(id) ?? Promise.resolve())
      .then(() => api.getDrawing(id))
      .then(
        (loaded) => !stale && setDrawing(loaded),
        (e) => !stale && setError(errorMessage(e)),
      );
    const element = new Image();
    element.onload = () => !stale && setImage(element);
    element.src = api.imageUrl(id);
    return () => {
      stale = true;
    };
  }, [id]);

  if (drawing) return <Editor initial={drawing} image={image} leaving={leaving} />;
  return (
    <main className="library">
      <a href="#/">← {t("editor.back")}</a>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : (
        <p className="quiet">{t("editor.loading")}</p>
      )}
    </main>
  );
}
