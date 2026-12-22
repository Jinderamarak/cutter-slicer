import { lazy, type ReactNode, Suspense } from "react";
import type { Preview } from "./api";
import { formatMm } from "./links";

// three.js is large, so it is only loaded where a model is shown
const ModelView = lazy(() => import("./ModelView"));

interface Props {
  back: { href: string; label: string };
  title: string;
  status?: ReactNode;
  preview: Preview | null;
  loading: boolean;
  children: ReactNode;
}

/** The layout for looking at a cutter: the model, and a side panel. */
export function CutterWorkspace({ back, title, status, preview, loading, children }: Props) {
  return (
    <div className="editor">
      <header>
        <a href={back.href}>← {back.label}</a>
        <h1>{title}</h1>
        {status}
      </header>
      <div className="workspace">
        <Suspense>
          <ModelView stl={preview?.stl ?? null} />
        </Suspense>
        {loading && (
          <p className="busy" role="status">
            Making the model…
          </p>
        )}
      </div>
      <aside>{children}</aside>
    </div>
  );
}

export function PreviewInfo({ preview, error }: { preview: Preview | null; error: string | null }) {
  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  if (!preview) return null;
  return (
    <>
      <div>
        <p className="size">
          {formatMm(preview.width_mm)} × {formatMm(preview.height_mm)} mm
        </p>
        <p className="hint">Size of the cut piece</p>
      </div>
      {preview.warnings.map((warning) => (
        <p key={warning} className="warning">
          {warning}
        </p>
      ))}
    </>
  );
}
