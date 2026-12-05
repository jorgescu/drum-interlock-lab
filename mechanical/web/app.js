"use strict";
const $ = (id) => document.getElementById(id);
const D = JSON.parse($("data").textContent),
  traces = JSON.parse($("traces").textContent);
const fmt = (v) => v.toFixed(3),
  pretty = (x) =>
    x[0].toUpperCase() + x.slice(1).toLowerCase().replaceAll("_", " ");
const defaults = [
  "poses",
  "gap",
  "rear",
  "poses",
  "gap",
  "removal",
  "wall",
  "mesh",
  "removal",
];
const labels = {
  poses: "Drum sweep",
  gap: "Drum gap",
  front: "Front bearing",
  rear: "Rear bearing",
  wall: "Housing wall",
  removal: "Withdrawal",
  mesh: "Solid check",
};
const methods = {
  poses:
    "Runout batched rigid poses. The two dots locate one minimum at the selected angle. All other checks refer to pose zero.",
  removal:
    "Runout continuous rigid withdrawal. It can extend travel and approaches from outside. For a stop, a reverse query from −64 mm against the retainer gives the first outward obstruction as 64 − reverse.failure_t_mm.",
  wall: "Runout inward-normal rays with midpoint confirmation. 2,048 requested samples. The shortest observed material chord cannot bound all unsampled regions.",
  mesh: "Runout watertight flags. The adapter refuses an open solid. Solid check alone do not guarantee valid inputs.",
  gap: "Runout static pair at 0°. Positive distances are separation. A negative reading is sampled penetration. For overlap the dots indicate a penetration witness and amber marks the Boolean solid.",
};
let selected = 3,
  comparing = false,
  key = "poses",
  timer;
