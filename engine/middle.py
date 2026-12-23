"""Middle Layer — Deterministic Validation, Translation, Dispatch & Verification (v1.1).

Handles rule-based tasks deterministically:
- Construction JSON Schema validation
- System-owned external approval verification
- Duplicate ID, reference, and DAG cycle checks
- Direct relative_placement coordinate calculation
- Blender version compatibility & capability parameter validation
- Internal ordered operation batch preparation
- Execution dispatch to deterministic Output Layer (Blender)
- Programmatic scene verification against explicit numeric tolerances
- Fault-attributed diagnostics (owner: input | middle | output | user)
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .approval import verify_approval_record
from .placement import (
    get_box_dimensions,
    origin_offset_from_center,
    resolve_world_transforms,
)
from .registry import CapabilityRegistry

DEFAULT_BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
POS_TOLERANCE_M = 0.005
DIM_TOLERANCE_M = 0.005
ROT_TOLERANCE_DEG = 0.5


def _load_schema(schemas_dir: Path, name: str) -> dict[str, Any]:
    with open(schemas_dir / name, encoding="utf-8") as f:
        return json.load(f)


def _diag(
    diag_id: str,
    owner: str,
    execution_state: str,
    requirement: str,
    reason: str,
    *,
    object_id: str | None = None,
    relationship_id: str | None = None,
    op_id: str | None = None,
    capability_id: str | None = None,
    recommended_action: str | None = None,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "diagnostic_id": diag_id,
        "owner": owner,
        "execution_state": execution_state,
        "requirement": requirement,
        "reason": reason,
    }
    if object_id:
        d["object_id"] = object_id
    if relationship_id:
        d["relationship_id"] = relationship_id
    if op_id:
        d["op_id"] = op_id
    if capability_id:
        d["capability_id"] = capability_id
    if recommended_action:
        d["recommended_action"] = recommended_action
    return d


def topological_sort_objects(
    objects: list[dict[str, Any]],
    dependencies: list[dict[str, Any]],
) -> list[str]:
    """Topologically sort object IDs respecting dependencies, parents, and relative placement."""
    ids = [obj["id"] for obj in objects]
    id_set = set(ids)
    if len(ids) != len(id_set):
        seen = set()
        for oid in ids:
            if oid in seen:
                raise ValueError(f"Duplicate object ID '{oid}'.")
            seen.add(oid)

    adj: dict[str, set[str]] = defaultdict(set)
    indeg: dict[str, int] = {oid: 0 for oid in ids}

    def add_edge(prereq: str, target: str):
        if prereq not in id_set:
            raise ValueError(f"Dependency references unknown object '{prereq}'.")
        if target not in id_set:
            raise ValueError(f"Dependency targets unknown object '{target}'.")
        if prereq == target:
            raise ValueError(f"Object '{target}' cannot depend on itself.")
        if target not in adj[prereq]:
            adj[prereq].add(target)
            indeg[target] += 1

    for obj in objects:
        if obj.get("parent_id"):
            add_edge(obj["parent_id"], obj["id"])
        if "relative_placement" in obj:
            add_edge(obj["relative_placement"]["reference_object_id"], obj["id"])

    for dep in dependencies:
        for prereq in dep["depends_on"]:
            add_edge(prereq, dep["object_id"])

    queue = deque(oid for oid in ids if indeg[oid] == 0)
    order: list[str] = []
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    if len(order) != len(ids):
        cycle_nodes = sorted(oid for oid in ids if indeg[oid] > 0)
        raise ValueError(f"Circular dependency detected involving: {cycle_nodes}")
    return order


class MiddleLayerEngine:
    def __init__(
        self,
        root_dir: str | Path,
        blender_exe: str = DEFAULT_BLENDER_EXE,
    ):
        self.root_dir = Path(root_dir)
        self.schemas_dir = self.root_dir / "schemas"
        self.blender_exe = blender_exe
        self.output_script = self.root_dir / "engine" / "output_blender.py"

        self.construction_validator = Draft202012Validator(
            _load_schema(self.schemas_dir, "construction.schema.json")
        )
        self.op_result_validator = Draft202012Validator(
            _load_schema(self.schemas_dir, "operation_and_result.schema.json")
        )
        self.report_validator = Draft202012Validator(
            _load_schema(self.schemas_dir, "verification_and_diagnostic.schema.json")
        )
        self.registry = CapabilityRegistry.from_files(
            self.root_dir / "registry" / "capabilities.json",
            self.schemas_dir / "capability_registry_entry.schema.json",
        )

    def query_environment(self) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "env.json"
            proc = subprocess.run(
                [
                    self.blender_exe,
                    "--background",
                    "--factory-startup",
                    "--python",
                    str(self.output_script),
                    "--",
                    "--mode",
                    "env",
                    "--output",
                    str(out_path),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode != 0 or not out_path.exists():
                raise RuntimeError(
                    f"Failed to query Blender environment (exit {proc.returncode}): {proc.stderr.strip()}"
                )
            with open(out_path, encoding="utf-8") as f:
                env = json.load(f)
            self.op_result_validator.validate(env)
            return env

    def _empty_report(
        self, construction: dict[str, Any], status: str = "not_verified", batch_id: str | None = None
    ) -> dict[str, Any]:
        project = construction.get("project", {})
        rep: dict[str, Any] = {
            "schema_version": "1.1",
            "project_id": project.get("project_id", "unknown"),
            "proposal_id": project.get("proposal_id", "unknown"),
            "proposal_version": int(project.get("proposal_version", 1)),
            "overall_status": status,
            "checks": [],
            "diagnostics": [],
        }
        if batch_id:
            rep["batch_id"] = batch_id
        return rep

    def build_operation_batch(
        self,
        construction: dict[str, Any],
        blender_version: str,
        output_dir: Path | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]], list[dict[str, Any]]]:
        """Validate, sort, resolve relative placements, and compile ordered operations."""
        diagnostics: list[dict[str, Any]] = []
        project = construction["project"]
        euler_order = project["conventions"]["euler_order"]
        objects = construction["objects"]
        dependencies = construction.get("dependencies", [])

        try:
            order = topological_sort_objects(objects, dependencies)
            resolved_transforms = resolve_world_transforms(objects, default_euler_order=euler_order)
        except ValueError as exc:
            diagnostics.append(
                _diag(
                    "diag_dag_or_placement",
                    "input",
                    "prevented",
                    "Valid dependencies and spatial placements",
                    str(exc),
                    recommended_action="Fix object IDs, dependencies, or relative_placement references in Construction JSON.",
                )
            )
            return None, {}, diagnostics

        by_id = {obj["id"]: obj for obj in objects}
        mat_by_id = {m["id"]: m for m in construction.get("materials", [])}
        operations: list[dict[str, Any]] = []
        last_op_for_obj: dict[str, str] = {}
        op_idx = 1

        def next_op_id() -> str:
            nonlocal op_idx
            oid = f"op_{op_idx:03d}"
            op_idx += 1
            return oid

        def add_op(
            cap_id: str,
            params: dict[str, Any],
            target_id: str | None = None,
            depends_on: list[str] | None = None,
        ) -> str | None:
            ok, msg = self.registry.check_executable(cap_id, blender_version)
            if not ok:
                diagnostics.append(
                    _diag(
                        f"diag_cap_{op_idx:03d}",
                        "middle",
                        "prevented",
                        f"Compatible registered capability '{cap_id}'",
                        msg,
                        object_id=target_id,
                        capability_id=cap_id,
                    )
                )
                return None
            ok, msg = self.registry.validate_parameters(cap_id, params)
            if not ok:
                diagnostics.append(
                    _diag(
                        f"diag_param_{op_idx:03d}",
                        "middle",
                        "prevented",
                        f"Valid parameters for capability '{cap_id}'",
                        msg,
                        object_id=target_id,
                        capability_id=cap_id,
                    )
                )
                return None
            entry = self.registry.get(cap_id)
            op_id = next_op_id()
            op: dict[str, Any] = {
                "op_id": op_id,
                "capability_id": cap_id,
                "capability_version": entry["version"],
                "parameters": params,
            }
            if target_id:
                op["target_id"] = target_id
            if depends_on:
                op["depends_on"] = list(dict.fromkeys(depends_on))
            operations.append(op)
            if target_id:
                last_op_for_obj[target_id] = op_id
            return op_id

        # 1. Create objects in topological order
        for oid in order:
            obj = by_id[oid]
            tr = resolved_transforms[oid]
            obj_type = obj["type"]
            props = obj.get("properties", {})

            if obj_type == "camera":
                params = {
                    "name": obj.get("name", oid),
                    "lens_mm": float(props.get("lens_mm", 35.0)),
                    "set_active": bool(props.get("set_active", True)),
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("scene.create_camera", params, target_id=oid)
            elif obj_type == "light":
                params = {
                    "name": obj.get("name", oid),
                    "light_type": props.get("light_type", "SUN"),
                    "energy": float(props.get("energy", 3.0)),
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                if "color" in props:
                    params["color"] = props["color"]
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("scene.create_light", params, target_id=oid)
            elif obj_type == "cylinder":
                dims = obj.get("dimensions", {})
                radius = float(dims.get("radius", 0.5))
                height = float(dims.get("height", 1.0))
                ox, oy, oz = origin_offset_from_center(
                    (radius * 2.0, radius * 2.0, height), obj.get("origin")
                )
                params = {
                    "name": obj.get("name", oid),
                    "radius": radius,
                    "height": height,
                    "segments": int(props.get("segments", 32)),
                    "origin_offset": [ox, oy, oz],
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("mesh.create_cylinder", params, target_id=oid)
            elif obj_type == "humanoid":
                dims = obj.get("dimensions", {})
                height = float(dims.get("height", 1.75))
                params = {
                    "name": obj.get("name", oid),
                    "variant": props.get("variant", "male"),
                    "height": height,
                    "has_ponytail": bool(props.get("has_ponytail", props.get("variant") == "female")),
                    "shirt_color": props.get("shirt_color", [0.18, 0.36, 0.65, 1.0]),
                    "trousers_color": props.get("trousers_color", [0.09, 0.09, 0.11, 1.0]),
                    "shoe_color": props.get("shoe_color", [0.92, 0.92, 0.94, 1.0]),
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                for ck in ("skin_color", "hair_color"):
                    if ck in props:
                        params[ck] = props[ck]
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("character.create_humanoid_rigged", params, target_id=oid)
            elif obj_type == "stylized_character":
                character_spec = props.get("character_spec", {})
                if not isinstance(character_spec, dict):
                    raise ValueError(f"Object '{oid}' properties.character_spec must be an object.")
                params = {
                    "name": obj.get("name", oid),
                    "archetype": character_spec.get("archetype", props.get("archetype", "adult_male")),
                    "hair_style": character_spec.get("hair_style", props.get("hair_style", "short_bangs")),
                    "character_spec": character_spec,
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("library.spawn_stylized_character", params, target_id=oid)
            elif obj_type == "dragon_head_sculpt":
                params = {
                    "name": obj.get("name", oid),
                    "scale_factor": float(props.get("scale_factor", 1.0)),
                    "voxel_size": float(props.get("voxel_size", 0.0115)),
                    "jaw_open_deg": float(props.get("jaw_open_deg", 31.0)),
                    "displacement_strength": float(props.get("displacement_strength", 0.012)),
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("sculpt.create_dragon_head", params, target_id=oid)
            elif obj_type == "records_short":
                params = {
                    "name": obj.get("name", oid),
                    "fps": int(props.get("fps", 30)),
                    "frame_start": int(props.get("frame_start", 1)),
                    "frame_end": int(props.get("frame_end", 1020)),
                    "resolution_x": int(props.get("resolution_x", 1080)),
                    "resolution_y": int(props.get("resolution_y", 1920)),
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                if "voiceover_path" in props:
                    params["voiceover_path"] = props["voiceover_path"]
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("production.build_records_short", params, target_id=oid)
            else:
                # Default parametric box-based mesh (slab, wall, door, table, cutter, etc.)
                w, d, h = get_box_dimensions(obj)
                ox, oy, oz = origin_offset_from_center((w, d, h), obj.get("origin"))
                params = {
                    "name": obj.get("name", oid),
                    "width": w,
                    "depth": d,
                    "height": h,
                    "origin_offset": [ox, oy, oz],
                    "position": tr["position"],
                    "rotation_deg": tr["rotation_deg"],
                    "euler_order": tr["euler_order"],
                    "scale": tr["scale"],
                }
                if obj.get("collection"):
                    params["collection"] = obj["collection"]
                add_op("mesh.create_box", params, target_id=oid)

        # 2. Relationships (e.g., boolean cutouts)
        for rel in construction.get("relationships", []):
            if rel["type"] == "cuts_opening":
                deps = [
                    last_op_for_obj[i]
                    for i in (rel["source_id"], rel["target_id"])
                    if i in last_op_for_obj
                ]
                add_op(
                    "mesh.boolean_difference",
                    {
                        "target_object_id": rel["target_id"],
                        "cutter_object_id": rel["source_id"],
                        "delete_cutter": bool(
                            rel.get("parameters", {}).get("delete_cutter", True)
                        ),
                    },
                    target_id=rel["target_id"],
                    depends_on=deps,
                )

        # 3. Parent-child hierarchy
        for oid in order:
            obj = by_id[oid]
            if obj.get("parent_id"):
                pid = obj["parent_id"]
                deps = [last_op_for_obj[i] for i in (pid, oid) if i in last_op_for_obj]
                add_op(
                    "object.set_parent",
                    {"child_id": oid, "parent_id": pid, "keep_world_transform": True},
                    target_id=oid,
                    depends_on=deps,
                )

        # 4. Materials
        for oid in order:
            obj = by_id[oid]
            mat_ref = obj.get("material_ref")
            if mat_ref:
                if mat_ref not in mat_by_id:
                    diagnostics.append(
                        _diag(
                            f"diag_mat_{oid}",
                            "input",
                            "prevented",
                            f"Material reference '{mat_ref}' exists",
                            f"Object '{oid}' references undefined material '{mat_ref}'.",
                            object_id=oid,
                        )
                    )
                    continue
                mat = mat_by_id[mat_ref]
                mp = mat.get("properties", {})
                params = {
                    "target_id": oid,
                    "material_id": mat["id"],
                    "material_name": mat.get("name", mat["id"]),
                }
                for k in (
                    "base_color",
                    "roughness",
                    "metallic",
                    "alpha",
                    "transmission",
                    "emission_color",
                    "emission_strength",
                ):
                    if k in mp:
                        params[k] = mp[k]
                deps = [last_op_for_obj[oid]] if oid in last_op_for_obj else []
                add_op("material.assign_pbr", params, target_id=oid, depends_on=deps)

        # 5. Animations
        for anim in construction.get("animations", []):
            tid = anim["target_id"]
            if tid not in by_id:
                diagnostics.append(
                    _diag(
                        f"diag_anim_{anim['id']}",
                        "input",
                        "prevented",
                        f"Animation target '{tid}' exists",
                        f"Animation '{anim['id']}' targets missing object '{tid}'.",
                        object_id=tid,
                    )
                )
                continue
            ap = anim.get("properties", {})
            params = {
                "target_id": tid,
                "keyframes": anim.get("keyframes", []),
                "euler_order": ap.get("euler_order", euler_order),
            }
            for k in ("fps", "frame_start", "frame_end"):
                if k in ap:
                    params[k] = ap[k]
            deps = [last_op_for_obj[tid]] if tid in last_op_for_obj else []
            cap_id = (
                "animation.keyframe_pose"
                if ap.get("mode") == "pose"
                else "animation.keyframe_transform"
            )
            add_op(cap_id, params, target_id=tid, depends_on=deps)

        # 6. Outputs
        for out in construction.get("outputs", []):
            otype = out["type"]
            op_params = dict(out.get("parameters", {}))
            if output_dir and "filepath" in op_params and not Path(op_params["filepath"]).is_absolute():
                op_params["filepath"] = str((output_dir / op_params["filepath"]).resolve())
            if otype == "blend_file":
                add_op("output.save_blend", op_params)
            elif otype == "render_frame":
                add_op("output.render_frame", op_params)

        if diagnostics:
            return None, resolved_transforms, diagnostics

        batch = {
            "message_type": "operation_batch",
            "schema_version": "1.1",
            "batch_id": f"batch_{project['proposal_id']}_v{project['proposal_version']}",
            "project_id": project["project_id"],
            "proposal_id": project["proposal_id"],
            "proposal_version": project["proposal_version"],
            "operations": operations,
        }
        self.op_result_validator.validate(batch)
        return batch, resolved_transforms, diagnostics

    def _verify_result(
        self,
        construction: dict[str, Any],
        resolved_transforms: dict[str, dict[str, Any]],
        exec_result: dict[str, Any],
    ) -> dict[str, Any]:
        report = self._empty_report(
            construction, status="passed", batch_id=exec_result["batch_id"]
        )
        telemetry_by_id = {t["engine_id"]: t for t in exec_result.get("scene_telemetry", [])}
        deleted_cutters = {
            rel["source_id"]
            for rel in construction.get("relationships", [])
            if rel["type"] == "cuts_opening"
            and rel.get("parameters", {}).get("delete_cutter", True)
        }
        chk_idx = 1

        def add_check(req: str, status: str, **kwargs):
            nonlocal chk_idx
            c = {"check_id": f"chk_{chk_idx:03d}", "requirement": req, "status": status}
            c.update(kwargs)
            report["checks"].append(c)
            chk_idx += 1

        # Record any Blender execution failures first (owner = output)
        for opr in exec_result.get("operation_results", []):
            if opr["status"] in ("failed", "partial"):
                report["diagnostics"].append(
                    _diag(
                        f"diag_exec_{opr['op_id']}",
                        "output",
                        "partially_completed",
                        f"Execute operation '{opr['op_id']}' ({opr['capability_id']})",
                        opr.get("error_message", "Blender operation failed."),
                        object_id=opr.get("target_id"),
                        op_id=opr["op_id"],
                        capability_id=opr["capability_id"],
                    )
                )

        # Verify objects exist by engine_id, dimensions, and world positions
        for obj in construction["objects"]:
            oid = obj["id"]
            if oid in deleted_cutters:
                continue
            tel = telemetry_by_id.get(oid)
            if tel is None:
                add_check(
                    f"Object '{oid}' exists in Blender scene (engine_id='{oid}')",
                    "failed",
                    target_id=oid,
                    expected=oid,
                    actual=None,
                    reason="Missing from returned scene telemetry.",
                )
                report["diagnostics"].append(
                    _diag(
                        f"diag_missing_{oid}",
                        "output",
                        "completed_failed_verification",
                        f"Object '{oid}' present in scene",
                        f"No Blender object with engine_id='{oid}' was found.",
                        object_id=oid,
                    )
                )
                continue

            exp_tr = resolved_transforms[oid]
            act_pos = tel.get("world_position", [0, 0, 0])
            max_pos_err = max(abs(exp_tr["position"][i] - act_pos[i]) for i in range(3))
            pos_ok = max_pos_err <= POS_TOLERANCE_M
            add_check(
                f"Object '{oid}' world position matches target",
                "passed" if pos_ok else "failed",
                target_id=oid,
                expected=exp_tr["position"],
                actual=act_pos,
                tolerance=POS_TOLERANCE_M,
                unit="meters",
            )
            if not pos_ok:
                report["diagnostics"].append(
                    _diag(
                        f"diag_pos_{oid}",
                        "middle",
                        "completed_failed_verification",
                        f"World position for '{oid}' within {POS_TOLERANCE_M}m",
                        f"Expected {exp_tr['position']}, got {act_pos}.",
                        object_id=oid,
                    )
                )

            if obj["type"] not in ("camera", "light", "humanoid", "stylized_character", "dragon_head_sculpt", "records_short") and "dimensions" in obj:
                ew, ed, eh = get_box_dimensions(obj)
                ad = tel.get("dimensions", [0, 0, 0])
                max_dim_err = max(abs(ew - ad[0]), abs(ed - ad[1]), abs(eh - ad[2]))
                dim_ok = max_dim_err <= DIM_TOLERANCE_M
                add_check(
                    f"Object '{oid}' dimensions match specification",
                    "passed" if dim_ok else "failed",
                    target_id=oid,
                    expected=[round(ew, 6), round(ed, 6), round(eh, 6)],
                    actual=ad,
                    tolerance=DIM_TOLERANCE_M,
                    unit="meters",
                )

            if obj["type"] in ("humanoid", "stylized_character"):
                bcount = tel.get("properties", {}).get("bone_count", 0)
                add_check(
                    f"Character '{oid}' has the shared skeletal armature",
                    "passed" if bcount == 19 else "failed",
                    target_id=oid,
                    expected="19 bones",
                    actual=bcount,
                )

                if obj["type"] == "stylized_character":
                    body_id = f"{oid}_body"
                    body_tel = telemetry_by_id.get(body_id)
                    body_props = (body_tel or {}).get("properties", {})
                    if body_tel is None:
                        add_check(
                            f"Character '{oid}' body mesh skinning telemetry is present",
                            "failed",
                            target_id=body_id,
                            reason="No body mesh telemetry was returned.",
                        )
                    else:
                        add_check(
                            f"Character '{oid}' body mesh is parented to its armature object",
                            "passed" if body_tel.get("parent_engine_id") == oid else "failed",
                            target_id=body_id,
                            expected=oid,
                            actual=body_tel.get("parent_engine_id"),
                        )
                        modifier_target = body_props.get("armature_modifier_target_engine_id")
                        modifier_ok = (
                            body_props.get("armature_modifier_count") == 1
                            and modifier_target == oid
                        )
                        add_check(
                            f"Character '{oid}' Armature modifier targets the actual rig object",
                            "passed" if modifier_ok else "failed",
                            target_id=body_id,
                            expected={"count": 1, "target_engine_id": oid},
                            actual={
                                "count": body_props.get("armature_modifier_count"),
                                "target_engine_id": modifier_target,
                                "target_object_name": body_props.get("armature_modifier_target_object_name"),
                                "target_data_name": body_props.get("armature_modifier_target_data_name"),
                            },
                        )

                        expected_groups = set(
                            tel.get("properties", {}).get("bones", [])
                        )
                        actual_groups = set(body_props.get("vertex_group_names", []))
                        groups_ok = len(expected_groups) == 19 and actual_groups == expected_groups
                        add_check(
                            f"Character '{oid}' body has vertex groups matching all 19 bones",
                            "passed" if groups_ok else "failed",
                            target_id=body_id,
                            expected=sorted(expected_groups),
                            actual=sorted(actual_groups),
                        )

                        weighted_counts = body_props.get(
                            "vertex_group_weighted_vertex_counts", {}
                        )
                        deform_bones = expected_groups - {"root"}
                        missing_weighted = sorted(
                            name for name in deform_bones
                            if int(weighted_counts.get(name, 0)) <= 0
                        )
                        root_control_ok = (
                            body_props.get("root_group_role")
                            == "non_deforming_global_control"
                            and int(weighted_counts.get("root", 0)) == 0
                        )
                        add_check(
                            f"Character '{oid}' all 18 deform bones have meaningful vertex weights",
                            "passed" if not missing_weighted else "failed",
                            target_id=body_id,
                            expected="Every non-root bone has weighted vertices",
                            actual={
                                "missing_weighted_bones": missing_weighted,
                                "weighted_vertex_counts": weighted_counts,
                            },
                        )
                        add_check(
                            f"Character '{oid}' root remains a non-deforming control bone",
                            "passed" if root_control_ok else "failed",
                            target_id=body_id,
                            expected="root group has no deform weights and is marked control-only",
                            actual={
                                "root_weighted_vertex_count": weighted_counts.get("root", 0),
                                "root_group_role": body_props.get("root_group_role"),
                            },
                        )

                        vertex_count = int(body_props.get("vertex_count", 0))
                        weighted_vertex_count = int(body_props.get("weighted_vertex_count", 0))
                        unweighted_vertex_count = int(body_props.get("unweighted_vertex_count", -1))
                        coverage_ok = (
                            vertex_count > 0
                            and weighted_vertex_count == vertex_count
                            and unweighted_vertex_count == 0
                        )
                        add_check(
                            f"Character '{oid}' body skin weights cover every mesh vertex",
                            "passed" if coverage_ok else "failed",
                            target_id=body_id,
                            expected={"weighted_vertex_count": vertex_count, "unweighted_vertex_count": 0},
                            actual={
                                "weighted_vertex_count": weighted_vertex_count,
                                "unweighted_vertex_count": unweighted_vertex_count,
                            },
                        )

                        weight_min = float(body_props.get("weight_sum_min", 0.0))
                        weight_max = float(body_props.get("weight_sum_max", 0.0))
                        normalized_ok = (
                            coverage_ok
                            and abs(weight_min - 1.0) <= 1e-4
                            and abs(weight_max - 1.0) <= 1e-4
                        )
                        add_check(
                            f"Character '{oid}' skin weights are normalized per vertex",
                            "passed" if normalized_ok else "failed",
                            target_id=body_id,
                            expected={"minimum_sum": 1.0, "maximum_sum": 1.0, "tolerance": 1e-4},
                            actual={"minimum_sum": weight_min, "maximum_sum": weight_max},
                        )

                        deformation_tests = body_props.get(
                            "skinning_deformation_tests", []
                        )
                        deformation_by_bone = {
                            item.get("bone"): item for item in deformation_tests
                        }
                        failed_deformation = sorted(
                            name for name in deform_bones
                            if not deformation_by_bone.get(name, {}).get("passed", False)
                        )
                        add_check(
                            f"Character '{oid}' each deform bone moves its weighted mesh region",
                            "passed" if not failed_deformation else "failed",
                            target_id=body_id,
                            expected="All 18 deform bones produce measurable mesh deformation",
                            actual={
                                "failed_bones": failed_deformation,
                                "tests": deformation_tests,
                            },
                        )

                        animation_mesh_tests = body_props.get(
                            "animation_mesh_deformation_tests", []
                        )
                        animation_test_by_frame = {
                            int(item.get("frame", -1)): item
                            for item in animation_mesh_tests
                        }
                        expected_animation_frames = sorted({
                            int(keyframe["frame"])
                            for animation in construction.get("animations", [])
                            if animation.get("target_id") == oid
                            for keyframe in animation.get("keyframes", [])
                        })
                        frame_coverage_ok = (
                            bool(expected_animation_frames)
                            and set(animation_test_by_frame) == set(expected_animation_frames)
                        )
                        animation_mesh_ok = (
                            frame_coverage_ok
                            and all(
                                animation_test_by_frame[frame].get("passed", False)
                                for frame in expected_animation_frames
                            )
                        )
                        add_check(
                            f"Character '{oid}' body mesh deforms through the complete animation",
                            "passed" if animation_mesh_ok else "failed",
                            target_id=body_id,
                            expected={
                                "sampled_frames": expected_animation_frames,
                                "intermediate_frames": "measurable mesh movement",
                                "final_frame": "returns to first-frame pose",
                            },
                            actual={
                                "frame_coverage_ok": frame_coverage_ok,
                                "tests": animation_mesh_tests,
                            },
                        )

            if obj["type"] == "dragon_head_sculpt":
                # Sum vertices across sculpted child meshes reported in telemetry
                prefix = f"{oid}_"
                total_verts = sum(
                    t.get("properties", {}).get("vertex_count", 0)
                    for k, t in telemetry_by_id.items()
                    if k.startswith(prefix)
                )
                add_check(
                    f"Dragon sculpt '{oid}' has high-resolution organic geometry",
                    "passed" if total_verts >= 10000 else "failed",
                    target_id=oid,
                    expected=">= 10000 vertices",
                    actual=total_verts,
                )

            if obj["type"] == "records_short":
                b_tel = telemetry_by_id.get(f"{oid}_balthazar")
                g_tel = telemetry_by_id.get(f"{oid}_guide")
                t_tel = telemetry_by_id.get("short_tether")
                add_check(
                    "Balthazar skeletal armature created",
                    "passed" if (b_tel and b_tel.get("properties", {}).get("bone_count", 0) >= 16) else "failed",
                    target_id=f"{oid}_balthazar",
                    expected=">= 16 bones",
                    actual=(b_tel or {}).get("properties", {}).get("bone_count", 0),
                )
                add_check(
                    "Guide Runner skeletal armature created",
                    "passed" if (g_tel and g_tel.get("properties", {}).get("bone_count", 0) >= 16) else "failed",
                    target_id=f"{oid}_guide",
                    expected=">= 16 bones",
                    actual=(g_tel or {}).get("properties", {}).get("bone_count", 0),
                )
                add_check(
                    "Dynamic tether curve present in scene",
                    "passed" if t_tel is not None else "failed",
                    target_id="short_tether",
                    expected="short_tether",
                    actual=t_tel["engine_id"] if t_tel else None,
                )

            # Verify resting on floor / support when relation == on_top_of
            rp = obj.get("relative_placement")
            if rp and rp["relation"] == "on_top_of":
                ref_tel = telemetry_by_id.get(rp["reference_object_id"])
                if ref_tel and "bbox_world_max" in ref_tel and "bbox_world_min" in tel:
                    exp_z = ref_tel["bbox_world_max"][2] + float(rp.get("offset", [0, 0, 0])[2])
                    act_z = tel["bbox_world_min"][2]
                    ok = abs(exp_z - act_z) <= POS_TOLERANCE_M
                    add_check(
                        f"Object '{oid}' rests on top of '{rp['reference_object_id']}'",
                        "passed" if ok else "failed",
                        target_id=oid,
                        expected=round(exp_z, 6),
                        actual=round(act_z, 6),
                        tolerance=POS_TOLERANCE_M,
                        unit="meters",
                    )

        # Verify animations sampled across keyframes
        for anim in construction.get("animations", []):
            tid = anim["target_id"]
            tel = telemetry_by_id.get(tid)
            samples = (tel or {}).get("properties", {}).get("sampled_frames", {})
            for kf in anim.get("keyframes", []):
                fr = str(int(kf["frame"]))
                if fr not in samples:
                    add_check(
                        f"Animation '{anim['id']}' sampled at frame {fr}",
                        "failed",
                        target_id=tid,
                        reason="Missing frame sample in telemetry.",
                    )
                    continue
                if "rotation_deg" in kf:
                    exp_r = [float(x) for x in kf["rotation_deg"]]
                    act_r = samples[fr]["rotation_euler_deg"]
                    err = max(abs(exp_r[i] - act_r[i]) for i in range(3))
                    ok = err <= ROT_TOLERANCE_DEG
                    add_check(
                        f"Animation '{anim['id']}' rotation at frame {fr}",
                        "passed" if ok else "failed",
                        target_id=tid,
                        expected=exp_r,
                        actual=act_r,
                        tolerance=ROT_TOLERANCE_DEG,
                        unit="degrees",
                    )
                for bone_name, bone_values in kf.get("bones", {}).items():
                    if "rotation_deg" in bone_values:
                        exp_bone_r = [float(x) for x in bone_values["rotation_deg"]]
                        act_bone_r = samples[fr].get("pose_bones_deg", {}).get(
                            bone_name, [0.0, 0.0, 0.0]
                        )
                        bone_rot_err = max(
                            abs(exp_bone_r[i] - act_bone_r[i]) for i in range(3)
                        )
                        bone_rot_ok = bone_rot_err <= ROT_TOLERANCE_DEG
                        add_check(
                            f"Animation '{anim['id']}' bone '{bone_name}' rotation at frame {fr}",
                            "passed" if bone_rot_ok else "failed",
                            target_id=tid,
                            expected=exp_bone_r,
                            actual=act_bone_r,
                            tolerance=ROT_TOLERANCE_DEG,
                            unit="degrees",
                        )
                    if "location" in bone_values:
                        exp_bone_loc = [float(x) for x in bone_values["location"]]
                        act_bone_loc = samples[fr].get("pose_bones_location", {}).get(
                            bone_name, [0.0, 0.0, 0.0]
                        )
                        bone_loc_err = max(
                            abs(exp_bone_loc[i] - act_bone_loc[i]) for i in range(3)
                        )
                        bone_loc_ok = bone_loc_err <= POS_TOLERANCE_M
                        add_check(
                            f"Animation '{anim['id']}' bone '{bone_name}' location at frame {fr}",
                            "passed" if bone_loc_ok else "failed",
                            target_id=tid,
                            expected=exp_bone_loc,
                            actual=act_bone_loc,
                            tolerance=POS_TOLERANCE_M,
                            unit="meters",
                        )

        # Verify declared output files exist
        artifacts = [Path(p) for p in exec_result.get("output_artifacts", [])]
        for out in construction.get("outputs", []):
            if out["type"] in ("blend_file", "render_frame"):
                expected_name = Path(out.get("parameters", {}).get("filepath", "")).name
                found = [
                    str(p)
                    for p in artifacts
                    if p.exists() and (not expected_name or p.name == expected_name)
                ]
                ok = len(found) > 0
                add_check(
                    f"Output '{out['id']}' ({out['type']}) created on disk",
                    "passed" if ok else "failed",
                    expected=expected_name or "file exists",
                    actual=found[0] if found else None,
                )

        if any(c["status"] == "failed" for c in report["checks"]) or report["diagnostics"]:
            report["overall_status"] = "failed"
        elif all(c["status"] == "passed" for c in report["checks"]):
            report["overall_status"] = "passed"
        else:
            report["overall_status"] = "not_verified"

        self.report_validator.validate(report)
        return report

    def run_build(
        self,
        construction: dict[str, Any],
        approval_record: dict[str, Any] | None,
        output_dir: str | Path,
    ) -> dict[str, Any]:
        out_dir = Path(output_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)

        # 1. Schema validation (deterministic)
        errors = sorted(
            self.construction_validator.iter_errors(construction),
            key=lambda e: list(e.path),
        )
        if errors:
            rep = self._empty_report(construction, status="failed")
            rep["diagnostics"].append(
                _diag(
                    "diag_schema",
                    "input",
                    "prevented",
                    "Construction JSON conforms to schemas/construction.schema.json",
                    errors[0].message,
                )
            )
            self.report_validator.validate(rep)
            return {"report": rep, "batch": None, "execution_result": None}

        # 2. External approval verification (deterministic, system-owned)
        ok, msg = verify_approval_record(construction, approval_record)
        if not ok:
            rep = self._empty_report(construction, status="failed")
            rep["diagnostics"].append(
                _diag(
                    "diag_approval",
                    "user",
                    "prevented",
                    "Valid external approval record bound to proposal hash",
                    msg,
                    recommended_action="Obtain user approval to generate an external approval record before execution.",
                )
            )
            self.report_validator.validate(rep)
            return {"report": rep, "batch": None, "execution_result": None}

        # 3. Query Blender environment version (deterministic)
        try:
            env = self.query_environment()
        except Exception as exc:
            rep = self._empty_report(construction, status="failed")
            rep["diagnostics"].append(
                _diag(
                    "diag_env",
                    "output",
                    "prevented",
                    "Accessible Blender execution environment",
                    str(exc),
                )
            )
            self.report_validator.validate(rep)
            return {"report": rep, "batch": None, "execution_result": None}

        # 4. Translate JSON to ordered operation batch (deterministic)
        batch, resolved_transforms, diags = self.build_operation_batch(
            construction, env["blender_version"], output_dir=out_dir
        )
        if diags or batch is None:
            rep = self._empty_report(construction, status="failed")
            rep["diagnostics"].extend(diags)
            self.report_validator.validate(rep)
            return {"report": rep, "batch": None, "execution_result": None}

        # 5. Dispatch batch to deterministic Blender Output Layer
        batch_path = out_dir / "operation_batch.json"
        result_path = out_dir / "execution_result.json"
        with open(batch_path, "w", encoding="utf-8") as f:
            json.dump(batch, f, indent=2)

        proc = subprocess.run(
            [
                self.blender_exe,
                "--background",
                "--factory-startup",
                "--python",
                str(self.output_script),
                "--",
                "--mode",
                "execute",
                "--input",
                str(batch_path),
                "--output",
                str(result_path),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0 or not result_path.exists():
            rep = self._empty_report(construction, status="failed", batch_id=batch["batch_id"])
            rep["diagnostics"].append(
                _diag(
                    "diag_blender_run",
                    "output",
                    "partially_completed",
                    "Blender execution completes and writes execution_result.json",
                    f"Blender exited with {proc.returncode}: {proc.stderr.strip()}",
                )
            )
            self.report_validator.validate(rep)
            return {"report": rep, "batch": batch, "execution_result": None}

        with open(result_path, encoding="utf-8") as f:
            exec_result = json.load(f)
        self.op_result_validator.validate(exec_result)

        # 6. Programmatic verification with explicit tolerances
        report = self._verify_result(construction, resolved_transforms, exec_result)
        report_path = out_dir / "verification_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        return {"report": report, "batch": batch, "execution_result": exec_result}
