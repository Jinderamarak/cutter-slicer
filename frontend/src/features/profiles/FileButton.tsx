import { useRef } from "react";

interface FileButtonProps {
  label: string;
  description: string;
  disabled: boolean;
  onFile: (file: File) => void;
}

export function FileButton({ label, description, disabled, onFile }: FileButtonProps) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" disabled={disabled} onClick={() => input.current?.click()}>
        {label}
      </button>
      <input
        ref={input}
        type="file"
        accept=".ini"
        aria-label={description}
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onFile(file);
          event.target.value = "";
        }}
      />
    </>
  );
}
