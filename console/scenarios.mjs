// Standalone scenario runner. No renderer or geometric dependencies.
const base =
  "https://raw.githubusercontent.com/jorgescu/drum-interlock-lab/decae3249d2edd6b475e0a29500820ad909d7a15/";
const pins = [
  "c00363f140bd00f7b9733cf2c898b20b832b3bef60ff911a8bcc2ba02ef8f3d8",
  "8621fbe1913754c0eb0ca61eeebe67fbd781ceb34f19a46c8244e4d0ba95c508",
];
export async function simulate(wasm, catalog) {
  for (const [i, b] of [wasm, catalog].entries()) {
    const hash = Array.from(
      new Uint8Array(await crypto.subtle.digest("SHA-256", b)),
      (n) => n.toString(16).padStart(2, "0"),
    ).join("");
    if (hash !== pins[i]) throw Error("Drum source integrity mismatch");
  }
  const c = JSON.parse(new TextDecoder().decode(catalog));
  const {
    instance: { exports: model },
  } = await WebAssembly.instantiate(wasm, {});
  return function run(disturbance) {
    const spec = c.scenarios.find((s) => s[2] === disturbance);
    if (!spec) throw Error("Unknown disturbance");
    const trigger = spec[1],
      frames = [];
    model.reset_model(300, 7);
    for (let i = 0; i < 512; i++) {
      const frame = Object.fromEntries(
        c.fields.map((key, n) => [key, model.read_model(n)]),
      );
      for (const key of ["state", "reason", "disturbance"])
        frame[key] = c[key + "s"][frame[key]];
      frames.push(frame);
      if (["FAULT", "COMPLETE"].includes(frame.state))
        return {
          schema_version: 1,
          source: "simulation",
          scenario: {
            disturbance,
            schema_version: 1,
            seed: 7,
            target_c: 30,
            trigger,
          },
          frames,
        };
      model.step_model(
        frame.state === trigger ? c.disturbances.indexOf(disturbance) : 0,
      );
    }
    throw Error("Tick budget exhausted");
  };
}
if (typeof WorkerGlobalScope !== "undefined") {
  const local = ["127.0.0.1", "localhost"].includes(location.hostname);
  let runner;
  async function load(path) {
    const res = await fetch(
      local ? "./local/" + path.split("/").at(-1) : base + path,
      { credentials: "omit", referrerPolicy: "no-referrer" },
    );
    if (!res.ok) throw Error("Drum HTTP " + res.status);
    return res.arrayBuffer();
  }
  self.onmessage = async ({ data }) => {
    try {
      runner ??= Promise.all([
        load("console/model.wasm"),
        load("simulator/catalog.json"),
      ]).then(([a, b]) => simulate(a, b));
      self.postMessage((await runner)(data));
    } catch (e) {
      runner = null;
      self.postMessage({ error: e.message });
    }
  };
}
