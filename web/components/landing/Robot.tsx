"use client";

import * as React from "react";
import type { BufferGeometry } from "three";
import type { Eyes } from "@/lib/face";
import { useCalm } from "@/lib/motion";
import { steady } from "@/lib/steady";
import { makeHalo } from "./halo";

export interface Mood { eyes: Eyes; glow: string; reading: number }

/** Draws the two eyes on the glass. `open` goes from 0 (shut) to 1. */
function drawEyes(pen: CanvasRenderingContext2D, mood: Mood, open: number, x: number, y: number) {
  const { width: w, height: h } = pen.canvas;
  pen.clearRect(0, 0, w, h);
  pen.fillStyle = "#000"; pen.fillRect(0, 0, w, h);
  for (const side of [-1, 1]) {
    pen.save();
    pen.translate(w / 2 + side * 92 + x * 42, h / 2 + y * 26);
    pen.scale(1, Math.max(0.05, open));
    pen.fillStyle = pen.strokeStyle = pen.shadowColor = mood.glow;
    pen.lineCap = "round";
    for (const blur of [46, 14]) {
      pen.shadowBlur = blur;
      pen.beginPath();
      if (mood.eyes === "bars") pen.roundRect(-15, -34, 30, 68, 15);
      else if (mood.eyes === "wide") pen.roundRect(-33, -15, 66, 30, 15);
      else if (mood.eyes === "dots") pen.arc(0, 0, 25, 0, 7);
      else if (mood.eyes === "scan") { pen.lineWidth = 15; pen.arc(0, 0, 24, 0, 7); pen.stroke(); continue; }
      else { pen.lineWidth = 27; pen.moveTo(-24 * side, -4); pen.lineTo(24 * side, -20 + 34); pen.stroke(); continue; }
      pen.fill();
    }
    pen.restore();
  }
}

