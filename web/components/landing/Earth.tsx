"use client";

import * as React from "react";
import { useCalm } from "@/lib/motion";
import { steady } from "@/lib/steady";

const VERTEX = /* glsl */ `
  varying vec2 place; varying vec3 out_, eye;
  void main() {
    place = uv; out_ = normalize(mat3(modelMatrix) * normal);
    vec4 w = modelMatrix * vec4(position, 1.); eye = normalize(cameraPosition - w.xyz);
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;
const GROUND = /* glsl */ `
  uniform sampler2D day, night; uniform vec3 sun; varying vec2 place; varying vec3 out_, eye;
  void main() {
    vec3 n = normalize(out_); float light = dot(n, sun), lit = smoothstep(-.12, .32, light);
    vec3 land = texture2D(day, place).rgb, city = texture2D(night, place).rgb;
    float sea = smoothstep(.02, .16, land.b - land.r);
    float shine = pow(max(dot(reflect(-sun, n), eye), 0.), 22.) * sea * .5;
    vec3 c = land * (.03 + lit * 1.45) + vec3(1., .9, .75) * shine * lit;
    c += pow(city, vec3(1.35)) * vec3(1.9, 1.45, .95) * (1. - smoothstep(-.18, .12, light));
    float rim = pow(1. - max(dot(n, eye), 0.), 2.6);
    c += vec3(.3, .55, 1.) * rim * (.12 + lit * 1.15);
    gl_FragColor = vec4(c, 1.);
    #include <colorspace_fragment>
  }`;
const AIR = /* glsl */ `
  uniform vec3 sun; varying vec3 out_, eye;
  void main() {
    vec3 n = normalize(out_);
    float edge = pow(clamp(dot(n, -eye) * 1.9, 0., 1.), 2.4), lit = smoothstep(-.35, .6, dot(n, sun));
    gl_FragColor = vec4(vec3(.32, .56, 1.), edge * (.1 + lit * .95));
  }`;

/** The Earth from orbit, turning slowly, with day, night and city lights. Pictures: NASA, public domain. */
export function Earth() {
  const canvas = React.useRef<HTMLCanvasElement>(null);
  const [calm] = useCalm();
  React.useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    let stop = () => {}, gone = false;
    const start = async () => {
      const T = await import("three");
      const loader = new T.TextureLoader();
      const [day, night] = await Promise.all([loader.loadAsync("/earth/day.webp"), loader.loadAsync("/earth/night.webp")]);
      if (gone) return;
      const renderer = new T.WebGLRenderer({ canvas: el, alpha: true, antialias: true, powerPreference: "low-power" });
      for (const t of [day, night]) { t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; t.wrapS = T.RepeatWrapping; }
      const scene = new T.Scene(), camera = new T.PerspectiveCamera(30, 1, 0.1, 30);
      const sun = new T.Vector3(-0.72, 0.62, 0.32).normalize();
      const ball = new T.SphereGeometry(1, 96, 64);
      const ground = new T.Mesh(ball, new T.ShaderMaterial({ vertexShader: VERTEX, fragmentShader: GROUND, uniforms: { day: { value: day }, night: { value: night }, sun: { value: sun } } }));
      const air = new T.Mesh(ball, new T.ShaderMaterial({ vertexShader: VERTEX, fragmentShader: AIR, uniforms: { sun: { value: sun } }, side: T.BackSide, transparent: true, blending: T.AdditiveBlending, depthWrite: false }));
      air.scale.setScalar(1.07);
      const tilt = new T.Group();
      tilt.rotation.set(0.42, 0, -0.2);
      tilt.add(ground);
      scene.add(tilt, air);
      let sharp = 1;
      const size = () => {
        const w = el.clientWidth, h = el.clientHeight;
        renderer.setPixelRatio(sharp);
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        // The ball is wider than half the page, and its top edge rises just under the footer's words.
        const wide = Math.max(w * 0.42, h * 0.4), words = el.closest(".ending")?.querySelector<HTMLElement>(".ending-top"), top = words ? words.offsetTop + words.offsetHeight + 28 : h * 0.3;
        const far = 1 / Math.sin(Math.atan((wide / (h / 2)) * Math.tan(Math.PI / 12)));
        camera.position.set(0, 0, far);
        camera.setViewOffset(w, h, 0, -(top + wide - h / 2), w, h);
      };
      const check = steady((s) => { sharp = s; size(); });
      const resized = new ResizeObserver(() => { size(); draw(performance.now()); });
      let frame = 0, onScreen = false;
      const draw = (ms: number) => {
        check(ms);
        ground.rotation.y = 3.35 + (calm ? 0 : ms * 0.00005);
        renderer.render(scene, camera);
        cancelAnimationFrame(frame);
        if (onScreen && !calm && !document.hidden) frame = requestAnimationFrame(draw);
      };
      resized.observe(el);
      const watch = new IntersectionObserver(([e]) => { onScreen = Boolean(e?.isIntersecting); if (onScreen) draw(performance.now()); });
      watch.observe(el);
      const wake = () => { if (onScreen) draw(performance.now()); };
      document.addEventListener("visibilitychange", wake);
      el.dataset.ready = "";
      stop = () => {
        cancelAnimationFrame(frame); watch.disconnect(); resized.disconnect(); document.removeEventListener("visibilitychange", wake);
        ball.dispose(); ground.material.dispose(); air.material.dispose(); day.dispose(); night.dispose(); renderer.dispose();
      };
    };
    // The pictures load only when the footer is near.
    const near = new IntersectionObserver(([e]) => {
      if (!e?.isIntersecting) return;
      near.disconnect();
      start().catch(() => { /* no 3D or no pictures: the stars and the wordmark still stand */ });
    }, { rootMargin: "1200px" });
    near.observe(el);
    return () => { gone = true; near.disconnect(); stop(); };
  }, [calm]);
  return <canvas ref={canvas} className="earth" aria-hidden="true" />;
}
