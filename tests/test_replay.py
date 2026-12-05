import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'simulator'))
import run

class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary=tempfile.TemporaryDirectory()
        cls.lib=run.compile_core(Path(cls.temporary.name)/'model.so')
        cls.validator=Draft202012Validator(json.loads((ROOT/'schemas/telemetry.json').read_text()))
    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()
    def test_reference_contract_and_exact_bytes(self):
        for i,(label,_,fault,reason) in enumerate(run.CATALOG['scenarios']):
            with self.subTest(case=label):
                d=run.replay(self.lib,run.scenario(i));self.validator.validate(d)
                self.assertEqual((ROOT/'fixtures'/(fault.lower()+'.json')).read_text(),run.dump(d))
                self.assertEqual(d['frames'][-1]['reason'],reason)
    def test_seed_and_target_sweep(self):
        for seed in range(32):
            for target in [25,30,35,40]:
                for i,(_,_,_,reason) in enumerate(run.CATALOG['scenarios']):
                    frames=run.replay(self.lib,run.scenario(i,seed,target))['frames']
                    self.assertEqual(frames[-1]['reason'],reason)
                    self.assertEqual(frames[-1]['commands'],0)
                    self.assertEqual([f['tick'] for f in frames],list(range(len(frames))))
                    for f in frames:
                        if f['commands']&2:
                            self.assertTrue(f['state']=='HEATING' and f['door'] and f['temp_ok'] and f['level']>=40 and f['temp_dc']<target*10)
                        if f['commands']&16:
                            self.assertTrue(f['state']=='SPIN' and f['door'] and f['level']<=5)
    def test_sensor_stuck_is_distinct_from_plant(self):
        f=run.replay(self.lib,run.scenario(1))['frames'][-1]
        self.assertEqual((f['tick'],f['level'],f['plant_level'],f['commands']),(13,0,100,0))
    def test_reject_invalid_contract_inputs(self):
        for key,value in [('schema_version',2),('seed',True),('seed',65536),('trigger','FAULT'),('disturbance','BAD'),('target_c',31),('other',7)]:
            s=run.scenario(0);s[key]=value
            with self.assertRaises(ValueError):run.validate(s)
    def test_abi_in_webassembly(self):
        subprocess.run(['node',str(ROOT/'tests/wasm_parity.mjs')],check=True)
if __name__=='__main__':unittest.main()
