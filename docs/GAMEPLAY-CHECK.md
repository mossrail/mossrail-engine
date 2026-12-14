# Gameplay invariants v1

A local, read-only CI gate for the native engine's version 1 telemetry. It runs
without an editor, network access, a model, executable rules, or dependencies
beyond Python. Feed it telemetry from a project's own reproducible input
sequence. It checks what the trace shows; passing a trace is not a universal
proof that a level has no softlocks or that no other input can trigger a bug.

## Run

From the source root after building:

    build/engine --project demos/portable/ronda-neon --frames 200 \
      --input demos/portable/ronda-neon/input.json --out /tmp/qa-run --scale 1 --capture 1

Save project-specific rules in a JSON file:

    {"version":1,"rules":[
      {"id":"goal-reached","mode":"final","path":["goal"],"op":"eq","value":true},
      {"id":"player-below-fall-limit","entity":"player","mode":"every",
       "path":["pivot",1],"op":"lte","value":180},
      {"id":"goal-trigger-fires-once","mode":"occurrences","collection":"events",
       "path":["type"],"op":"eq","value":"goal","min":1,"max":1}
    ]}

    python3 tools/gameplay_check.py --trace /tmp/qa-run/telemetry.json --rules RULES.json

The command emits compact JSON, with a stable result order. Exit 0 means all
rules passed; 1 means one or more valid checks failed; 2 indicates input,
argument, version or evaluation limits. Process exit and JSON can both be
used from CI. The JSON Schema is in schemas/gameplay-check.v1.schema.json.
The program also validates constraints that need cross-field comparison
(e.g. unique rule IDs, inclusive windows in order) and printable IDs.

## Semantics

- Paths are arrays of literal JSON property names and zero-based array indexes.
  When specified, an entity ID selects a named entity record in each frame;
  otherwise the path is relative to the frame object. For occurrences, it is
  relative to an item in the chosen events, warnings, or collisions array.
- Seek within inclusive frame bounds with from/to. Omit either to use the
  corresponding trace edge. An explicit end past the last frame is rejected;
  an empty range never passes, even when min is zero.
- every checks each frame, eventually requires any frame, final examines only
  the last frame of the window, count bounds how many frames match, and
  occurrences bounds total matched collection items (including duplicates in
  the same frame). Count bounds are inclusive and at least one must be given.
- A missing field/entity never matches (even ne/null). exists matches a
  present value, including null. eq/ne compare scalars with JSON boolean types
  distinct from numbers. lt/lte/gt/gte are numerical. contains matches a
  scalar element of an array; it does not search nested objects or substrings.
- Outputs include counts per rule; every/eventually/final failures include the
  first failing frame and bounded observed value if there is one. Occurrences
  reports both frame counts and item counts. Codes are MR_QA_INVARIANT,
  MR_QA_EMPTY_WINDOW, MR_QA_TRACE, MR_QA_RULE, MR_QA_VERSION, MR_QA_ARGS,
  MR_QA_LIMIT, MR_QA_IO and MR_QA_JSON. Opt-in project assertions complement,
  not replace, replay generation and coverage.
- Inputs are regular JSON files up to 32 MiB each. Trace frame numbers must
  start from 0 and be contiguous with frame_count. Entity IDs cannot repeat
  in a frame. At most 128 rules and 100,000 frames, with a 32M evaluation
  operation cap. No writes, subprocesses, or loading additional paths from
  the trace/rules. Symlink targets are intentionally allowed for local input
  selection; this standalone tool is not a security sandbox.

Regression command: python3 tests/gameplay_check.py build/engine.
