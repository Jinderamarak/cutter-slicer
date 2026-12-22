export function Navigation({ current }: { current: "drawings" | "cutters" | "profiles" }) {
  return (
    <nav>
      <a href="#/" aria-current={current === "drawings" ? "page" : undefined}>
        Drawings
      </a>
      <a href="#/cutters" aria-current={current === "cutters" ? "page" : undefined}>
        Cutters
      </a>
      <a href="#/profiles" aria-current={current === "profiles" ? "page" : undefined}>
        Profiles
      </a>
    </nav>
  );
}
