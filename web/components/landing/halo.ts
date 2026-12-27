import type * as Three from "three";

const TINT = `
uniform vec3 tint; uniform float time;
// Light runs around the ring in long arcs, brighter on the side near the sun.
float arcs(float a) { return .28 + pow(.5 + .5 * cos(a - time * .55), 5.) * 1.5 + pow(.5 + .5 * cos(a * 2. + time * .32 + 1.7), 8.) * .8; }
vec3 hue(float a, float r) { vec3 c = mix(tint, vec3(.42, .58, 1.), smoothstep(2.3, 5.2, r)); return mix(c, vec3(.8, .84, 1.), .6 * pow(.5 + .5 * cos(a - .75), 4.)); }`;

/** A ring like Saturn's around the robot: fine lines of light, with thousands of grains that move faster near the middle. */
export function makeHalo(T: typeof Three, grains: number) {
  const uniforms = { time: { value: 0 }, tint: { value: new T.Color("#8F9AFF") }, dot: { value: 1 } };
  const look = { uniforms, transparent: true, depthWrite: false, blending: T.AdditiveBlending };
  const disc = new T.Mesh(new T.RingGeometry(1.95, 5.6, 220, 1), new T.ShaderMaterial({
    ...look, side: T.DoubleSide,
    vertexShader: "varying vec2 at; void main() { at = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
    fragmentShader: `varying vec2 at; ${TINT}
      float hash(float n) { return fract(sin(n * 91.7) * 43758.5); }
      float lines(float r) { float i = floor(r), f = fract(r); return mix(hash(i), hash(i + 1.), f * f * (3. - 2. * f)); }
      void main() {
        float r = length(at), a = atan(-at.y, at.x);
        float fine = lines(r * 46.) * .55 + lines(r * 15. + 9.) * .6;
        float body = smoothstep(1.98, 2.3, r) * smoothstep(5.55, 3.7, r) * (1. - .92 * smoothstep(.13, .03, abs(r - 3.32))) * (1. - .7 * smoothstep(.07, .01, abs(r - 4.2)));
        float light = pow(fine, 2.2) * body * arcs(a) * .42;
        gl_FragColor = vec4(hue(a, r) * light, light * .5);
      }`,
  }));
  disc.rotation.x = -Math.PI / 2;

  const place = new Float32Array(grains * 3), own = new Float32Array(grains * 2);
  for (let i = 0; i < grains; i++) {
    const r = 2.05 + Math.random() ** 1.4 * 3.9;
    place.set([r, Math.random() * Math.PI * 2, (Math.random() + Math.random() - 1) * 0.07 * r], i * 3);
    own.set([Math.random() ** 6, Math.random()], i * 2);
  }
  const shape = new T.BufferGeometry();
  shape.setAttribute("position", new T.BufferAttribute(place, 3));
  shape.setAttribute("own", new T.BufferAttribute(own, 2));
  const dust = new T.Points(shape, new T.ShaderMaterial({
    ...look,
    vertexShader: `attribute vec2 own; uniform float dot; varying vec4 paint; ${TINT}
      void main() {
        float r = position.x, a = position.y + time * 1.1 / pow(r, 1.5);
        vec4 p = modelViewMatrix * vec4(cos(a) * r, position.z, sin(a) * r, 1.);
        gl_Position = projectionMatrix * p;
        gl_PointSize = dot * (1.5 + own.x * 6.) * 11. / -p.z;
        float twinkle = .6 + .4 * sin(time * (1. + own.y * 3.) + own.y * 40.);
        paint = vec4(mix(hue(a, r), vec3(1.), .25 + own.x * .5), (.25 + own.x) * twinkle * min(1.6, .35 + arcs(a) * .7) * smoothstep(6., 4.4, r) * .6);
      }`,
    fragmentShader: "varying vec4 paint; void main() { float d = length(gl_PointCoord - .5) * 2.; float l = smoothstep(1., .1, d); gl_FragColor = vec4(paint.rgb, paint.a * l * l); }",
  }));
  dust.frustumCulled = false;

  const halo = new T.Group();
  halo.add(disc, dust);
  return {
    halo, uniforms,
    dispose: () => { for (const x of [disc, dust]) { x.geometry.dispose(); (x.material as Three.Material).dispose(); } },
  };
}
