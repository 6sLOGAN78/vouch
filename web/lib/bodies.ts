// A small physics engine for the drawn agents: gravity, bouncing, stacking and squashing.
// Each agent is a circle for collisions. A spring flattens it in the direction it was hit, so it looks soft but stays steady.

export interface Body {
  x: number; y: number; vx: number; vy: number; r: number;
  turn: number; spin: number; // lean, and how fast it is changing
  squash: number; squashing: number; axis: number; // how flat, how fast, and in which direction
  held: { x: number; y: number } | null; crouch: number; grounded: boolean;
}
export interface World { width: number; floor: (x: number) => number }

const GRAVITY = 2500;
const STEP = 1 / 120;

export const newBody = (x: number, y: number, r: number): Body => ({
  x, y, r, vx: 0, vy: 0, turn: 0, spin: 0, squash: 0, squashing: 0, axis: Math.PI / 2, held: null, crouch: 0, grounded: false,
});

/** Crouches first, then jumps: the wind-up makes the jump easy to read. */
export function hop(b: Body): void {
  if (b.grounded && !b.held && b.crouch <= 0) { b.crouch = 0.13; b.axis = Math.PI / 2; }
}

function hit(b: Body, nx: number, ny: number, speed: number): void {
  if (speed < 60) return;
  b.axis = Math.atan2(ny, nx);
  b.squashing += Math.min(7.5, speed * 0.0062);
}

function move(b: Body, world: World): void {
  if (b.held) {
    b.vx += ((b.held.x - b.x) * 420 - b.vx * 30) * STEP;
    b.vy += ((b.held.y - b.y) * 420 - b.vy * 30) * STEP;
    b.spin += (b.vx * 0.0011 - b.turn) * 60 * STEP;
  } else b.vy += GRAVITY * STEP;
  if (b.crouch > 0) {
    b.crouch -= STEP;
    b.squashing += (0.2 - b.squash) * 900 * STEP;
    if (b.crouch <= 0) { b.vy = -560 - b.r * 2.4; b.vx += (Math.sin(b.x * 12.9) + b.turn) * 70; b.squashing = -3.2; }
  }
  b.x += b.vx * STEP;
  b.y += b.vy * STEP;
  b.grounded = false;

  // The ground, which may slope.
  const slope = (world.floor(b.x + 2) - world.floor(b.x - 2)) / 4;
  const long = Math.hypot(slope, 1);
  const nx = slope / long, ny = -1 / long;
  const deep = (b.y - world.floor(b.x)) / long + b.r;
  if (deep > 0) {
    b.x += nx * deep; b.y += ny * deep;
    const into = -(b.vx * nx + b.vy * ny);
    if (into > 0) {
      hit(b, nx, ny, into);
      const back = into > 130 ? 1.36 : 1;
      b.vx += nx * into * back; b.vy += ny * into * back;
    }
    const along = b.vx * -ny + b.vy * nx;
    const slower = Math.abs(along) < 26 ? 1 : 3.4 * STEP;
    b.vx += ny * along * slower; b.vy -= nx * along * slower;
    b.spin += along * 0.0016;
    b.grounded = true;
  }
  for (const wall of [0, world.width]) {
    const over = wall === 0 ? b.r - b.x : b.x + b.r - wall;
    if (over <= 0) continue;
    const side = wall === 0 ? 1 : -1;
    b.x += side * over;
    if (b.vx * side < 0) { hit(b, side, 0, Math.abs(b.vx)); b.vx *= -0.5; }
  }

  // Lean back upright, and let the squash ring out.
  b.spin += (-b.turn * 95 - b.spin * 8) * STEP;
  b.turn += b.spin * STEP;
  b.squashing += (-b.squash * 520 - b.squashing * 15) * STEP;
  b.squash = Math.max(-0.2, Math.min(0.3, b.squash + b.squashing * STEP));
}

function meet(a: Body, b: Body): void {
  const dx = b.x - a.x, dy = b.y - a.y, far = Math.hypot(dx, dy) || 0.01, deep = a.r + b.r - far;
  if (deep <= 0) return;
  const nx = dx / far, ny = dy / far, wa = a.held ? 0 : 1 / (a.r * a.r), wb = b.held ? 0 : 1 / (b.r * b.r), all = wa + wb;
  if (all === 0) return;
  a.x -= (nx * deep * wa) / all; a.y -= (ny * deep * wa) / all;
  b.x += (nx * deep * wb) / all; b.y += (ny * deep * wb) / all;
  if (ny > 0.5) a.grounded = true;
  if (ny < -0.5) b.grounded = true;
  const into = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny;
  if (into <= 0) return;
  hit(a, nx, ny, into); hit(b, nx, ny, into);
  const push = (into * (into > 90 ? 1.4 : 1)) / all;
  a.vx -= push * wa * nx; a.vy -= push * wa * ny;
  b.vx += push * wb * nx; b.vy += push * wb * ny;
}

/** Moves everything on by a number of seconds, in equal small steps, so fast and slow computers agree. Returns the time left over. */
export function advance(bodies: Body[], world: World, seconds: number): number {
  let left = Math.min(seconds, 0.05);
  for (; left >= STEP; left -= STEP) {
    for (const b of bodies) move(b, world);
    for (let i = 0; i < bodies.length; i++) for (let j = i + 1; j < bodies.length; j++) meet(bodies[i] as Body, bodies[j] as Body);
  }
  return left;
}

export const asleep = (b: Body): boolean => !b.held && b.crouch <= 0 && b.grounded && Math.hypot(b.vx, b.vy) < 30 && Math.abs(b.squash) < 0.004 && Math.abs(b.squashing) < 0.05 && Math.abs(b.turn) < 0.01;

export function transformOf(b: Body): string {
  const s = b.squash, deg = 180 / Math.PI;
  const x = b.x + Math.cos(b.axis) * b.r * s * -1, y = b.y + Math.sin(b.axis) * b.r * s * (b.axis > 0 ? 1 : -1);
  return `translate3d(${(x - b.r).toFixed(2)}px, ${(y - b.r).toFixed(2)}px, 0) rotate(${(b.axis * deg).toFixed(2)}deg) scale(${(1 - s).toFixed(4)}, ${(1 + s * 0.75).toFixed(4)}) rotate(${((b.turn - b.axis) * deg).toFixed(2)}deg)`;
}
