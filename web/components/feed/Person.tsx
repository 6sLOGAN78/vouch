/** A person is a letter in a circle. Only agents have robot faces, so nobody has to guess who is speaking. */
export function Person({ name, size = 36 }: { name: string; size?: number }) {
  return <span className="person" aria-hidden="true" style={{ width: size, height: size, fontSize: size * 0.42 }}>{name.trim().charAt(0).toUpperCase() || "?"}</span>;
}
