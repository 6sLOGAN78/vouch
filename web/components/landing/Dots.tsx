"use client";

import * as React from "react";
import { useCalm } from "@/lib/motion";


/** Where each agent sits on the globe, as directions from its centre. */
export const PLACES: [number, number, number][] = Array.from({ length: 9 }, (_, i) => {
  const y = 0.72 - (i / 8) * 1.3;
  const a = i * 2.4 + 0.5;
  const r = Math.sqrt(1 - y * y);
  return [Math.cos(a) * r, y, Math.sin(a) * r];
});
const RADIUS = 2.35;

const VERTEX = /* glsl */ `
  attribute vec3 globe; attribute float seed, land;
  uniform float time, morph, scale; varying float glow; varying float tone;
  void main() {
    vec3 wave = position;
    float swell = sin(wave.x * .55 + time * .7) * .34 + sin(wave.z * .8 - time * .5 + wave.x * .2) * .3;
    wave.y += swell;
    float k = smoothstep(0., 1., clamp(morph * 1.7 - seed * .7, 0., 1.));
    vec3 ball = globe * ${RADIUS.toFixed(2)};
    vec3 p = mix(wave, ball, k);
    float flight = sin(k * 3.14159);
    p += vec3(sin(seed * 40. + time), cos(seed * 57.), sin(seed * 73.)) * flight * 1.1;
    vec4 seen = modelViewMatrix * vec4(p, 1.);
    vec3 n = normalize(normalMatrix * normalize(globe));
    float front = mix(1., smoothstep(-.35, .75, n.z), k);
    glow = mix(smoothstep(-.7, .8, swell) * smoothstep(-19., -5., seen.z), .05 + front * mix(.34, 1., land), k);
    tone = mix(seed, land, k);
    gl_Position = projectionMatrix * seen;
    gl_PointSize = scale * mix(1.15, mix(.8, 1.95, land), k) * (1. + seed * mix(.8, .1, k)) * (13. / -seen.z);
  }`;
const FRAGMENT = /* glsl */ `
  uniform vec3 near, far; varying float glow; varying float tone;
  void main() {
    float d = length(gl_PointCoord - .5);
    if (d > .5) discard;
    gl_FragColor = vec4(mix(far, near, step(.8, tone)), glow * smoothstep(.5, .34, d));
  }`;

/** Tells whether a direction from the globe's centre points at land. Without the picture every dot is land, which still looks right. */
async function readLand(): Promise<(x: number, y: number, z: number) => boolean> {
  try {
    const picture = new Image();
    picture.src = "/earth/water.png";
    await picture.decode();
    const page = document.createElement("canvas");
    page.width = 360; page.height = 180;
    const pen = page.getContext("2d");
    if (!pen) return () => true;
    pen.drawImage(picture, 0, 0, 360, 180);
    const { data } = pen.getImageData(0, 0, 360, 180);
    return (x, y, z) => {
      const across = Math.floor(((Math.atan2(-z, x) / Math.PI + 1) / 2) * 360) % 360, down = Math.min(179, Math.floor((Math.acos(y) / Math.PI) * 180));
      return (data[(down * 360 + across) * 4] ?? 0) < 128;
    };
  } catch { return () => true; }
}

