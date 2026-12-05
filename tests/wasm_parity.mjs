import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
const source=name=>new URL('../'+name,import.meta.url);
const cat=JSON.parse(readFileSync(source('simulator/catalog.json')));
const {instance}=await WebAssembly.instantiate(readFileSync(source('console/model.wasm')),{});
const api=instance.exports;let frames=0;
for(const [,trigger,fault] of cat.scenarios){
  const file=JSON.parse(readFileSync(source('fixtures/'+fault.toLowerCase()+'.json')));
  api.reset_model(file.scenario.target_c*10,file.scenario.seed);
  for(const [idx,expected] of file.frames.entries()){
    if(idx)api.step_model(cat.states[api.read_model(1)]===trigger?cat.disturbances.indexOf(fault):0);
    const actual=Object.fromEntries(cat.fields.map((k,i)=>[k,api.read_model(i)]));
    actual.state=cat.states[actual.state];actual.reason=cat.reasons[actual.reason];actual.disturbance=cat.disturbances[actual.disturbance];
    assert.deepEqual(actual,expected);++frames;
  }
}
console.log('PASS WebAssembly: all 12 fields of '+frames+' frames across ten reference scenarios');
