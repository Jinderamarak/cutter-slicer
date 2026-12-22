export function Navigation({ current }: { current: "drawings" | "cutters" | "prints" | "profiles" }) {
  return (
    <nav>
      <a href="#/" aria-current={current === "drawings" ? "page" : undefined}>
        Drawings
      </a>
      <a href="#/cutters" aria-current={current === "cutters" ? "page" : undefined}>
        Cutters
      </a>
      <a href="#/prints" aria-current={current === "prints" ? "page" : undefined}>
        Prints
      </a>
      <a href="#/profiles" aria-current={current === "profiles" ? "page" : undefined}>
        Profiles
      </a>
    </nav>
  );
}
