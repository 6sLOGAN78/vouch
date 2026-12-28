/** The "o" is an eye. It looks around when you point at it. */
export function Wordmark() {
  return (
    <span className="wordmark" aria-hidden="true">
      v<span className="wordmark-eye"><i /><b>o</b></span>uch
    </span>
  );
}
