export function Navigation({ current }: { current: "drawings" | "cutters" }) {
  return (
    <nav>
      <a href="#/" aria-current={current === "drawings" ? "page" : undefined}>
        Drawings
      </a>
      <a href="#/cutters" aria-current={current === "cutters" ? "page" : undefined}>
        Cutters
      </a>
    </nav>
  );
}
