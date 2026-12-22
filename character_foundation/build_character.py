"""Build a character from a compact JSON specification."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

FEATURES=("eyes","brows","nose","mouth","ears","hair","moustache","goatee")
DEFAULT={f:f in ("eyes","brows","nose","mouth","ears") for f in FEATURES}
HERE=Path(__file__).resolve().parent

def read_spec(path):
    return json.load(sys.stdin) if path=="-" else json.loads(Path(path).read_text(encoding="utf8"))

def feature_map(value):
    if isinstance(value,list):
        if any(not isinstance(f,str) or f not in FEATURES for f in value) or len(set(value))!=len(value):
            raise ValueError("Invalid or duplicate feature name")
        return {f:f in value for f in FEATURES}
    if isinstance(value,dict) and all(k in FEATURES and type(v) is bool for k,v in value.items()):
        return value
    raise ValueError("features must be a name list or a boolean object")

def merge(base,patch):
    if not isinstance(base,dict) or not isinstance(patch,dict):
        raise ValueError("Specifications must be JSON objects")
    result={**base}
    for key,value in patch.items():
        if key=="features":
            prior=feature_map(result.get(key,DEFAULT))
            change=feature_map(value)
            result[key]=change if isinstance(value,list) else {**prior,**change}
        elif isinstance(value,dict) and isinstance(result.get(key),dict):
            result[key]=merge(result[key],value)
        else: result[key]=value
    return result

def validate(spec):
    schema=json.loads((HERE/"character_spec.schema.json").read_text(encoding="utf8"))["properties"]
    if set(spec)-set(schema): raise ValueError("Unknown specification field")
    feature_map(spec.get("features",DEFAULT))
    for field in ("colors","head_shape","body_shape"):
        values=spec.get(field,{})
        props=schema[field]["properties"]
        if not isinstance(values,dict) or set(values)-set(props):
            raise ValueError("Unknown "+field+" setting")
        for key,value in values.items():
            rule=props[key]
            if rule["type"]=="string":
                valid=isinstance(value,str) and re.fullmatch(rule["pattern"],value)
            else:
                valid=type(value) in (int,float) and math.isfinite(value) and rule["minimum"]<=value<=rule["maximum"]
            if not valid: raise ValueError("Invalid "+field+"."+key)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec",required=True,help="JSON file or - for stdin")
    parser.add_argument("--base-spec",help="Optional JSON base for partial overrides")
    parser.add_argument("--output",default="build_output/character_custom")
    parser.add_argument("--blender",default=shutil.which("blender") or
        r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--validate-only",action="store_true")
    mode.add_argument("--preview-only",action="store_true")
    mode.add_argument("--renders",action="store_true",help="Also render the full inspection set")
    parser.add_argument("--verbose",action="store_true",help="Send Blender logs to stderr")
    args=parser.parse_args()
    try:
        base=read_spec(args.base_spec) if args.base_spec else {}
        if args.base_spec=="-" and args.spec=="-": raise ValueError("Only one input can use stdin")
        spec=merge(merge({},base),read_spec(args.spec))
        validate(spec)
        features={**DEFAULT,**feature_map(spec.get("features",DEFAULT))}
        env=os.environ.copy()
        for key in ("CHARACTER_FEATURES","CHARACTER_COLORS","CHARACTER_HEAD_SHAPE",
                    "CHARACTER_BODY_SHAPE","CHARACTER_VALIDATE_ONLY","CHARACTER_PREVIEW_ONLY",
                    "CHARACTER_SKIP_RENDERS"):
            env.pop(key,None)
        output=Path(args.output).resolve()
        env["CHARACTER_OUTPUT"]=str(output)
        env["CHARACTER_FEATURES"]=json.dumps(features)
        for field,key in (("colors","CHARACTER_COLORS"),("head_shape","CHARACTER_HEAD_SHAPE"),
                          ("body_shape","CHARACTER_BODY_SHAPE")):
            if field in spec: env[key]=json.dumps(spec[field])
        if args.validate_only: env["CHARACTER_VALIDATE_ONLY"]="1"
        elif args.preview_only: env["CHARACTER_PREVIEW_ONLY"]="1"
        elif not args.renders: env["CHARACTER_SKIP_RENDERS"]="1"
        proc=subprocess.run([args.blender,"--background","--factory-startup",
            "--python-exit-code","1","--python",str(HERE/"build_reusable.py")],
            env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")
        if args.verbose: print(proc.stdout,file=sys.stderr)
        markers=[line.split("CHARACTER_RESULT ",1)[1] for line in proc.stdout.splitlines()
                 if "CHARACTER_RESULT " in line]
        result=json.loads(markers[-1]) if markers else {"ok":False}
        if proc.returncode or not result.get("ok"):
            output.mkdir(parents=True,exist_ok=True)
            log=output/"build_error.log"
            log.write_text(proc.stdout,encoding="utf8")
            result.update(ok=False,error="Blender build or validation failed",log=str(log))
            print(json.dumps(result,separators=(",",":")))
            return 1
        if not args.validate_only:
            result["output"]=str(output)
            if not args.preview_only: result["blend"]=str(output/"humanoid_foundation.blend")
        print(json.dumps(result,separators=(",",":")))
        return 0
    except (ValueError,TypeError,OSError) as exc:
        print(json.dumps({"ok":False,"error":str(exc)},separators=(",",":")))
        return 1

if __name__=="__main__":
    raise SystemExit(main())
