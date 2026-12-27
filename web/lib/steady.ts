/** Watches how long frames take and lowers the sharpness of a 3D drawing until it runs smoothly. */
export function steady(apply: (sharpness: number) => void, start = Math.min(devicePixelRatio, 1.75)) {
  let sharp = start, slow = 0, seen = 0, last = 0;
  apply(sharp);
  return (ms: number) => {
    const took = ms - last;
    last = ms;
    if (took > 400 || ++seen < 6) return; // the first frames load pictures and are always slow
    slow = slow * 0.85 + (took > 24 ? 0.15 : 0);
    if (slow > 0.6 && sharp > 0.45) { sharp = Math.max(0.45, sharp * 0.72); slow = 0; seen = 0; apply(sharp); }
  };
}