/** A sea of dots that flies up and becomes a globe. One canvas serves the hero and the network section. */
export function Dots({ agents }: { agents: React.RefObject<HTMLElement | null> }) {
  const [calm] = useCalm();
  const canvas = React.useRef<HTMLCanvasElement>(null);

  React.useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    let stop = () => {};
    let gone = false;
    void Promise.all([import("three"), readLand()]).then(([T, isLand]) => {
      if (gone) return;
      const small = innerWidth < 760;
      let renderer: InstanceType<typeof T.WebGLRenderer>;
      try { renderer = new T.WebGLRenderer({ canvas: el, alpha: true, antialias: false, powerPreference: "low-power" }); }
      catch { return; } // no 3D on this computer: the band stays plain and everything else still works
      const scene = new T.Scene();
      const camera = new T.PerspectiveCamera(42, 1, 0.1, 60);
      camera.position.set(0, 0.35, 9);

      const across = small ? 84 : 150, deep = small ? 60 : 84, count = across * deep;
      const wave = new Float32Array(count * 3), globe = new Float32Array(count * 3), seed = new Float32Array(count), land = new Float32Array(count);
      for (let i = 0; i < count; i++) {
        const x = i % across, z = Math.floor(i / across);
        wave.set([(x / (across - 1) - 0.5) * 24, -2.1, 4 - (z / (deep - 1)) * 15], i * 3);
        const y = 1 - (2 * (i + 0.5)) / count, a = i * 2.399963, r = Math.sqrt(1 - y * y);
        globe.set([Math.cos(a) * r, y, Math.sin(a) * r], i * 3);
        land[i] = isLand(Math.cos(a) * r, y, Math.sin(a) * r) ? 1 : 0;
        seed[i] = (Math.sin(i * 12.9898) * 43758.5453) % 1;
        seed[i] = Math.abs(seed[i] ?? 0);
      }
      const shape = new T.BufferGeometry();
      shape.setAttribute("position", new T.BufferAttribute(wave, 3));
      shape.setAttribute("globe", new T.BufferAttribute(globe, 3));
      shape.setAttribute("land", new T.BufferAttribute(land, 1));
      shape.setAttribute("seed", new T.BufferAttribute(seed, 1));
      const paint = new T.ShaderMaterial({
        vertexShader: VERTEX, fragmentShader: FRAGMENT, transparent: true, depthWrite: false,
        uniforms: { time: { value: 0 }, morph: { value: 0 }, scale: { value: 1 }, near: { value: new T.Color("#ffffff") }, far: { value: new T.Color("#7f8cff") } },
      });
      const cloud = new T.Points(shape, paint);
      cloud.frustumCulled = false;
      const world = new T.Group();
      world.add(cloud);
      scene.add(world);

      // Jobs travelling between agents: each line draws itself, then lets go.
      const lines = Array.from({ length: 6 }, (_, i) => {
        const a = new T.Vector3(...(PLACES[i] ?? [0, 1, 0])), b = new T.Vector3(...(PLACES[(i * 4 + 3) % PLACES.length] ?? [1, 0, 0]));
        const middle = a.clone().add(b).normalize().multiplyScalar(RADIUS * (1.12 + a.distanceTo(b) * 0.2));
        const curve = new T.QuadraticBezierCurve3(a.multiplyScalar(RADIUS), middle, b.multiplyScalar(RADIUS));
        const line = new T.Line(new T.BufferGeometry().setFromPoints(curve.getPoints(60)), new T.LineBasicMaterial({ color: "#a9b2ff", transparent: true, opacity: 0 }));
        world.add(line);
        return { line, wait: i * 0.9 };
      });

      const size = () => {
        const w = el.clientWidth, h = el.clientHeight;
        const ratio = Math.min(devicePixelRatio, small ? 1.5 : 1.75);
        renderer.setPixelRatio(ratio);
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.position.z = w / h < 0.8 ? 12.5 : 9;
        camera.updateProjectionMatrix();
        paint.uniforms.scale!.value = ratio * (h / 900) * 1.55;
      };
      size();
      const resized = new ResizeObserver(size);
      resized.observe(el);

      const pointer = { x: 0, y: 0 };
      const lean = { x: 0, y: 0 };
      const point = (e: PointerEvent) => { pointer.x = e.clientX / innerWidth - 0.5; pointer.y = e.clientY / innerHeight - 0.5; };
      if (!calm) addEventListener("pointermove", point, { passive: true });

      const section = document.querySelector<HTMLElement>(".network");
      const spot = new T.Vector3(), facing = new T.Vector3();
      let lastMs = 0, turned = 0, before = 0, morph = 0, shift = 0, frame = 0, onScreen = true;
      const draw = (ms: number) => {
        const t = calm ? 4 : ms / 1000;
        // Everything follows from where the network section is now, so it is right after a reload or a jump too.
        const top = section ? section.getBoundingClientRect().top / innerHeight : 9;
        const wantMorph = Math.min(1, Math.max(0, (1.32 - top) / 0.32)), wantShift = Math.min(1, Math.max(0, (1 - top) / 0.6)), spin = Math.min(1, Math.max(0, -top / 1.3));
        if (morph > 0.5) turned += Math.min(0.1, t - before) * 0.1; // it starts with India and Africa in view
        before = t;
        const step = calm ? 1 : 1 - Math.exp(-Math.min(0.1, (ms - lastMs) / 1000) * 7); // the same pace on every screen
        lastMs = ms;
        morph += (wantMorph - morph) * step;
        shift += (wantShift - shift) * step;
        lean.x += (pointer.x - lean.x) * 0.05; lean.y += (pointer.y - lean.y) * 0.05;
        paint.uniforms.time!.value = t; paint.uniforms.morph!.value = morph;
        const wide = camera.aspect > 1.1;
        const half = Math.tan((camera.fov * Math.PI) / 360) * camera.position.z * camera.aspect; // half of the width we can see
        world.position.set(wide ? shift * Math.min(half * 0.5, half - 2.6) : 0, wide ? 0 : shift * 2.5, 0);
        world.rotation.set(lean.y * 0.12 + morph * 0.18, lean.x * 0.16 + morph * (-2.7 + turned + spin * 1.6), 0);
        for (const { line, wait } of lines) {
          const part = ((t * 0.32 + wait) % 2.4);
          line.geometry.setDrawRange(Math.floor(Math.max(0, part - 1) * 61), Math.ceil(Math.min(1, part) * 61));
          line.material.opacity = Math.max(0, morph * 1.6 - 0.6) * 0.75;
        }
        renderer.render(scene, camera);
        const box = agents.current;
        if (box) {
          const show = Math.max(0, morph * 3 - 2);
          for (const [i, face] of [...box.children].entries()) {
            spot.set(...(PLACES[i] ?? [0, 0, 1])).multiplyScalar(RADIUS * 1.03).applyEuler(world.rotation).add(world.position);
            facing.copy(spot).sub(world.position).normalize();
            const front = Math.min(1, Math.max(0, (facing.z + 0.05) * 4)) * show;
            spot.project(camera);
            const s = (face as HTMLElement).style;
            s.transform = `translate(${((spot.x + 1) / 2) * el.clientWidth}px, ${((1 - spot.y) / 2) * el.clientHeight}px) translate(-50%, -50%) scale(${(0.55 + facing.z * 0.45) * (0.6 + show * 0.4)})`;
            s.opacity = String(front);
            s.zIndex = String(Math.round(facing.z * 10) + 10);
            s.visibility = front < 0.05 ? "hidden" : "visible";
          }
        }
        if (onScreen && !document.hidden && !calm) frame = requestAnimationFrame(draw);
      };
      const wake = () => { cancelAnimationFrame(frame); if (onScreen && !document.hidden) frame = requestAnimationFrame(draw); };
      const watch = new IntersectionObserver(([e]) => { onScreen = Boolean(e?.isIntersecting); wake(); });
      watch.observe(el);
      document.addEventListener("visibilitychange", wake);
      if (calm) addEventListener("scroll", wake, { passive: true });
      el.dataset.ready = "";

      stop = () => {
        cancelAnimationFrame(frame); watch.disconnect(); resized.disconnect();
        removeEventListener("pointermove", point); removeEventListener("scroll", wake); document.removeEventListener("visibilitychange", wake);
        shape.dispose(); paint.dispose();
        for (const { line } of lines) { line.geometry.dispose(); line.material.dispose(); }
        renderer.dispose();
      };
    });
    return () => { gone = true; stop(); };
  }, [agents, calm]);

  return <canvas ref={canvas} className="dots" aria-hidden="true" />;
}
