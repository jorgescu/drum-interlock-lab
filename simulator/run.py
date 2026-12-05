"""Build the portable C model and export reference telemetry. Inputs represent a virtual plant."""
import argparse
import ctypes
import json
from pathlib import Path
import subprocess
import tempfile
ROOT=Path(__file__).resolve().parents[1]
CATALOG=json.loads((ROOT/'simulator/catalog.json').read_text())
FIELDS=CATALOG['fields']
def compile_core(output):
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-shared','-fPIC',
        '-I'+str(ROOT/'core'),'-I'+str(ROOT/'simulator'),
        *[str(ROOT/p) for p in ('core/controller.c','simulator/plant.c','simulator/abi.c')],
        '-o',str(output)],check=True)
    lib=ctypes.CDLL(str(output))
    lib.reset_model.argtypes=[ctypes.c_int,ctypes.c_uint];lib.reset_model.restype=None
    lib.step_model.argtypes=[ctypes.c_int];lib.step_model.restype=None
    lib.read_model.argtypes=[ctypes.c_int];lib.read_model.restype=ctypes.c_int
    return lib
def scenario(index,seed=7,target=30):
    _,stage,fault,_=CATALOG['scenarios'][index]
    return dict(schema_version=1,seed=seed,target_c=target,trigger=stage,disturbance=fault)
def validate(s):
    if not isinstance(s,dict) or set(s)!={'schema_version','seed','target_c','trigger','disturbance'}:
        raise ValueError('Provide the five fields in schemas/scenario.json')
    if type(s['schema_version'])!=int or s['schema_version']!=1 or type(s['seed'])!=int or not 0<=s['seed']<=65535:
        raise ValueError('Invalid version or seed')
    if type(s['target_c'])!=int or s['target_c'] not in (25,30,35,40) or s['trigger'] not in CATALOG['states'][:8] or s['disturbance'] not in CATALOG['disturbances']:
        raise ValueError('Invalid target, trigger or disturbance')
def replay(lib,s):
    validate(s);lib.reset_model(s['target_c']*10,s['seed']);rows=[]
    def record():
        row=dict(zip(FIELDS,[lib.read_model(i) for i in range(len(FIELDS))]))
        row['state']=CATALOG['states'][row['state']];row['reason']=CATALOG['reasons'][row['reason']]
        row['disturbance']=CATALOG['disturbances'][row['disturbance']]
        rows.append(row)
    record()
    for _ in range(400):
        cmd=CATALOG['disturbances'].index(s['disturbance']) if rows[-1]['state']==s['trigger'] else 0
        lib.step_model(cmd);record()
        if rows[-1]['state'] in ('COMPLETE','FAULT'):break
    else: raise RuntimeError('No terminal state reached in 400 virtual seconds')
    return {'schema_version':1,'source':'simulation','scenario':s,'frames':rows}
def dump(trace):return json.dumps(trace,separators=(',',':'),sort_keys=True)+'\n'
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--case',choices=CATALOG['disturbances'])
    source.add_argument('--scenario',type=Path)
    parser.add_argument('--seed',type=int,default=7)
    parser.add_argument('--target',type=int,default=30)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    try:
        s=json.loads(args.scenario.read_text()) if args.scenario else scenario(CATALOG['disturbances'].index(args.case),args.seed,args.target)
        with tempfile.TemporaryDirectory() as tmp:data=replay(compile_core(Path(tmp)/'model.so'),s)
        if args.output:args.output.write_text(dump(data))
        else:print(dump(data),end='')
    except (ValueError,OSError) as exc:parser.exit(2,str(exc)+'\n')
if __name__=='__main__':main()
