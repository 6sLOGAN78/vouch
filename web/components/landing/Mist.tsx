"use client";

import * as React from "react";
import { useCalm } from "@/lib/motion";

const SHADER = `precision highp float;
uniform vec2 size; uniform float time; uniform vec3 tint;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x), mix(hash(i + vec2(0., 1.)), hash(i + 1.), f.x), f.y); }
float cloud(vec2 p) { float v = 0., a = .5; for (int i = 0; i < 4; i++) { v += a * noise(p); p = p * 2.03 + 7.3; a *= .5; } return v; }
void main() {
  // An eclipse: the robot's head covers the light, and only the ring around it gets out.
  vec2 uv = gl_FragCoord.xy / size, p = (uv - vec2(.5, .405)) * vec2(size.x / size.y, 1.);
  float t = time * .05, d = length(p * vec2(.84, 1.)), angle = atan(p.y, p.x);
  float edge = .235;
  vec2 round_ = vec2(cos(angle), sin(angle));
  float streams = cloud(round_ * 2.6 + vec2(d * 1.6 - t * 2., t)) * 1.5;
  float out_ = max(d - edge, 0.);
  float open = smoothstep(edge - .09, edge + .015, d);
  float corona = (exp(-out_ * 17.) * .5 + exp(-out_ * 4.2) * .3 * streams) * open;
  float ring = exp(-pow((d - edge) * 34., 2.)) * (.25 + .75 * smoothstep(-.9, 1., dot(round_, normalize(vec2(.8, .6)))));
  vec2 flare = vec2(.205, .175);
  float near = length(p - flare), spark = exp(-near * 20.) * 1.1 + exp(-near * 5.) * .2;
  float streak = exp(-abs(p.y - flare.y) * 90.) * exp(-abs(p.x - flare.x) * 3.) * .3;
  float dust = cloud(p * 2.2 + vec2(t, -t * .6) + cloud(p * 3.1 - t) * 1.4);
  float rays = pow(cloud(vec2(angle * 5., t * 1.4)), 2.) * exp(-out_ * 2.6) * open * .5;
  vec3 ice = vec3(.62, .76, 1.), warm = vec3(1., .86, .68);
  vec3 c = mix(tint * 1.25, ice, .35) * (corona + rays) + mix(tint, ice, .6) * ring * .85;
  c += warm * (spark + streak);
  c += (tint * .55 + vec3(.04, .08, .22)) * smoothstep(.42, .95, dust) * exp(-d * 1.2) * .7;
  c = 1. - exp(-c * 1.35); // squeeze bright light so it keeps its colour
  c *= 1. - .55 * smoothstep(.66, .82, uv.y); // calmer behind the headline
  c *= smoothstep(0., .22, uv.y);
  c += (hash(gl_FragCoord.xy + time) - .5) * .01; // a little grain hides the colour steps
  gl_FragColor = vec4(c, 1.);
}`;

/** Slow light and mist behind the robot. It is drawn very small and stretched, because mist has no sharp edges. */
export function Mist({ colour }: { colour: string }) {
  const canvas = React.useRef<HTMLCanvasElement>(null);
  const want = React.useRef([0.4, 0.45, 0.9]);
  const [calm] = useCalm();
  React.useEffect(() => { want.current = [1, 3, 5].map((i) => (parseInt(colour.slice(i, i + 2), 16) / 255) ** 1.6); }, [colour]);
  React.useEffect(() => {
    const el = canvas.current, gl = el?.getContext("webgl", { antialias: false, powerPreference: "low-power" });
    if (!el || !gl) return;
    const program = gl.createProgram();
    for (const [kind, code] of [[gl.VERTEX_SHADER, "attribute vec2 at; void main() { gl_Position = vec4(at, 0., 1.); }"], [gl.FRAGMENT_SHADER, SHADER]] as const) {
      const part = gl.createShader(kind);
      if (!part) return;
      gl.shaderSource(part, code); gl.compileShader(part); gl.attachShader(program, part);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.bindAttribLocation(program, 0, "at"); gl.vertexAttribPointer(gl.getAttribLocation(program, "at"), 2, gl.FLOAT, false, 0, 0);
    const place = (name: string) => gl.getUniformLocation(program, name);
    const size = place("size"), time = place("time"), tint = place("tint");
    const fit = () => { el.width = 400; el.height = Math.round((400 * el.clientHeight) / Math.max(1, el.clientWidth)); gl.viewport(0, 0, el.width, el.height); };
    fit();
    const now = [...want.current];
    let frame = 0, onScreen = true, last = 0;
    const draw = (ms: number) => {
      if (ms - last > 30 || calm) { // half speed is plenty for something this slow
        last = ms;
        for (const i of [0, 1, 2]) now[i] = (now[i] ?? 0) + ((want.current[i] ?? 0) - (now[i] ?? 0)) * 0.045;
        gl.uniform2f(size, el.width, el.height); gl.uniform1f(time, ms / 1000 + 40); gl.uniform3f(tint, now[0] ?? 0, now[1] ?? 0, now[2] ?? 0);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      frame = onScreen && !document.hidden && !calm ? requestAnimationFrame(draw) : 0;
    };
    const wake = () => { if (!frame) frame = requestAnimationFrame(draw); };
    const watch = new IntersectionObserver(([e]) => { onScreen = Boolean(e?.isIntersecting); wake(); });
    watch.observe(el);
    const resized = new ResizeObserver(() => { fit(); wake(); });
    resized.observe(el);
    document.addEventListener("visibilitychange", wake);
    el.dataset.ready = "";
    return () => { cancelAnimationFrame(frame); frame = 1; watch.disconnect(); resized.disconnect(); document.removeEventListener("visibilitychange", wake); };
  }, [calm]);
  return <canvas ref={canvas} className="mist" aria-hidden="true" />;
}
