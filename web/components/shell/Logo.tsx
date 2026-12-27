/** The V sits between four scan brackets that close around it on hover. */
export function Logo() {
  return (
    <svg className="logo-mark" viewBox="0 0 32 32" width="32" height="32" fill="none" aria-hidden="true">
      <path d="M10 10.5 16 22l6-11.5" stroke="var(--color-metal)" strokeWidth="3.4" strokeLinejoin="round" strokeLinecap="round" />
      <g stroke="var(--color-organic)" strokeWidth="2.2" strokeLinecap="square">
        <path className="logo-tl" d="M3 8V3h5" />
        <path className="logo-tr" d="M24 3h5v5" />
        <path className="logo-br" d="M29 24v5h-5" />
        <path className="logo-bl" d="M8 29H3v-5" />
      </g>
    </svg>
  );
}