const current = () => D.cases[comparing ? 0 : selected];
function reading() {
  const x = current().checks[key];
  return key === "poses" ? x.samples[+$("angle").value] : x;
}
const maxTravel = (x) => x.first_contact_mm ?? x.requested_mm;
const position = (x) => (maxTravel(x) * Number($("travel").value)) / 100;
function stop() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = "Play";
}
function loadCase() {
  selected = +$("case").value;
  comparing = false;
  $("part").value = "";
  const c = current();
  $("check").replaceChildren(
    ...Object.keys(labels)
      .filter((k) => c.checks[k])
      .map((k) => new Option(labels[k], k)),
  );
  $("check").value = defaults[selected];
  $("ab").disabled = selected === 0;
  setMode("Section");
  loadCheck();
}
function loadCheck() {
  stop();
  key = $("check").value;
  $("angle").value = 0;
  $("travel").value = 0;
  $("limit").value = reading().required ?? "";
  camera();
  sync();
}
function plot(x) {
  const samples = current().checks.poses.samples;
  const X = (i) => 24 + (327 * i) / 35,
    Y = (d) => 76 - d * 16;
  let graph = "";
  for (const v of [0, 2, 4])
    graph +=
      '<text fill="#b9b6b2" font-size="12" x="3" y="' +
      (Y(v) + 4) +
      '">' +
      v +
      '</text><path d="M22 ' +
      Y(v) +
      'H356" stroke="' +
      (v === 2 ? "#e0a676" : "#363636") +
      '" stroke-dasharray="3 3"/>';
  samples.forEach((s, i) => {
    const a = X(i),
      b = Y(s.value),
      f = s.status === "FAIL",
      color = f ? "#ff83ab" : "#8fd9cb";
    graph +=
      '<path stroke="' +
      color +
      '" opacity=".35" d="M' +
      a +
      " 76V" +
      b +
      '"/>';
    graph += f
      ? '<rect fill="' +
        color +
        '" x="' +
        (a - 2.6) +
        '" y="' +
        (b - 2.6) +
        '" width="5.2" height="5.2"/>'
      : '<circle fill="' + color + '" cx="' + a + '" cy="' + b + '" r="2.5"/>';
  });
  const a = X(x.angle / 10);
  $("plot").innerHTML =
    graph +
    '<path d="M' +
    a +
    ' 4V84" stroke="#eee"/><circle fill="#151515" stroke="#eee" stroke-width="2" cx="' +
    a +
    '" cy="' +
    Y(x.value) +
    '" r="5"/>';
  $("angleout").textContent = x.angle + "°";
  const failures = samples.filter((s) => s.status === "FAIL").length,
    min = Math.min(...samples.map((s) => s.value));
  $("summary").textContent =
    "0–350° · ■ " +
    failures +
    "/36 fail · min " +
    fmt(min) +
    " mm " +
    (failures ? "at 0°" : "(tied)");
}
function rescore() {
  const x = reading(),
    n = $("limit").valueAsNumber;
  const valid = n >= 0 && n <= 10;
  $("rescore").textContent =
    n === x.required
      ? ""
      : !valid
        ? "NOT EVALUATED · Enter 0–10 mm."
        : "Local rule only · " +
          (x.collision
            ? "FAIL"
            : Math.abs(x.value - n) <= D.guard_mm
              ? "UNKNOWN"
              : x.value > n
                ? "PASS"
                : "FAIL") +
          " · margin " +
          fmt(x.value - n) +
          " mm. Runout at this limit: NOT EVALUATED.";
}
function sync() {
  const c = current(),
    x = reading(),
    r = x.raw,
    measured = x.value !== undefined;
  $("ab").textContent = comparing ? "Return to fault" : "Compare nominal";
  $("ab").setAttribute("aria-pressed", comparing);
  $("case").value = comparing ? 0 : selected;
  $("focus").disabled = !measured;
  $("focus").textContent = key === "wall" ? "Locate wall" : "Locate gap";
  $("rotation").hidden = key !== "poses";
  $("trajectory").hidden = key !== "removal";
  $("policy").hidden = !measured;
  $("subject").textContent = x.pair
    ? x.pair.map(pretty).join(" / ")
    : labels[key];
  $("verdict").textContent = x.status;
  $("verdict").dataset.status = x.status;
  if (measured) {
    $("reading").innerHTML = fmt(x.value) + " <small>mm</small>";
    $("readout").textContent =
      "Required " +
      x.required +
      " mm · margin " +
      (x.margin > 0 ? "+" : "") +
      fmt(x.margin) +
      " mm" +
      (key === "wall"
        ? " · " + r.n_violations + "/" + r.n_valid_hits + " thin hits"
        : x.collision
          ? " · overlap " + fmt(r.max_overlap_mm3) + " mm³"
          : " · separated");
    if (key === "poses") plot(x);
    rescore();
  } else if (key === "removal") {
    $("reading").textContent = r.passed ? "Clear path" : "Blocked";
    $("readout").textContent =
      "−Z · " +
      x.requested_mm +
      " mm requested" +
      (r.blocked_by
        ? " · " +
          r.blocked_by +
          " at " +
          fmt(x.first_contact_mm) +
          " mm outward. Runout inward stop at " +
          fmt(r.failure_t_mm) +
          " mm."
        : " · no blocker");
    $("travelout").textContent = fmt(position(x)) + " mm";
  } else {
    $("reading").textContent = x.status === "ERROR" ? "Open drum" : "Closed";
    $("readout").textContent = x.reason || "All 13 mesh boundaries are closed.";
  }
  $("scrubWrap").hidden = !["poses", "removal"].includes(key);
  const source = key === "poses" ? $("angle") : $("travel");
  $("scrub").max = source.max;
  $("scrub").value = source.value;
  $("quick").textContent =
    x.status +
    " · " +
    (key === "poses"
      ? x.angle + "°"
      : key === "removal"
        ? fmt(position(x)) + " mm"
        : "");
  $("scrub").oninput = () => {
    stop();
    source.value = $("scrub").value;
    sync();
  };
  $("description").textContent = c.description;
  $("overall").textContent =
    "Case " +
    c.status +
    " · " +
    (c.status === "ERROR"
      ? "other checks NOT EVALUATED"
      : Object.entries(c.checks)
          .filter(([k, v]) => v.status !== "PASS")
          .map(([k]) => labels[k])
          .join(" / ") || "all selected checks pass");
  $("method").textContent =
    (methods[key] || methods.gap) + " " + D.limitations.join(" ");
  $("provenance").textContent =
    "Runout " +
    D.engine_version +
    " @ " +
    D.revision +
    " · Warp CPU · FP64 · model SHA-256 " +
    c.geometry_hash;
  $("raw").textContent = JSON.stringify(
    {
      scenario: c.id,
      input: c.parameters,
      expected_case: c.expected,
      measurement: x,
    },
    null,
    2,
  );
  controller();
  schedule();
}
function controller() {
  const t = traces[$("trace").value].frames[+$("tick").value];
  $("second").textContent = t.tick + " s";
  const request =
    ["Inlet", "Heat", "Agitate", "Pump", "Fast"]
      .filter((_, i) => t.commands & (1 << i))
      .join(", ") || "None";
  $("controller").textContent =
    t.state + " / " + t.reason + "   ·   geometry " + current().status;
  $("sensors").textContent =
    "Plant " +
    t.plant_level +
    "% water · sensed " +
    t.level +
    "%, " +
    t.temp_dc / 10 +
    " °C, " +
    t.rpm +
    " rpm · door " +
    (t.door ? "closed" : "open") +
    " · request " +
    request;
  const message =
    t.state === "SPIN"
      ? "The spin request satisfies the sampled interlocks. The controller has no clearance input."
      : t.state === "FAULT"
        ? "The controller has latched a fault and cleared its requests."
        : "The controller reads simulated sensors and issues virtual requests.";
  $("observe").textContent = message + " Time and angle are independent.";
}
function trace() {
  const f = traces[$("trace").value].frames;
  $("tick").max = f.length - 1;
  $("tick").value =
    $("trace").value === "normal"
      ? f.findIndex((t) => t.state === "SPIN")
      : f.length - 1;
  controller();
}
function init() {
  const cues = [
    "centered",
    "drum +3 mm",
    "shaft +1.6 mm",
    "orbit 1.6 mm",
    "drum +5 mm",
    "64 mm",
    "band 0.75 mm",
    "open drum",
    "3 mm",
  ];
  D.cases.forEach((c, i) =>
    $("case").add(new Option(pretty(c.id) + " · " + cues[i], i)),
  );
  $("part").add(new Option("All parts", ""));
  for (const k of Object.keys(current().models))
    $("part").add(new Option(pretty(k), k));
  $("case").onchange = loadCase;
  $("check").onchange = loadCheck;
  $("ab").onclick = () => {
    stop();
    comparing = !comparing;
    sync();
  };
  $("angle").oninput = sync;
  $("travel").oninput = sync;
  $("limit").oninput = rescore;
  $("end").onclick = () => {
    $("travel").value = 100;
    sync();
  };
  $("plot").onclick = (ev) => {
    const rect = $("plot").getBoundingClientRect();
    $("angle").value = Math.round(
      ((((ev.clientX - rect.x) / rect.width) * 360 - 24) * 35) / 327,
    );
    sync();
  };
  $("play").onclick = () => {
    if (timer) {
      stop();
      return;
    }
    timer = setInterval(() => {
      $("angle").value = (+$("angle").value + 1) % 36;
      sync();
    }, 200);
    $("play").textContent = "Pause";
  };
  document.addEventListener("visibilitychange", stop);
  $("tick").oninput = controller;
  $("trace").onchange = trace;
  $("export").onclick = () => {
    const url = URL.createObjectURL(
      new Blob([$("data").textContent], { type: "application/json" }),
    );
    const a = document.createElement("a");
    a.download = "evidence.json";
    a.href = url;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  };
  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText($("command").textContent);
      $("copy").textContent = "Copied";
    } catch {
      $("copy").textContent = "Select commands below";
    }
  };
  const query = new URLSearchParams(location.search).get("case");
  if (query && D.cases.some((c) => c.id === query))
    selected = D.cases.findIndex((c) => c.id === query);
  $("case").value = selected;
  trace();
  loadCase();
}
