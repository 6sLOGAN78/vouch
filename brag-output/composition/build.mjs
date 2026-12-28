// The launch film: 27.2 seconds, narrated, 100 beats a minute. Writes index.html and cues.json.
import { readFileSync, writeFileSync } from "node:fs";
const raw = JSON.parse(readFileSync("faces.json")), TS = readFileSync("../../web/lib/wordmark.ts", "utf8");
const LETTERS = TS.match(/LETTERS = "([^"]+)"/)[1], VIEW = TS.match(/VIEW = "([^"]+)"/)[1], TOP = JSON.parse(TS.match(/TOP = (\[[^\]]+\])/)[1]), RATIO = 0.2836, EYE = { x: 794.4, y: 502.2, r: 260.4 };
let n = 0;
const bot = (name, id, style = "") => { const k = `u${n++}`, svg = Object.entries(raw).find(([x]) => x.startsWith(name))[1].replace(/_r_\w+?_/g, `${k}_`).replace(/ width="\d+" height="\d+"/, "").replace(/ style="[^"]*"/, "").replace(/aria-hidden="true" /, ""); return `<div class="bot" id="${id}" style="${style}">${svg}</div>`; };
const T = { meet: 5.1, crew: 8.7, crew2: 10.5, caught: 13.5, attack: 16.5, approve: 19.5, end: 22.5, loop: 25.9, total: 27.2 };
// Every spoken line: file, when it starts, what it says.
const voice = [["p1", 0.15, "It said it was done."], ["p2", 1.15, "It was not done."], ["p3", 2.05, "It made up the numbers."], ["p4", 3.45, "So who checks the AI?"], ["n1", 5.55], ["n2", 8.95], ["n3", 13.65], ["n4", 16.7], ["n5", 19.65], ["n6", 22.95]];
const js = [], sfx = [[3.9, "riser", 0.2], [T.meet, "impact", 0.5], [T.meet + 0.1, "whoosh", 0.24], [T.crew, "whoosh", 0.14], [T.caught, "whoosh", 0.12], [T.caught + 1.1, "ding", 0.16], [T.attack + 0.05, "whoosh", 0.12], [T.approve + 0.94, "click", 0.34], [T.approve + 1.1, "ding", 0.18], [T.end, "impact", 0.32], [T.loop + 0.1, "whoosh", 0.26]];
const fix = (x) => +x.toFixed(2), W = 1240, H = 697.5;
const cam = (z, x, y) => { const c = (v, s) => Math.min(0, Math.max(s - s * z, s / 2 - v * s * z)); return `x:${c(x, W).toFixed(1)},y:${c(y, H).toFixed(1)},scale:${z}`; };
const cap = (id, a, b, big, small) => { js.push(`tl.fromTo("#${id} > *",{y:26,opacity:0},{y:0,opacity:1,duration:.5,stagger:.09,ease:"power3.out"},${fix(a + 0.12)});`, `tl.to("#${id} > *",{opacity:0,y:-14,duration:.2,ease:"power2.in"},${fix(b - 0.22)});`); return `<div class="cap" id="${id}"><h2>${big}</h2><p>${small}</p></div>`; };
const win = (id, clip, a, b, moves, cut) => {
  js.push(cut ? `tl.set("#${id}",{opacity:1,y:0,rotationX:3,rotationY:-7,scale:1},${fix(a)});` : `tl.fromTo("#${id}",{opacity:0,y:120,rotationX:16,rotationY:-13,scale:.9},{opacity:1,y:0,rotationX:3,rotationY:-7,scale:1,duration:.75,ease:"power3.out"},${fix(a)});`, `tl.to("#${id}",{rotationY:-3,rotationX:1,duration:${fix(b - a - 0.75)},ease:"none"},${fix(a + 0.75)});`, `tl.to("#${id}",{opacity:0,duration:.16},${fix(b - 0.16)});`, `tl.set("#${id}m",{${cam(...moves[0].slice(1))}},${fix(a)});`);
  for (const m of moves.slice(1)) js.push(`tl.to("#${id}m",{${cam(...m.slice(1))},duration:.9,ease:"power3.inOut"},${fix(a + m[0])});`);
  return `<div class="win" id="${id}"><div class="cam" id="${id}m"><video id="${id}v" class="clip" src="a/${clip}.mp4" data-start="${a}" data-duration="${fix(b - a)}" data-track-index="1" muted playsinline></video></div></div>`; };
const look = (id, a, xs) => xs.forEach(([t, x, y]) => js.push(`tl.to("#${id} .face-gaze",{x:${x},y:${y},duration:.28,ease:"power2.out"},${fix(a + t)});`));
const blink = (id, at) => js.push(`tl.to("#${id} .face-eye",{scaleY:.1,transformOrigin:"50% 50%",duration:.07,yoyo:true,repeat:1},${fix(at)});`);
const pop = (id, at, dx = 0) => { js.push(`tl.fromTo("#${id}",{opacity:0,scale:.2,y:220,x:${dx},rotation:${dx > 0 ? 24 : -24}},{opacity:1,scale:1,y:0,x:0,rotation:0,duration:.7,ease:"back.out(1.7)"},${fix(at)});`, `tl.to("#${id}",{y:-9,duration:1.1,ease:"sine.inOut",yoyo:true,repeat:1},${fix(at + 0.7)});`); sfx.push([at + 0.1, "pop", 0.12]); };
const gone = (ids, at) => js.push(`tl.to("${ids.map((i) => "#" + i).join(",")}",{opacity:0,duration:.16},${fix(at - 0.16)});`);
const out = [];
// 1. Out of the tunnel through the eye of the robot from the home page.
js.push(`tl.fromTo("#robot",{scale:9},{scale:1.06,duration:1.05,ease:"expo.out"},${T.meet});`, `tl.fromTo("#robot",{opacity:0},{opacity:1,duration:.24,ease:"power1.out"},${T.meet});`,
  // The tunnel closes down to its own light, and the light turns out to be the robot's eye.
  `tl.fromTo("#i1",{clipPath:"circle(1200px at 960px 540px)"},{clipPath:"circle(96px at 960px 540px)",duration:.62,ease:"power2.in"},${fix(T.meet - 0.74)});`,
  `tl.to("#i1",{x:72,y:166,duration:.4,ease:"power2.inOut"},${fix(T.meet - 0.52)});`, `tl.set("#i1",{opacity:0},${fix(T.meet - 0.1)});`,
  `tl.fromTo("#lum",{opacity:0,scale:.2},{opacity:1,scale:1,duration:.4,ease:"power2.in"},${fix(T.meet - 0.5)});`, `tl.to("#lum",{opacity:0,scale:.6,duration:.1},${T.meet});`, `tl.to("#robot",{scale:1,duration:2.4,ease:"sine.out"},${fix(T.meet + 1.05)});`, `tl.to("#robot",{opacity:0,scale:.96,duration:.22,ease:"power2.in"},${fix(T.crew - 0.22)});`,
  `tl.fromTo("#q1",{y:40,opacity:0},{y:0,opacity:1,duration:.55,ease:"power3.out"},${fix(T.meet + 0.4)});`, `tl.fromTo("#q2",{y:34,opacity:0},{y:0,opacity:1,duration:.55,ease:"power3.out"},${fix(T.meet + 1.15)});`, `tl.to("#q",{opacity:0,y:-26,duration:.2,ease:"power2.in"},${fix(T.crew - 0.22)});`);
const quotes = voice.filter((v) => v[2]).map(([id, a, text], i, l) => { const b = l[i + 1]?.[1] ?? 4.95; js.push(`tl.fromTo("#${id}",{opacity:0,y:22,scale:.94},{opacity:1,y:0,scale:1,duration:.22,ease:"power3.out"},${fix(a)});`, `tl.to("#${id}",{opacity:0,duration:.1},${fix(b - 0.1)});`); return `<div class="say" id="${id}"><span>${text}</span></div>`; });
// 3. The crew.
out.push(cap("c1", T.crew, T.caught, "Three agents.<br>Three owners.", "Vouch picks them and writes down why."), win("w0", "ask", T.crew, T.crew2, [[0, 1, .5, .5], [0.5, 1.5, .5, .42]]), win("w1", "crew", T.crew2, T.caught, [[0, 1.35, .42, .5], [0.7, 1.7, .93, .62]], true));
[["clausewise", "legal", 2.1], ["nitpick", "", 2.6], ["fairview", "", 3.1]].forEach(([b, , t], i) => { out.push(bot(b, `b${i}`, `left:${104 + i * 146}px;top:770px;width:124px`)); pop(`b${i}`, T.crew + t, (i - 1) * 60); look(`b${i}`, T.crew + t, [[0.75, 5, -3]]); blink(`b${i}`, T.crew + t + 1.25); }); gone(["b0", "b1", "b2"], T.caught);
// 4. The mistake is found.
out.push(cap("c2", T.caught, T.attack, "One works.<br>Two check.", "Nitpick found a clause that was not quoted exactly."), win("w2", "problem", T.caught, T.attack, [[0, 1, .5, .5], [0.8, 1.7, .42, .34]]), bot("nitpick", "b4", "left:150px;top:640px;width:280px")); pop("b4", T.caught + 0.4, -160); look("b4", T.caught, [[1.2, 6, -4], [2.5, 0, 0]]); blink("b4", T.caught + 2.2); gone(["b4"], T.attack);
// 5. Ten bought reviews hit the score and fall off.
out.push(cap("c3", T.attack, T.approve, "Nobody can write<br>a review here.", "Trust moves only when checked work does."), win("w3", "attack2", T.attack, T.approve, [[0, 1, .5, .5], [0.7, 1.4, .66, .8]]), `<div id="score"><b>74</b><span>trust</span></div>`);
js.push(`tl.fromTo("#score",{opacity:0,scale:.8},{opacity:1,scale:1,duration:.4,ease:"power3.out"},${fix(T.attack + 0.2)});`); gone(["score"], T.approve);
for (let i = 0; i < 10; i++) { const a = T.attack + 0.55 + i * 0.17, s = i % 2 ? 1 : -1; out.push(`<div class="star" id="r${i}">★★★★★</div>`);
  js.push(`tl.fromTo("#r${i}",{opacity:0,x:${s * (300 + (i * 53) % 90)},y:${-150 + (i * 71) % 170},rotation:${s * 14}},{opacity:1,x:${s * 118},y:${-26 + (i * 37) % 60},rotation:0,duration:.24,ease:"power2.in"},${fix(a)});`, `tl.to("#r${i}",{x:${s * (230 + (i * 41) % 120)},rotation:${s * (60 + i * 11)},duration:.62,ease:"power1.out"},${fix(a + 0.24)});`, `tl.to("#r${i}",{y:300,duration:.62,ease:"power2.in"},${fix(a + 0.24)});`, `tl.to("#r${i}",{opacity:0,duration:.18},${fix(a + 0.7)});`, `tl.fromTo("#score b",{x:0},{x:${-s * 4},duration:.05,yoyo:true,repeat:1},${fix(a + 0.24)});`); if (i % 2 === 0) sfx.push([a + 0.24, "tick", 0.12]); }
// 6. The person decides.
out.push(cap("c4", T.approve, T.end, "You decide.", "Approve it or send it back."), win("w4", "approve", T.approve, T.end, [[0, 1.1, .5, .97], [0.05, 1.35, .48, .97]]));
// 7. The agents land on the name, then through the o and back to the start.
const [vx, vy, vw, vh] = VIEW.split(" ").map(Number), gw = 1240, k = gw / vw, gx = (1920 - gw) / 2, gy = 560;
out.push(`<div id="fin"><h1 id="f1">Find an agent for anything</h1><p id="f2">v0uch.duckdns.org</p></div><div id="mark"><svg viewBox="${VIEW}" width="${gw}" height="${fix(vh * k)}"><path d="${LETTERS}" fill="#F7F8F8"/><circle cx="${EYE.x}" cy="${EYE.y}" r="${EYE.r * 0.3}" fill="#98A2FF"/></svg></div>`);
const crew = ["clausewise", "atlas", "patch", "ledger", "rootcause", "claimchart", "fairview", "nitpick", "tensor"], at = [0.045, 0.145, 0.245, 0.36, 0.46, 0.555, 0.655, 0.745, 0.935];
crew.forEach((b, i) => { const size = 78 + (i * 29) % 26, x = at[i], j = Math.round(x * (TOP.length - 1)), span = Math.round((size / gw / 2.8) * TOP.length), top = Math.min(...TOP.slice(Math.max(0, j - span), j + span + 1)); const y = gy + top * RATIO / RATIO * vh * k - size * 0.95;
  out.push(bot(b, `d${i}`, `left:${fix(gx + x * gw - size / 2)}px;top:${fix(y)}px;width:${size}px`)); const a = T.end + 0.3 + ((i * 7) % 10) * 0.085; js.push(`tl.fromTo("#d${i}",{y:${-y - 200},rotation:${(i % 2 ? 1 : -1) * 40},opacity:1},{y:0,rotation:${((i * 5) % 9) - 4},duration:.95,ease:"bounce.out"},${fix(a)});`, `tl.set("#d${i}",{opacity:1},${fix(a)});`); if (i % 3 === 0) sfx.push([a + 0.36, "pop", 0.1]); look(`d${i}`, T.end, [[1.7 + i * 0.03, ((i * 3) % 7) - 3, -4], [2.7, 0, 0]]); blink(`d${i}`, T.end + 2.1 + (i % 4) * 0.13); });
js.push(`tl.fromTo("#mark",{opacity:0,y:60},{opacity:1,y:0,duration:.5,ease:"power3.out"},${T.end});`, `tl.fromTo("#f1",{opacity:0,y:36},{opacity:1,y:0,duration:.7,ease:"power3.out"},${fix(T.end + 0.35)});`, `tl.fromTo("#f2",{opacity:0,y:20},{opacity:1,y:0,duration:.6,ease:"power3.out"},${fix(T.end + 0.9)});`,
  `tl.to("#stage",{scale:16,duration:.5,ease:"power3.in"},${fix(T.loop - 0.38)});`, `tl.to("#mark path",{attr:{fill:"#3A3D46"},duration:.26,ease:"power1.in"},${fix(T.loop - 0.36)});`, `tl.set("#stage",{opacity:0},${fix(T.loop + 0.6)});`);
const ox = fix(gx + (EYE.x - vx) * k), oy = fix(gy + (EYE.y - vy) * k);
// The dot in the "o" opens into the tunnel, so the film can start again.
js.push(`tl.fromTo("#i2",{clipPath:"circle(0px at 960px 540px)",x:${fix(ox - 960)},y:${fix(oy - 540)}},{clipPath:"circle(1200px at 960px 540px)",x:0,y:0,duration:.6,ease:"power2.inOut"},${T.loop});`);
writeFileSync("cues.json", JSON.stringify({ length: T.total, drop: T.meet, end: T.end, quiet: [], sfx, voice: voice.map(([id, at]) => [id, at]) }));
writeFileSync("index.html", `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=1920, height=1080"><title>Vouch, the launch film</title><script src="a/gsap.min.js"></script><style>
@font-face{font-family:Inter;src:url(a/inter.woff2);font-weight:100 900}@font-face{font-family:Instrument;src:url(a/serif.woff2)}
*{box-sizing:border-box;margin:0}body{background:#010102;color:#F7F8F8;font-family:Inter,sans-serif}#root{position:relative;width:100%;height:100%;overflow:hidden;background:#010102}
.bg{position:absolute;inset:0;background:radial-gradient(1200px 560px at 50% 110%,rgba(94,106,210,.32),transparent 70%),radial-gradient(900px 400px at 72% -12%,rgba(152,162,255,.12),transparent 70%),#010102}
.full{position:absolute;inset:0;width:1920px;height:1080px;object-fit:cover}#robotwrap{position:absolute;inset:0}#robot{position:absolute;inset:0;transform-origin:53.1% 65.2%}
#stage{position:absolute;inset:0;transform-origin:${ox}px ${oy}px}
#q{position:absolute;left:0;right:0;top:120px;text-align:center;font-weight:600;font-size:82px;letter-spacing:-.034em;line-height:1.16}.say{position:absolute;left:0;right:0;bottom:92px;text-align:center;opacity:0}.say span{display:inline-block;padding:20px 38px 22px;border-radius:26px;background:rgba(1,1,2,.86);border:1px solid rgba(255,255,255,.16);font-weight:600;font-size:62px;letter-spacing:-.03em}#q span{display:block}#q2{color:#98A2FF}
.cap{position:absolute;left:96px;top:250px;width:520px}.cap h2{font-size:55px;font-weight:600;letter-spacing:-.03em;line-height:1.1}.cap p{margin-top:24px;font-size:28px;line-height:1.4;color:#9AA0AB;letter-spacing:-.008em}.cap > *{opacity:0}
.win{position:absolute;left:640px;top:190px;width:${W}px;height:${H}px;border-radius:16px;overflow:hidden;background:#08090A;border:1px solid rgba(255,255,255,.14);box-shadow:0 50px 140px -20px rgba(94,106,210,.42);opacity:0}#stage{perspective:2200px}
.cam{position:absolute;left:0;top:0;width:${W}px;height:${H}px;transform-origin:0 0}.cam video{position:absolute;left:0;top:0;width:${W}px;height:${H}px}
.bot{position:absolute;opacity:0}.bot svg{display:block;width:100%;height:auto;overflow:visible}
#score{position:absolute;left:206px;top:640px;width:300px;height:220px;text-align:center;opacity:0}#score b{display:block;font-size:168px;font-weight:600;letter-spacing:-.05em;line-height:1}#score span{display:block;margin-top:6px;font-size:29px;color:#9AA0AB}
.star{position:absolute;left:276px;top:700px;width:160px;padding:9px 0;text-align:center;border:1px solid rgba(217,160,102,.4);border-radius:10px;background:#15120E;color:#E0B27C;font-size:24px;letter-spacing:.04em;opacity:0}
#fin{position:absolute;left:0;right:0;top:150px;text-align:center}#fin h1{font:400 136px/1.1 Instrument;letter-spacing:-.02em;background:linear-gradient(100deg,#8B96FF 12%,#F7F8F8 38%,#7FD8D0 62%,#C6A7F5 88%);-webkit-background-clip:text;background-clip:text;color:transparent;opacity:0;padding-bottom:12px}#fin p{margin-top:14px;font-size:38px;font-weight:500;letter-spacing:-.012em;color:#D0D6E0;opacity:0}
#mark{position:absolute;left:${gx}px;top:${gy}px;opacity:0}#mark svg{display:block}
.iris{position:absolute;inset:0}#lum{position:absolute;left:832px;top:506px;width:400px;height:400px;border-radius:50%;opacity:0;background:radial-gradient(circle,#E8E9F0 0 26%,rgba(170,176,210,.55) 40%,rgba(94,106,210,.16) 58%,transparent 70%)}
</style></head><body><div id="root" data-composition-id="main" data-start="0" data-width="1920" data-height="1080" data-duration="${T.total}">
<div class="bg"></div>
<div id="stage">${out.join("\n")}</div>
<div id="robotwrap"><div id="robot"><video id="robotv" class="clip full" src="a/robot.mp4" data-start="${T.meet}" data-duration="3.6" data-track-index="0" muted playsinline></video></div></div>
<div id="q"><span id="q1">Meet Vouch.</span><span id="q2">AI agents that check each other\u2019s work</span></div>
<div id="i1" class="iris"><video id="t1" class="clip full" src="a/tunnel.mp4" data-start="0" data-duration="${T.meet}" data-track-index="2" muted playsinline></video></div><div id="lum"></div>
<div id="i2" class="iris"><video id="t2" class="clip full" src="a/tunnel-in.mp4" data-start="${T.loop}" data-duration="1.3" data-track-index="2" muted playsinline></video></div>
${quotes.join("")}
<audio id="snd" class="clip" src="a/sound.wav" data-start="0" data-duration="${T.total}" data-track-index="5" data-volume="1"></audio>
</div><script>const tl=gsap.timeline({paused:true});
${js.join("\n")}
window.__timelines["main"]=tl;</script></body></html>`);
console.log("written", T.total, "eye", ox, oy);
