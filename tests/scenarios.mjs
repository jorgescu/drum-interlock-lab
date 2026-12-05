import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { simulate } from "../console/scenarios.mjs";
const read = (name) => readFileSync(new URL("../" + name, import.meta.url));
const runner = await simulate(
  read("console/model.wasm"),
  read("simulator/catalog.json"),
);
for (const name of JSON.parse(read("simulator/catalog.json")).disturbances)
  assert.deepEqual(
    runner(name),
    JSON.parse(read("fixtures/" + name.toLowerCase() + ".json")),
  );
console.log("Scenario records match all ten schema-v1 golden files.");
