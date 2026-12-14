# Quest graph and conditional dialogue · v1

The data-only quest runtime runs offline in Node or a browser and does not
evaluate expressions, load content paths or access storage. Use it inside a
game by posting gameplay events and rendering its journal and dialogue views.
The CLI runs the same evaluator and emits machine-readable JSON.

```js
const {compileQuestGraph} = require('./tools/quest-web-runtime.js');
// Browser: include the same script, then use MossrailQuests.compileQuestGraph.
const quests = compileQuestGraph(doc);
let state = quests.initial();
const applied = quests.reduce(state, {type:'start',quest:'supply'});
state = applied.state;
// Persist JSON.stringify(state); on load, use quests.restore(parsed).
// Resolve quest/view text keys with a project localization catalog.
const view = quests.inspect(state);
```

## Graph and event assets

```json
{
  "version": 1, "id":"forest", "revision":1,
  "variables":[{"id":"favor","type":"reputation","initial":0}],
  "quests":[{
    "id":"supply", "title":"quest.supply", "kind":"main", "start":"gather",
    "codex":"codex.supplies",
    "stages":[{
      "id":"gather", "title":"stage.gather",
      "objectives":[{"id":"seeds","text":"objective.seeds","event":"pickup","target":"acorn","count":3}],
      "next":[{"to":null}]
    }],
    "rewards":[{"op":"add","var":"favor","value":2}]
  }],
  "dialogues":[{
    "id":"guide", "start":"hello",
    "nodes":[{
      "id":"hello", "text":"guide.line", "speaker":"npc.guide",
      "subtitle":"guide.sub", "voice":"voice.guide",
      "choices":[{
        "id":"ask", "text":"guide.ask", "to":null,
        "effects":[{"op":"add","var":"favor","value":1}]
      }]
    }]
  }]
}
```

- A quest can be `main`, `side` or `optional`. `requires` is an
  all-completed prerequisite list, and `when` is an all-of condition list.
  Start a quest with `{type:"start",quest:"supply"}`; an available quest
  with `auto_event:"camp"` also starts on that named event. A completed
  quest is not restartable.
- Each stage has zero or more objectives. An objective advances on
  `{type:"event",name:"pickup",target:"acorn",amount:1}`. Amount defaults to
  one; event and exact target must match, and optional objective `when`
  conditions must pass. Counters saturate at their target. Only one event
  is counted for the stage active before progression; freshly entered
  stages do not consume it again. An auto-started quest's first nonempty
  stage is already active at the point of event matching. Eligibility to
  auto-start is assessed before this event's completions.
- When all objectives finish, `next` selects the first satisfied edge.
  Author a final unconditional fallback. `to:null` completes the quest,
  applies `rewards` once, and exposes its optional codex key. A valid
  sequence of empty stages resolves in a single action.
- Dialogue controls are `open_dialogue` (`dialogue` ID), `choose`
  (`choice` ID) and `close_dialogue`. A `when` list gates opening or a
  choice; every nonterminal choice node needs at least one unconditional
  choice. A choice's `effects` are applied before moving to the next
  node; `to:null` closes. A terminal node with no choices remains readable
  until the game closes it. Keys for speaker, subtitles and narration are
  optional data hooks; the game presents and plays them.
- Conditions are `completed` (with `quest`), and `eq`, `gte`, `lte`
  (with `var`, `value`). Flags are boolean and support only `eq`. Integer,
  reputation and relationship values are bounded integers. Effects are
  `set` or, for numbers, `add`. Overflow rejects the whole action without
  mutating caller input. Branches and simultaneous goal completions resolve
  in authored order. The host decides which events are authoritative;
  actions are not automatically deduplicated.
- `inspect` gives quest statuses, active counters, unlocked codex keys and
  only the currently available dialogue choices. `restore` validates the
  snapshot and requires the same graph ID and authored revision. Increment
  the revision whenever the graph meaning changes. Project-specific
  migration, storage, tamper resistance and inventory grants are not
  included; numeric rewards and completion events can drive those systems.

IDs and localization keys are stable ASCII identifiers (start with a letter;
then letters, digits, underscores, hyphens, dots or colons; at most 64).
Validation detects bad references, duplicate IDs live in the same namespace,
cycles in dependencies and routes, unreachable stages/dialogue nodes and
missing fallback paths. Structural reachability is not exhaustive predicate
satisfiability: a project should test that its real event sources, localized
keys and flag values make every intended route reachable. The runtime does
not replace the native workshop dialogue system or draw a journal UI.

## CLI and gates

```sh
node tools/quest-run.cjs validate graph.json
node tools/quest-run.cjs initial graph.json > quest-state.json
node tools/quest-run.cjs step graph.json quest-state.json action.json
node tools/quest-run.cjs inspect graph.json quest-state.json
node tools/quest-run.cjs replay graph.json actions.json
node tests/quest_runtime.cjs
OFICINA_CHROMIUM=/path/to/chromium node tests/quest_runtime.cjs --browser
```

CLI inputs are explicit local JSON regular files, at most 1 MiB each.
A replay accepts at most 512 actions and 16 MiB of recorded events. Errors
use `diagnostics[].{code,path,message}` on stderr with exit status 2;
failed replay errors also include the 0-based `step` when applicable.