/** The face of Vouch, in real 3D. It looks at the pointer, or else reads the words being typed. Push it and it rocks back. */
export function Robot({ mood }: { mood: Mood }) {
  const canvas = React.useRef<HTMLCanvasElement>(null);
  const now = React.useRef(mood);
  const [calm] = useCalm();
  React.useEffect(() => { now.current = mood; }, [mood]);

  React.useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    let stop = () => {}, gone = false;
    const start = async () => {
      const [T, { RoomEnvironment }] = await Promise.all([import("three"), import("three/examples/jsm/environments/RoomEnvironment.js")]);
      if (gone) return;
      const renderer = new T.WebGLRenderer({ canvas: el, alpha: true, antialias: true });
      renderer.toneMapping = T.ACESFilmicToneMapping;
      const scene = new T.Scene(), camera = new T.PerspectiveCamera(26, 1, 0.1, 60);
      const studio = new T.PMREMGenerator(renderer), room = new RoomEnvironment();
      const light = studio.fromScene(room, 0.05);
      scene.environment = light.texture;
      scene.environmentIntensity = 0.3;

      /** A ball pushed towards a box: soft corners and exact shading. */
      const pebble = (a: number, b: number, c: number, n: number): BufferGeometry => {
        const g = new T.SphereGeometry(1, 96, 72), p = g.getAttribute("position"), q = g.getAttribute("normal"), uv = g.getAttribute("uv");
        for (let i = 0; i < p.count; i++) {
          const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
          const r = (Math.abs(x / a) ** n + Math.abs(y / b) ** n + Math.abs(z / c) ** n) ** (-1 / n);
          const slope = (v: number, s: number) => Math.sign(v) * (Math.abs(v * r) ** (n - 1)) / s ** n;
          const nx = slope(x, a), ny = slope(y, b), nz = slope(z, c), long = Math.hypot(nx, ny, nz) || 1;
          p.setXYZ(i, x * r, y * r, z * r); q.setXYZ(i, nx / long, ny / long, nz / long);
          uv.setXY(i, (x * r) / a / 2 + 0.5, (y * r) / b / 2 + 0.5);
        }
        return g;
      };

      const satin = new T.MeshPhysicalMaterial({ color: "#565B70", metalness: 0.72, roughness: 0.36, clearcoat: 0.7, clearcoatRoughness: 0.28 });
      const dark = new T.MeshPhysicalMaterial({ color: "#14161E", metalness: 0.8, roughness: 0.42, clearcoat: 0.4 });
      const page = document.createElement("canvas");
      page.width = 640; page.height = 300;
      const pen = page.getContext("2d");
      const eyes = new T.CanvasTexture(page);
      eyes.colorSpace = T.SRGBColorSpace;
      const glass = new T.MeshPhysicalMaterial({ color: "#020305", roughness: 0.09, metalness: 0.1, clearcoat: 1, clearcoatRoughness: 0.04, emissive: "#ffffff", emissiveMap: eyes, emissiveIntensity: 1.45 });
      const ring = new T.MeshBasicMaterial({ color: "#8F9AFF" });

      const head = new T.Group(), all = new T.Group();
      head.add(new T.Mesh(pebble(1.3, 1, 1.04, 3), satin));
      const visor = new T.Mesh(pebble(1.08, 0.53, 1, 3.6), glass);
      visor.position.set(0, 0.02, 0.13);
      head.add(visor);
      for (const side of [-1, 1]) {
        const ear = new T.Mesh(new T.CylinderGeometry(0.33, 0.37, 0.2, 64), dark);
        ear.rotation.z = Math.PI / 2; ear.position.set(side * 1.32, 0, 0);
        const glow = new T.Mesh(new T.TorusGeometry(0.21, 0.018, 16, 64), ring);
        glow.rotation.y = Math.PI / 2; glow.position.set(side * 1.425, 0, 0);
        head.add(ear, glow);
      }
      const neck = new T.Mesh(new T.CylinderGeometry(0.42, 0.5, 0.7, 48), dark);
      neck.position.y = -1.15;
      const chest = new T.Mesh(pebble(2.05, 0.95, 0.95, 2.7), satin);
      chest.position.y = -2.2;
      const { halo, uniforms, dispose } = makeHalo(T, innerWidth < 700 ? 2600 : 7500);
      halo.position.y = -0.28;
      all.add(head, neck, chest, halo);
      scene.add(all);

      const lamp = (colour: string, power: number, x: number, y: number, z: number) => { const l = new T.DirectionalLight(colour, power); l.position.set(x, y, z); scene.add(l); return l; };
      lamp("#5F7BFF", 8, -4.5, 1.2, -2.8); lamp("#FFF0DC", 13, 3.2, 3.4, -2.6); lamp("#A9BCFF", 4, 0, 5, -3); lamp("#FFFFFF", 0.7, 2.6, 3, 4);

      let small = false, sharp = 1;
      const size = () => {
        const w = el.clientWidth, h = el.clientHeight;
        renderer.setPixelRatio(sharp);
        renderer.setSize(w, h, false);
        camera.aspect = w / h; small = w < 700;
        camera.position.z = small ? 15.5 : 12.2; uniforms.dot.value = sharp; halo.scale.setScalar(small ? 0.72 : 1);
        camera.updateProjectionMatrix();
      };
      const check = steady((s) => { sharp = s; size(); });
      const resized = new ResizeObserver(() => { size(); if (calm) draw(0); });

      // Springs give the head weight: it follows, overshoots a little and settles.
      const at = { x: 0, y: 0, vx: 0, vy: 0 };
      const pointer = { x: 0, y: 0, when: -9999 };
      let frame = 0, onScreen = true, last = 0;
      const draw = (ms: number) => {
        const seconds = Math.max(0, Math.min(0.04, (ms - last) / 1000)); last = ms; check(ms); // never backwards: a woken frame can carry an older time
        const t = ms / 1000, m = now.current;
        const watching = ms - pointer.when < 2600;
        const wantY = watching ? pointer.x * 0.62 : -0.3 + m.reading * 0.6, wantX = watching ? pointer.y * 0.34 : 0.2;
        const gone_ = Math.min(1, scrollY / innerHeight);
        for (let i = 0; i < 2; i++) {
          at.vx += ((wantX + gone_ * 0.35 - at.x) * 46 - at.vx * 8.4) * (seconds / 2); at.x += at.vx * (seconds / 2);
          at.vy += ((wantY - at.y) * 46 - at.vy * 8.4) * (seconds / 2); at.y += at.vy * (seconds / 2);
        }
        head.rotation.set(at.x, at.y, -at.vy * 0.05 + Math.sin(t * 0.7) * 0.012);
        head.position.y = calm ? 0 : Math.sin(t * 1.3) * 0.035;
        chest.rotation.y = at.y * 0.24;
        chest.position.y = -2.2 + (calm ? 0 : Math.sin(t * 1.3 - 0.6) * 0.018);
        all.position.y = (small ? -0.35 : -0.55) - gone_ * 0.9;
        const beat = t % 4.4, open = calm ? 1 : beat < 0.16 ? Math.abs(beat - 0.08) / 0.08 : 1;
        if (pen) drawEyes(pen, m, open, at.y * 0.9, -at.x * -0.7);
        eyes.needsUpdate = true;
        ring.color.lerp(tint.set(m.glow), 0.08);
        uniforms.time.value = t; uniforms.tint.value.copy(ring.color);
        halo.rotation.set(0.36 + at.x * 0.16 + Math.sin(t * 0.23) * 0.025, 0, -0.15 - at.y * 0.09 + Math.sin(t * 0.31) * 0.02);
        renderer.render(scene, camera);
        frame = onScreen && !document.hidden && !calm ? requestAnimationFrame(draw) : 0;
      };
      const tint = new T.Color();
      const wake = () => { if (!frame && onScreen) { last = performance.now(); frame = requestAnimationFrame(draw); } };
      resized.observe(el);
      const watch = new IntersectionObserver(([e]) => { onScreen = Boolean(e?.isIntersecting); wake(); });
      watch.observe(el);
      const move = (e: PointerEvent) => { if (e.pointerType === "mouse") { pointer.x = (e.clientX / innerWidth - 0.5) * 2; pointer.y = (e.clientY / innerHeight - 0.55) * 2; pointer.when = performance.now(); } };
      const push = (e: PointerEvent) => { const r = el.getBoundingClientRect(); at.vy += ((e.clientX - r.left) / r.width - 0.5) * -26; at.vx -= 3.4; };
      addEventListener("pointermove", move, { passive: true });
      el.addEventListener("pointerdown", push);
      document.addEventListener("visibilitychange", wake);
      draw(performance.now());
      el.dataset.ready = "";
      stop = () => {
        cancelAnimationFrame(frame); watch.disconnect(); resized.disconnect();
        removeEventListener("pointermove", move); el.removeEventListener("pointerdown", push); document.removeEventListener("visibilitychange", wake);
        scene.traverse((o) => { if (o instanceof T.Mesh) (o.geometry as BufferGeometry).dispose(); });
        dispose();
        for (const x of [satin, dark, glass, ring, eyes, light, studio, renderer]) x.dispose();
      };
    };
    start().catch(() => { /* no 3D on this computer: the headline and the prompt stand on their own */ });
    return () => { gone = true; stop(); };
  }, [calm]);

  return <canvas ref={canvas} className="robot" aria-hidden="true" />;
}
