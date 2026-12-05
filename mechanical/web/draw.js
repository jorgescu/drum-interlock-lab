// Orthographic CPU rasterizer with a depth buffer and a part-ID buffer.
// Projection and section caps are display transforms only.
const canvas = $("scene"),
  ctx = canvas.getContext("2d");
let yaw,
  elevation,
  zoom,
  focused = false,
  axes = true,
  mode = "Section",
  pending = false;
let names, ids, depth, image;
const pal = {
  drum: [188, 46, 98],
  housing: [92, 111, 128],
  shaft: [228, 218, 195],
  rear_bearing: [113, 174, 167],
  front_bearing: [113, 174, 167],
  retainer: [241, 162, 88],
  opening: [125, 140, 152],
  door: [65, 81, 98],
  bezel: [168, 177, 180],
  intersection: [255, 195, 86],
};
const spread = {
  door: 41,
  bezel: 33,
  opening: 26,
  drum: 22,
  shaft: -33,
  housing: -16,
  front_bearing: 26,
  rear_bearing: -28,
  retainer: -37,
};
function schedule() {
  if (!pending) {
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      draw();
    });
  }
}
function camera() {
  yaw = key === "removal" ? 1.32 : 1.06;
  elevation = 0.39;
  zoom = 1;
  focused = false;
  $("focus").setAttribute("aria-pressed", false);
  schedule();
}
function setMode(m) {
  mode = m;
  for (const b of $("modes").children)
    b.setAttribute("aria-pressed", b.textContent === m);
  if (mode !== "Solid" && focused) camera();
  schedule();
}
function draw() {
  const c = current(),
    result = reading(),
    pulling = key === "removal",
    exploded = mode === "Explode";
  const chosen = $("part").value,
    marks = exploded ? null : result.witnesses;
  const ratio = Math.min(
    2,
    1100 / canvas.clientWidth,
    window.devicePixelRatio * 1.45,
  );
  const W = Math.round(canvas.clientWidth * ratio),
    H = Math.round(canvas.clientHeight * ratio);
  if (!image || canvas.width !== W || canvas.height !== H) {
    canvas.width = W;
    canvas.height = H;
    depth = new Float32Array(W * H);
    ids = new Uint8Array(W * H);
    image = ctx.createImageData(W, H);
  }
  const pixels = new Uint32Array(image.data.buffer);
  pixels.fill(0);
  ids.fill(0);
  depth.fill(-Infinity);
  const scale =
    Math.min(
      W / (exploded ? 178 : pulling ? 151 : 107),
      H / (exploded ? 125 : 94),
    ) * zoom;
  const u = Math.cos(yaw),
    v = Math.sin(yaw),
    e = Math.sin(elevation),
    h = Math.cos(elevation);
  const target =
    focused && marks ? marks[0] : [0, 0, pulling && !exploded ? -26 : -2];
  function project(q) {
    const x = q[0] - target[0],
      y = q[1] - target[1],
      z = q[2] - target[2],
      d = -y * v + z * u;
    return [
      W / 2 + scale * (-u * y - v * z),
      H * 0.51 - scale * (x * h - e * d),
      scale * (x * e + h * d),
    ];
  }
  function ink(rgb, light) {
    return (
      0xff000000 |
      (Math.min(255, rgb[2] * light) << 16) |
      (Math.min(255, rgb[1] * light) << 8) |
      Math.min(255, rgb[0] * light)
    );
  }
  function triangle(A, B, C, id, rgb, cap = false) {
    const [x, y, z] = A,
      dx = B[0] - x,
      dy = B[1] - y,
      dz = B[2] - z,
      ax = C[0] - x,
      ay = C[1] - y,
      az = C[2] - z;
    const det = dx * ay - ax * dy;
    if (Math.abs(det) < 1e-7) return;
    const nx = dy * az - dz * ay,
      ny = dz * ax - dx * az;
    const L = Math.hypot(nx, ny, det) * Math.sign(det);
    const lam = Math.max(0, (-nx * 0.38 - ny * 0.75 + det * 0.54) / L);
    const bright =
      0.43 + 0.69 * lam + 0.49 * Math.pow(lam, 16) + 0.25 * (1 - det / L) ** 3;
    const color = ink(rgb, cap ? 1.15 : bright),
      stripe = ink(rgb, 0.67);
    const maxX = Math.min(W - 1, Math.max(x, B[0], C[0])),
      maxY = Math.min(H - 1, Math.max(y, B[1], C[1]));
    const x0 = Math.max(0, Math.ceil(Math.min(x, B[0], C[0])));
    const stepB = ay / det,
      stepC = -dy / det;
    for (
      let j = Math.max(0, Math.ceil(Math.min(y, B[1], C[1])));
      j <= maxY;
      j++
    ) {
      let b = (ay * (x0 - x) - ax * (j - y)) / det,
        d = (dx * (j - y) - dy * (x0 - x)) / det;
      for (
        let i = x0, k = j * W + x0;
        i <= maxX;
        i++, k++, b += stepB, d += stepC
      ) {
        if (b < -1e-8 || d < -1e-8 || b + d > 1.00000001) continue;
        const t = z + dz * b + az * d;
        if (t > depth[k]) {
          depth[k] = t;
          ids[k] = id;
          pixels[k] = cap && (i + j) % 7 === 0 ? stripe : color;
        }
      }
    }
  }
  const lines = [],
    cuts = mode === "Section";
  names = ["", ...Object.keys(c.models)];
  if (c.intersection && !exploded) names.push("intersection");
  for (let id = 1; id < names.length; id++) {
    const k = names[id];
    let mesh = D.meshes[c.models[k] || c.intersection];
    // The outer end bands would hide the interior chord in an axial view.
    if (
      focused &&
      key === "wall" &&
      k === "housing" &&
      mesh.v.length === 8 * 36
    ) {
      const z = marks[0][2],
        outer = z < -6 ? 0 : z > 6 ? 4 : 2;
      const v = [
        ...mesh.v.slice(outer * 36, (outer + 2) * 36),
        ...mesh.v
          .slice(216)
          .map(([x, y, z], i) => [
            x,
            y,
            mesh.v[36 * (outer + (i < 36 ? 1 : 0))][2],
          ]),
      ];
      mesh = { v, f: D.meshes[D.cases[0].models.housing].f };
    }
    let rgb = pal[k] || [116, 127, 139];
    if (chosen && chosen !== k && k !== "intersection")
      rgb = rgb.map((x) => x * 0.48);
    if (k === chosen) rgb = [121, 238, 220];
    const T = k === "drum" && result.transform;
    const shift = exploded
      ? spread[k] || -16
      : pulling && k === "shaft"
        ? -position(result)
        : 0;
    const world = mesh.v.map(([x, y, z]) =>
      T
        ? [
            T[0][0] * x + T[0][1] * y + T[0][3],
            T[1][0] * x + T[1][1] * y + T[1][3],
            z + shift,
          ]
        : [x, y, z + shift],
    );
    const pts = world.map(project);
    const shell = ["housing", "opening", "bezel", "door"].includes(k);
    const metal = k.endsWith("bearing");
    const clip =
      cuts &&
      (["drum", "housing", "opening", "bezel"].includes(k) || metal) &&
      k !== chosen;
    const cy = T
      ? Math.sin((result.angle * Math.PI) / 180) * c.parameters.orbit
      : 0;
    const glass =
      chosen !== k &&
      ((cuts && (k === "door" || (k.startsWith("mount") && world[0][1] < 0))) ||
        (mode === "X-ray" &&
          (shell ||
            k.startsWith("mount") ||
            (k === "drum" && key !== "gap" && key !== "poses"))) ||
        (focused &&
          marks &&
          !(result.pair || ["housing"]).includes(k) &&
          k !== "intersection"));
    for (const [a, b, d] of mesh.f) {
      const clipped =
        clip && world[a][1] + world[b][1] + world[d][1] < 3 * cy - 1e-7;
      if (glass && focused) continue;
      if (glass || clipped) {
        // Keep circular contours and sparse axial seams. No tessellation diagonals.
        if (
          (world[a][2] === world[b][2] && Math.abs(a - b) % 36 === 1) ||
          (Math.abs(a - b) === 36 && a % 9 === 0)
        )
          lines.push([pts[a], pts[b]]);
      } else triangle(pts[a], pts[b], pts[d], id, rgb);
    }
    // Each cut goes through two existing meridians. Close each radial band.
    if (clip && !glass) {
      const profileCount = pts.length / 36;
      for (const i of [0, 18]) {
        const slot = (i + 36 - (T ? result.angle / 10 : 0)) % 36;
        for (let j = 0; j < profileCount - 3; j += 2) {
          const a = world[j * 36 + slot],
            b = world[(j + 1) * 36 + slot],
            r = world[(profileCount - 1) * 36 + slot];
          const A = project(a),
            B = project(b),
            C = project([r[0], r[1], b[2]]),
            F = project([r[0], r[1], a[2]]);
          triangle(A, B, C, id, rgb, true);
          triangle(A, C, F, id, rgb, true);
        }
      }
    }
  }
  // Contrasting silhouettes separate touching or nearly touching pieces.
  for (let i = W + 1; i < pixels.length - W - 1; i++) {
    if (ids[i] && (ids[i] !== ids[i - 1] || ids[i] !== ids[i - W])) {
      pixels[i] = names[ids[i]] === "intersection" ? 0xff5bdbff : 0xffb2aca7;
    }
  }
  ctx.putImageData(image, 0, 0);
  function line(a, b, color, width = 1, dash = []) {
    ctx.lineWidth = width * ratio;
    ctx.strokeStyle = color;
    ctx.setLineDash(dash.map((x) => x * ratio));
    ctx.beginPath();
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function point(a, r, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(a[0], a[1], r * ratio, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.lineWidth = ratio * 0.7;
  ctx.strokeStyle = "#b9c4d046";
  ctx.beginPath();
  for (const [a, b] of lines) {
    ctx.moveTo(...a.slice(0, 2));
    ctx.lineTo(...b.slice(0, 2));
  }
  ctx.stroke();
  ctx.font = 12 * ratio + "px monospace";
  function callout(a, text, color) {
    const w = ctx.measureText(text).width + 14 * ratio;
    const X = Math.max(
      6 * ratio,
      Math.min(
        W - w - 6 * ratio,
        a[0] +
          (a[0] + w + 72 * ratio > W && a[0] > w + 18 * ratio
            ? -w - 24 * ratio
            : 24 * ratio),
      ),
    );
    const Y = Math.max(
      16 * ratio,
      Math.min(H - 21 * ratio, a[1] + (a[1] > H * 0.65 ? 32 : -32) * ratio),
    );
    line(a, [X + w / 2, Y], color);
    ctx.fillStyle = "#101115";
    ctx.fillRect(X, Y - 12 * ratio, w, 24 * ratio);
    ctx.fillStyle = color;
    ctx.fillText(text, X + 7 * ratio, Y + 4 * ratio);
  }
  if (axes) {
    line(project([0, 0, -90]), project([0, 0, 84]), "#fff6", 1, [8, 5, 2, 5]);
    const o = [42 * ratio, H - 39 * ratio],
      p = project([0, 0, 0]);
    [
      [1, 0, 0],
      [0, 1, 0],
      [0, 0, 1],
    ].forEach((vec, j) => {
      const b = project(vec),
        end = o.map((t, l) => t + ((b[l] - p[l]) * 24 * ratio) / scale);
      const color = ["#ff83ab", "#8fd9cb", "#ddceb9"][j];
      line(o, end, color);
      ctx.fillStyle = color;
      ctx.fillText("XYZ"[j], end[0], end[1]);
    });
  }
  if (marks) {
    const [a, b] = marks.map(project),
      col = result.status === "PASS" ? "#98f5dc" : "#ffafc9";
    if (focused && !result.collision && result.value > 0) {
      const q = project(
        marks[0].map(
          (n, i) => n + ((marks[1][i] - n) * result.required) / result.value,
        ),
      );
      line(a, q, "#ffcf87", 1.5, [4, 3]);
      point(q, 3, "#ffcf87");
    }
    point(a, 10, "#131016aa");
    line(a, b, "#100e16", 5);
    line(a, b, col, 2);
    point(a, 3, "#f6efe8");
    point(b, 2.5, col);
    callout(b, fmt(result.value) + " mm", col);
  }
  if (pulling && !exploded) {
    const origin = project([0, 0, -25]),
      stop = project([0, 0, -25 - maxTravel(result)]);
    line(
      origin,
      project([0, 0, -25 - result.requested_mm]),
      "#ffcf87",
      2,
      [4, 4],
    );
    line(origin, stop, "#ffcf87", 2);
    point(stop, 4, "#ffcf87");
    callout(
      stop,
      result.first_contact_mm === null
        ? "End"
        : "Stop · " + fmt(maxTravel(result)) + " mm",
      "#ffcf87",
    );
  }
  const step = scale / ratio > 10 ? 2 : 10;
  $("scale").style.width = (step * scale) / ratio + "px";
  $("scale").textContent = step + " mm";
  $("projection").textContent = comparing ? "NOMINAL" : "ORTHO";
  $("viewHint").textContent = exploded
    ? "Exploded for identification. Distances apply only to the assembled pose."
    : (chosen ? pretty(chosen) + " selected. " : "") +
      (pulling
        ? "Gold line tracks the shaft tip along −Z."
        : focused
          ? "Pair detail at witness. Gold dot marks the required length for positive readings."
          : marks
            ? "Witness overlay is visible through parts. Hatching marks display cuts."
            : "Select a part to isolate its color.");
}
const contacts = new Map();
let drag;
function distance() {
  const [a, b] = [...contacts.values()];
  return Math.hypot(a[0] - b[0], a[1] - b[1]);
}
function magnify(factor) {
  zoom = Math.max(0.5, Math.min(12, zoom * factor));
  schedule();
}
canvas.onpointerdown = (ev) => {
  canvas.setPointerCapture(ev.pointerId);
  contacts.set(ev.pointerId, [ev.clientX, ev.clientY]);
  drag = contacts.size > 1 ? 6 : 0;
};
canvas.onpointermove = (ev) => {
  const prev = contacts.get(ev.pointerId);
  if (!prev) return;
  const d = contacts.size > 1 ? distance() : 0;
  contacts.set(ev.pointerId, [ev.clientX, ev.clientY]);
  const dx = ev.clientX - prev[0],
    dy = ev.clientY - prev[1];
  drag += Math.abs(dx) + Math.abs(dy);
  if (d) magnify(distance() / d);
  else {
    yaw -= dx * 0.009;
    elevation += dy * 0.009;
    schedule();
  }
};
canvas.onpointerup = (ev) => {
  if (drag < 5 && ids) {
    const r = canvas.getBoundingClientRect(),
      x = Math.floor(((ev.clientX - r.left) * canvas.width) / r.width),
      y = Math.floor(((ev.clientY - r.top) * canvas.height) / r.height),
      pick = names[ids[y * canvas.width + x]];
    $("part").value =
      pick === "intersection"
        ? "drum"
        : pick === $("part").value
          ? ""
          : pick || "";
    schedule();
  }
  contacts.delete(ev.pointerId);
};
canvas.onlostpointercapture = (ev) => contacts.delete(ev.pointerId);
canvas.onwheel = (ev) => {
  ev.preventDefault();
  magnify(ev.deltaY < 0 ? 1.09 : 1 / 1.09);
};
canvas.onkeydown = (ev) => {
  switch (ev.key) {
    case "ArrowLeft":
      yaw -= 0.12;
      break;
    case "ArrowRight":
      yaw += 0.12;
      break;
    case "ArrowUp":
      elevation += 0.12;
      break;
    case "ArrowDown":
      elevation -= 0.12;
      break;
    case "+":
      magnify(1.2);
      break;
    case "-":
      magnify(1 / 1.2);
      break;
    default:
      return;
  }
  ev.preventDefault();
  schedule();
};
$("part").onchange = schedule;
$("focus").onclick = () => {
  if (focused) {
    camera();
    setMode("Section");
    return;
  }
  $("part").value = "";
  setMode("Solid");
  focused = true;
  yaw = Math.PI;
  elevation = 0;
  zoom = 8;
  $("focus").setAttribute("aria-pressed", true);
  schedule();
};
$("plus").onclick = () => magnify(1.23);
$("minus").onclick = () => magnify(1 / 1.23);
$("reset").onclick = () => {
  camera();
  $("part").value = "";
  setMode("Section");
};
$("axes").onclick = () => {
  $("axes").setAttribute("aria-pressed", (axes = !axes));
  schedule();
};
for (const b of $("modes").children) b.onclick = () => setMode(b.textContent);
new ResizeObserver(schedule).observe(canvas);
