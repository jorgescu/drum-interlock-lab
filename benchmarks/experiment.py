from run import digest
from pathlib import Path
import subprocess
import sys
import tempfile
import importlib.util
spec = importlib.util.spec_from_file_location("drum_plant", Path("simulator/run.py").resolve())
plant = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plant)

def measure(cfg):
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        lib=plant.compile_core(Path(tmp)/"model.so")
        for seed in range(cfg["seed"],cfg["seed"]+cfg["seeds"]):
            for target in cfg["targets"]:
                for i,(_,_,fault,expected) in enumerate(plant.CATALOG["scenarios"]):
                    trace=plant.replay(lib,plant.scenario(i,seed,target))
                    frames=trace["frames"];last=frames[-1]
                    heat=[r for r in frames if r["commands"] & 2]
                    unsafe=[r for r in heat if not (r["state"]=="HEATING" and r["door"] and r["temp_ok"] and r["level"]>=40 and r["temp_dc"]<10*target)]
                    assert not unsafe and last["commands"]==0 and last["reason"]==expected
                    assert [r["tick"] for r in frames]==list(range(len(frames)))
                    rows.append({"seed":seed,"setpoint":target,"scenario":fault,"terminal":last["reason"],"terminalTick":last["tick"],
                                 "commands":last["commands"],"frames":len(frames),"heatingFrames":len(heat),"unsafeHeatingFrames":len(unsafe),
                                 "sensorLevel":last["level"],"plantLevel":last["plant_level"]})
    stuck=next(r for r in rows if r["scenario"]=="STUCK_LEVEL" and r["setpoint"]==30)
    assert (stuck["sensorLevel"],stuck["plantLevel"],stuck["terminalTick"])==(0,100,13)
    return {"datasetHash":digest([(r["scenario"],r["seed"],r["setpoint"]) for r in rows]),"versions":{"cc":subprocess.check_output(["cc","--version"],text=True).splitlines()[0]},
            "observations":{"replays":rows},"timings":{}}
