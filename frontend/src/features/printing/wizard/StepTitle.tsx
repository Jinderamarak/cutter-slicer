import { type ReactNode, useEffect, useRef } from "react";

/** Takes the focus at each step, so that it is read out and Enter doesn't press anything. */
export function StepTitle({ children }: { children: ReactNode }) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);
  return (
    <h2 id="wizard-title" ref={title} tabIndex={-1}>
      {children}
    </h2>
  );
}
