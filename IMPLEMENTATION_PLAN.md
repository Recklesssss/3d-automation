# AI-to-3D Translation Engine — v1.1 Implementation Plan

## Objective
Build the minimum working, deterministic implementation of the agreed **three-layer v1.1 architecture** against the installed **Blender 5.1.0** environment, strictly conforming to the three v1.1 specs and the four companion Draft 2020-12 JSON schemas in `schemas/`.

## Boundaries Kept
- **Three layers only:** Input (AI / Construction JSON) → Middle (deterministic core) → Output (deterministic Blender worker).
- **No AI in Output Layer.**
- **No self-signed approval:** Approval records are created externally and bound to `proposal_id`, `proposal_version`, and SHA-256 `content_hash`.
- **No general-purpose constraint solver:** Relative placement handles direct reference-to-object relationships deterministically.
- **No speculative systems:** No UI platform, no capability marketplace/SDK, no vision QA, no autonomous repair loop, no multi-tier approval.

## Modules & Responsibilities

| Path | Layer | Responsibility |
| :--- | :--- | :--- |
| `registry/capabilities.json` | Shared | Initial seed Capability Registry entries conforming to `schemas/capability_registry_entry.schema.json` (open to all future Blender capabilities). |
| `engine/approval.py` | System / Middle | Computes canonical SHA-256 hash of a Construction JSON proposal, creates external approval records, and verifies approval integrity before execution. |
| `engine/registry.py` | Middle (Deterministic) | Loads and schema-validates registry entries, checks capability status (`validated`/`registered`), validates `parameters_schema`, and verifies Blender version compatibility. |
| `engine/placement.py` | Middle (Deterministic) | Resolves direct `relative_placement` (`on_top_of`, `offset_from`, `adjacent_to`, `attached_to`, `aligned_with`, `embedded_in`) using reference bounds, anchors, origins, and offsets with cycle detection. |
| `engine/middle.py` | Middle (Deterministic) | Validates Construction JSON & approval record, runs DAG topological sort & cycle detection, translates to ordered `operation_batch`, queries Output `environment_info`, runs Blender, verifies `scene_telemetry` with explicit numeric tolerances, and emits `verification_and_diagnostic` reports with `owner` attribution. |
| `engine/output_blender.py` | Output (Deterministic) | Runs headless inside Blender (`blender --background --python`). Supports `env` and `execute` modes. Uses `bpy.data`/`bmesh`, persists `obj["engine_id"]`, executes supplied operations in order, saves editable `.blend`, and reports factual `execution_result` telemetry. |
| `engine/cli.py` | Entry point | Minimal CLI commands: `env`, `approve`, `build`. |
| `examples/room_with_hinged_door.json` | Example | Valid v1.1 Construction JSON with floor, wall + doorway opening, hinged door (left-edge pivot + 2s rotation animation), table (`relative_placement`), materials, camera, light, and `.blend` output. |
| `tests/test_engine.py` | Verification | Automated unit tests + live Blender 5.1.0 end-to-end build and verification test. |

## Verification Criteria
1. All registry entries, generated `operation_batch`, returned `execution_result`, and produced `verification_and_diagnostic` report validate cleanly against `schemas/*.schema.json`.
2. Missing/tampered approval records are rejected before calling Blender (`owner = "user"` / `"input"`, `execution_state = "prevented"`).
3. Dependency cycles and duplicate IDs are caught deterministically before execution.
4. `examples/room_with_hinged_door.json` builds a real editable `.blend` file in Blender 5.1.0 with:
   - Persisted `engine_id` custom property on every object.
   - Doorway opening cut through the wall.
   - Hinged door with left-edge origin rotating `0° → 90°` from frame 1 to frame 60 (30 fps).
   - Table resting on top of the floor within numeric tolerance (`±0.005 m`).
   - All programmatic verification checks passing with recorded `expected`, `actual`, and `tolerance`.
