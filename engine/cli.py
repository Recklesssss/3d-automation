"""Minimal CLI for the v1.1 AI-to-3D Translation Engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .approval import create_approval_record
from .middle import DEFAULT_BLENDER_EXE, MiddleLayerEngine


def main() -> int:
    parser = argparse.ArgumentParser(description="AI-to-3D Translation Engine (v1.1)")
    parser.add_argument(
        "--root", default=str(Path(__file__).resolve().parent.parent)
    )
    parser.add_argument("--blender", default=DEFAULT_BLENDER_EXE)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("env", help="Query installed Blender environment info.")

    p_app = sub.add_parser("approve", help="Create external approval record.")
    p_app.add_argument("--construction", required=True)
    p_app.add_argument("--approved-by", required=True)
    p_app.add_argument("--output", required=True)

    p_bld = sub.add_parser("build", help="Validate, execute in Blender, and verify.")
    p_bld.add_argument("--construction", required=True)
    p_bld.add_argument("--approval", required=True)
    p_bld.add_argument("--output-dir", required=True)

    args = parser.parse_args()
    engine = MiddleLayerEngine(args.root, blender_exe=args.blender)

    if args.command == "env":
        print(json.dumps(engine.query_environment(), indent=2))
        return 0

    if args.command == "approve":
        with open(args.construction, encoding="utf-8") as f:
            construction = json.load(f)
        record = create_approval_record(construction, approved_by=args.approved_by)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
        print(json.dumps(record, indent=2))
        return 0

    if args.command == "build":
        with open(args.construction, encoding="utf-8") as f:
            construction = json.load(f)
        approval = None
        if Path(args.approval).exists():
            with open(args.approval, encoding="utf-8") as f:
                approval = json.load(f)
        result = engine.run_build(construction, approval, args.output_dir)
        print(json.dumps(result["report"], indent=2))
        return 0 if result["report"]["overall_status"] == "passed" else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
