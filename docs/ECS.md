# Mossrail ECS (spec §3)

Mossrail's native C++ ECS library lives in `core/ecs.hpp` and `core/ecs.cpp`.
Each world owns its entity slots and reflected component definitions.
Components use schema-validated flat records with boolean, signed 64-bit
integer, finite number and short string fields. An empty record is a tag.
Each type stores its own ordered sparse rows; queries start with the smallest
required store (or live slots if there is no required type), then check all
required/excluded components. Rows are always returned in ascending slot
order, regardless of filter order. Pagination is positional within that
snapshot; it is not stable after editing.

## Typed gameplay storage

`core/runtime_ecs.hpp` provides `ecs::RuntimeWorld<T...>`, with native
component pools, generation checks, insertion/removal and deterministic
slot-order queries. Handles are local to a world; component references are
invalidated by removal, replacement or a growing component store. The
`each` callback may mutate component values, not the registry structure.
This path uses no JSON conversions or allocations to access a component
during a simulation tick, and works with the WebAssembly no-exceptions
build. The reflected ECS below is still the interchange and authoring layer.
The two registries share the handle type, not one backing store.

Each 2D `Scene` creates a player entity with a physics body and a
`PlayerController2D` component. Movement, gravity, collisions, moving
platform carry, input edges, jumping, landing, sprite direction and camera
look-ahead access those live components. NPC position and colliders and moving
platform bounds are also live typed components; dialogue and 2D rendering
read those positions directly. Collision traverses stable authored order
using indexed read-only views over component storage, without maintaining
a second mutable array of boxes. Global progression and particles remain
outside the registry.

## Native entry point

```sh
engine ecs apply BATCH.json
engine ecs apply BATCH.json --summary # no snapshot, for lower context use
engine ecs import-scene SCENE.json > authoring-world.json # raw standalone snapshot
```

The following batch defines types, creates an entity, writes a component
and reads it with a bounded, projected query:

```json
{
  "version": 1,
  "ops": [
    {"op":"define","type":"Position","fields":{"x":"number","y":"number"}},
    {"op":"define","type":"Hidden","fields":{}},
    {"op":"spawn","as":"player"},
    {"op":"set","entity":"player","type":"Position","data":{"x":24,"y":12}},
    {"op":"query","all":["Position"],"none":["Hidden"],"select":["Position"],"limit":8}
  ]
}
```

- Optional root `world` accepts the prior successful response's `world` exactly.
  It includes component schemas, rows, live slots and vacant-slot generations.
  It is not automatically written to disk. No batch changes escape until
  all operations pass.
- Optional root `scene` accepts a version-1 JSON scene exported by the existing
  editor, including nodes listed before their parents. It is mutually exclusive
  with `world`. Mossrail's actual scene resolver validates and computes the
  affine matrices. The resulting ECS rows are `SceneNode`, `Transform2D`,
  `WorldAffine2D`, and (when parented) `Parent`. Call
  `{"op":"resolve_transforms_2d"}` after changes to `Transform2D` or `Parent`.
  It regenerates all derived rows, removes stale derived rows, rejects
  missing/stale parents and cycles, and returns `resolved`, the row count.
  It uses the same affine solver as scene rendering, validates before changing
  derived rows, and has a 16,384-node limit and 70,000 units of work per batch.
  Ordinary `set`, `remove` and `get` do not implicitly invoke systems.
  To bring local transforms and parent edits back to a scene, use the separate
  read-only `scene ecs-plan` and the existing revision-checked edit transaction.
- `define`: register `type` and `fields`. Fields are all required and additional
  data fields are forbidden. A type cannot be redefined within a world.
- `spawn`: create an entity and return its `{slot,generation}` handle. Optional
  `as` binds an alias for this batch, not a globally persistent identifier.
- `destroy`: invalidate `entity` and remove all its components. Handles are
  world-relative. Reuse increments the generation; exhaustion permanently
  retires the slot instead of wrapping. `alive` checks a handle without mutating.
- `set`: add/replace a `type` with valid `data` on `entity`. `get`: get the
  component or null when absent. `remove` returns whether a row was removed.
  Each takes a literal handle or a prior `spawn` alias as `entity`.
