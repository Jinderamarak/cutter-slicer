interface DownloadProps {
  href: string;
  disabled: boolean;
  children: string;
}

export function Download({ href, disabled, children }: DownloadProps) {
  if (disabled) return <button disabled>{children}</button>;
  return (
    <a className="button" href={href} download>
      {children}
    </a>
  );
}
