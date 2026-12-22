interface OptionsProps<T> {
  label: string;
  options: { key: T; text: string }[];
  picked: T | null;
  onPick(key: T): void;
}

export function Options<T extends string | number>({ label, options, picked, onPick }: OptionsProps<T>) {
  return (
    <div role="group" aria-label={label}>
      <h3>{label}</h3>
      <div className="row">
        {options.map(({ key, text }) => (
          <button key={key} aria-pressed={key === picked} onClick={() => onPick(key)}>
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}