- `query`: optional `all`, `none`, `select`, `offset`, `limit`; empty filters
  select all live entities. The default limit is 25, maximum 250; zero
  requests totals only. Projection allows up to 8 types and omits absent values.
- Success: exit 0, one JSON object containing `ok`, `version`, `results` and
  optionally `world`. Failure: exit 2, one JSON object containing `ok:false`,
  stable `code`, `message`, and zero-based `operation_index` (0 for failures
  before operations). No partial snapshots or results. Codes:
  `MR_ECS_INPUT`, `MR_ECS_JSON`, `MR_ECS_DUPLICATE_TYPE`, `MR_ECS_UNKNOWN_TYPE`,
  `MR_ECS_STALE_ENTITY`, `MR_ECS_COMPONENT_SCHEMA`, `MR_ECS_SCENE_INVALID`,
  `MR_ECS_TRANSFORM_INVALID`, `MR_ECS_LIMIT`, `MR_ECS_RUNTIME`.
- The CLI imposes an 8 MiB file limit, nesting limit, explicit operation,
  query-work, row and byte budgets. No scripts, models or network are invoked.

In C++, use `pixel::ecs::World`. Calls require external synchronization.
Do not keep the pointer returned by `get` past a component overwrite,
removal, entity destruction, or world relocation. Types and handles are
world-relative and must not be mixed across unrelated snapshots.

## Inspect a native gameplay run

```sh
build/engine --project demos/portable/ronda-neon --input demos/portable/ronda-neon/input.json \
  --frames 200 --capture 1 --scale 1 --out /tmp/mossrail-run --ecs 1
```

Optional `--ecs 1` emits `world.ecs.json` in the run output. The document is
directly accepted as the `world` input of a later `engine ecs apply` batch.
The capture is taken after the final tick by default. Add
`--ecs-frame N` with `--ecs 1` to inspect one chosen zero-based tick;
the replay still runs to completion. Components include `RuntimeEntity`,
`Aabb2D`, `Transform2D` and `WorldAffine2D`. The player's typed components
are read directly from the live registry and reflected as `Velocity2D`,
`GroundContact`, `PlayerController2D` and `EcsCapture`. The latter reports
the source tick, runtime handle and support index (-1 for no moving platform).
`previous_input_mask` holds input at the end of the captured tick: left=1,
right=2, up=4, down=8, jump=16 and interact=32. The handle of a reflected snapshot row is local to that snapshot.
`RuntimeHandle2D` supplies the original slot and generation for each captured
entity. The player's `runtime_slot` and `runtime_generation` are also kept in
`EcsCapture` for compatibility.
Add `--headless 1` to bypass rasterization and PCM synthesis for gameplay QA.
Do not pass `--scale`, `--capture` or `--screenshots` in that mode. It
writes normal state, events and collisions, but no render or audio artifacts.
`visual_diagnostics:false` marks the absence of sprite overlap and clipping
warnings; compare headless recordings with headless recordings for strict QA.
Use a fresh output directory for each replay.

The snapshot covers the same player, actors and moving platforms as
the telemetry entity array. Platform transforms use AABB origin; other
pivots match telemetry. Particle data, map, UI and content are not ECS
entities in this output. A snapshot is not a save game, live debugger,
or way to overwrite the player. Default replay output is unchanged.

## Coverage and limits

`make test` verifies strict schemas, stale handles after reuse, exhaustion
semantics, response atomicity, restore, and 100 deterministic filter and
pagination cases. It also checks actual runtime capture, byte-identical
telemetry/PNG/GIF/WAV with and without capture, derived affine matrices,
deep hierarchy, work budgets, and invalid parents. `make test-tools`
tests the authoring round trip via CLI, RPC and MCP plus native rendering.

This is **not all of §3**. ECS owns the 2D player body and controller, NPC
pivots and colliders, and moving platform bounds. Project definitions, particles
and global progression are not ECS-owned. There is no general scheduler,
migration to archetypes,
parallel queries, interactive runtime editing, save/restore, replication, or
cross-world stable IDs. Selected-tick snapshot export is native CLI only;
the browser uses the same gameplay storage but has no new capture UI.
