/** The technical cause of a problem, to expand. */
export function Details({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <details>
      <summary>Technical details</summary>
      <pre>{text}</pre>
    </details>
  );
}
