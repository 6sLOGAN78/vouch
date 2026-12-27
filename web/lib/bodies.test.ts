import { describe, expect, it } from "vitest";
import { advance, hop, newBody } from "./bodies";

const world = { width: 400, floor: () => 300 };
const run = (bodies: ReturnType<typeof newBody>[], seconds: number) => { for (let t = 0; t < seconds; t += 1 / 60) advance(bodies, world, 1 / 60 + 0.0001); };

describe("the agents' physics", () => {
  it("falls, squashes and comes to rest on the ground", () => {
    const b = newBody(200, 0, 30);
    let flattest = 0;
    for (let t = 0; t < 3; t += 1 / 60) { advance([b], world, 1 / 60 + 0.0001); flattest = Math.max(flattest, b.squash); }
    expect(flattest).toBeGreaterThan(0.05);
    expect(b.y).toBeCloseTo(270, 0);
    expect(Math.abs(b.vy)).toBeLessThan(30);
  });
  it("never leaves two agents inside each other, or outside the walls", () => {
    const bodies = Array.from({ length: 8 }, (_, i) => newBody(60 + i * 35, -i * 80, 30));
    run(bodies, 6);
    for (const [i, a] of bodies.entries()) {
      expect(a.x).toBeGreaterThanOrEqual(28); expect(a.x).toBeLessThanOrEqual(372);
      for (const b of bodies.slice(i + 1)) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(52);
    }
  });
  it("jumps from the ground only", () => {
    const b = newBody(200, 270, 30);
    run([b], 0.2); hop(b);
    let top = b.y;
    for (let t = 0; t < 1; t += 1 / 60) { advance([b], world, 1 / 60 + 0.0001); top = Math.min(top, b.y); }
    expect(top).toBeLessThan(230);
  });
});
