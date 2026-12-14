# Referência executável das CLIs

Gerada localmente a partir da ajuda real e da descoberta da Mossrail. Somente interfaces que existem nessa revisão são listadas. O catálogo do C++ inclui a ajuda global e os grupos que expõem ajuda própria.

[Formato JSON](CLI-REFERENCE.json) · [Como regenerar](../GERAR-REFERENCIA-AGENTES.md)

## CLI de agentes

### `./mossrail`

Ajuda executável: `./mossrail --help`.

```text
usage: mossrail [-h] [--workspace WORKSPACE] [--access-policy ACCESS_POLICY]
                [--project-id PROJECT_ID] [--session-actor SESSION_ACTOR]
                [--approval-inbox APPROVAL_INBOX] [--approval-key APPROVAL_KEY]
                [--engine-sha256 ENGINE_SHA256] [--engine ENGINE]
                [--isolated-budget ISOLATED_BUDGET] [--version]
                {capabilities,kernel,foundation,architecture,pixelorama,governance,optimize,specialized,render2d,render3d,genres,test-framework,platforms,agent-benchmark,components,build-system,game-ui,world-stream,art-workflow,lighting,animation3d,ecs-flow,vfx,arena,profiler,simulate,material,controller,asset-build,balance,api,tool,batch,completion,collab,docs,cinematic,feedback,diagnostics,cycle,procedural,monitor,gameplay,art-direction,design,metrics,context,inspect,validate,query,npc,project,level,visual-script,replay,prefab,scene,rpc,mcp}
                ...

Mossrail AI-native scene interface; offline, model agnostic.

positional arguments:
  {capabilities,kernel,foundation,architecture,pixelorama,governance,optimize,specialized,render2d,render3d,genres,test-framework,platforms,agent-benchmark,components,build-system,game-ui,world-stream,art-workflow,lighting,animation3d,ecs-flow,vfx,arena,profiler,simulate,material,controller,asset-build,balance,api,tool,batch,completion,collab,docs,cinematic,feedback,diagnostics,cycle,procedural,monitor,gameplay,art-direction,design,metrics,context,inspect,validate,query,npc,project,level,visual-script,replay,prefab,scene,rpc,mcp}
    capabilities        Machine-readable discovery
    kernel              Drive the native lifecycle and time scheduler offline
    foundation          Verify provider-free project and engine fundamentals
    architecture        Run scoped production architecture contracts
    pixelorama          Inspect exported Pixelorama RGBA spritesheets
    governance          Validate read-only local governance evidence
    optimize            Measure explicit local before/after optimization flows
    specialized         Inspect and preview specialized editor tools
    render2d            Render bounded 2D scenes offline
    render3d            Operate the headless 3D render pipeline
    genres              Catalog, scaffold and run distinct genre starters
    test-framework      Run one integrated QA scenario
    platforms           Inspect engine platform routes and create pinned export handoffs
    agent-benchmark     Plan or reproduce an offline fair-comparison benchmark
    components          Run optional reusable data-driven gameplay components
    build-system        Plan, build and verify actual local artifacts
    game-ui             Compile inspectable offline game interfaces
    world-stream        Stream deterministic terrain regions and edits
    art-workflow        Exchange source pixels and technical geometry
    lighting            Evaluate direct and indirect 3D lighting probes
    animation3d         Run the native 3D animation graph pipeline
    ecs-flow            Schedule native ECS command buffers and check replica deltas
    vfx                 Run an offline particle effects graph
    arena               Run an offline game-fantasy combat scenario
    profiler            Capture and compare measured native runtime costs
    simulate            Execute bounded native gameplay simulation
    material            Compile and preview a declarative material
    controller          Run a deterministic character controller course
    asset-build         Import and reimport a pinned offline asset plan
    balance             Run a bounded deterministic balance experiment
    api                 Discover and serve the local agent API
    tool                Discover and run typed local tool capabilities
    batch               Validate and run a bounded local transaction plan
    completion          Print a local shell completion script without running a tool
    collab              Local collaboration review and controlled branch updates
    docs                Discover and verify the versioned offline documentation
    cinematic           Render a deterministic branching authored timeline offline
    feedback            Capture real offscreen visual evidence and technical buffers
    diagnostics         Normalize and compare pinned local diagnostic observations
    cycle               Review and export a verified local production candidate
    procedural          Generate and validate reproducible procedural worlds
    monitor             Track bounded local agent sessions and review shared observations
    gameplay            Evaluate gameplay design and observed runtime invariants
    art-direction       Review a scoped 2D art direction against pinned art
    design              Analyze a bounded structured game design model
    metrics             Report measured production and runtime metrics
    context             Build bounded, selective context for agents
    project             Initialize, migrate, seal or verify a game directory (CLI only)
    level               Check a top-down game map against design constraints
    visual-script       Inspect, run or diff a typed gameplay graph
    replay              Record, reproduce and inspect deterministic local gameplay
    prefab              Pin, validate or materialize linked local prefabs
    rpc                 JSON-RPC 2.0 over stdin/stdout
    mcp                 MCP tools-only (2025-11-25) over stdin/stdout

options:
  -h, --help            show this help message and exit
  --workspace WORKSPACE
                        Only this project is accessible to the session
  --access-policy ACCESS_POLICY
                        Absolute, host-owned access policy outside the workspace; stdio only
  --project-id PROJECT_ID
                        Trusted project ID of a managed stdio session
  --session-actor SESSION_ACTOR
                        Trusted actor of a managed stdio session
  --approval-inbox APPROVAL_INBOX
                        External private approval inbox for managed stdio only
  --approval-key APPROVAL_KEY
                        External owner-only raw key for managed approvals, never the key
                        itself
  --engine-sha256 ENGINE_SHA256
                        Host SHA-256 pin: require native Linux isolation in managed stdio
  --engine ENGINE       Trusted local Mossrail native executable
  --isolated-budget ISOLATED_BUDGET
                        Private host slot directory for pinned managed Linux RPC/MCP
  --version             show program's version number and exit
```

### `./mossrail capabilities`

Ajuda executável: `./mossrail capabilities --help`.

```text
usage: mossrail capabilities [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail kernel`

Ajuda executável: `./mossrail kernel --help`.

```text
usage: mossrail kernel [-h] {replay} ...

positional arguments:
  {replay}
    replay    Run a native project with a typed time schedule

options:
  -h, --help  show this help message and exit
```

### `./mossrail kernel replay`

Ajuda executável: `./mossrail kernel replay --help`.

```text
usage: mossrail kernel replay [-h] --project PROJECT --schedule SCHEDULE --input CONTROLS

options:
  -h, --help           show this help message and exit
  --project PROJECT
  --schedule SCHEDULE
  --input CONTROLS
```

### `./mossrail foundation`

Ajuda executável: `./mossrail foundation --help`.

```text
usage: mossrail foundation [-h] {verify} ...

positional arguments:
  {verify}
    verify    Run typed local foundation acceptance cases

options:
  -h, --help  show this help message and exit
```

### `./mossrail foundation verify`

Ajuda executável: `./mossrail foundation verify --help`.

```text
usage: mossrail foundation verify [-h] --plan PLAN
                                  [--part {interfaces,compat,custody,parallel,budget,build,baseline}]

options:
  -h, --help            show this help message and exit
  --plan PLAN           Workspace-relative typed JSON
  --part {interfaces,compat,custody,parallel,budget,build,baseline}
```

### `./mossrail architecture`

Ajuda executável: `./mossrail architecture --help`.

```text
usage: mossrail architecture [-h] {verify} ...

positional arguments:
  {verify}
    verify    Run a typed local architecture verification plan

options:
  -h, --help  show this help message and exit
```

### `./mossrail architecture verify`

Ajuda executável: `./mossrail architecture verify --help`.

```text
usage: mossrail architecture verify [-h] --plan PLAN
                                    [--part {visual,contracts,inspection,transactions,runtime,build,release}]

options:
  -h, --help            show this help message and exit
  --plan PLAN           Workspace-relative typed JSON
  --part {visual,contracts,inspection,transactions,runtime,build,release}
```

### `./mossrail pixelorama`

Ajuda executável: `./mossrail pixelorama --help`.

```text
usage: mossrail pixelorama [-h] {import} ...

positional arguments:
  {import}
    import    Validate a PNG and optional sidecar and emit a pinned atlas

options:
  -h, --help  show this help message and exit
```

### `./mossrail pixelorama import`

Ajuda executável: `./mossrail pixelorama import --help`.

```text
usage: mossrail pixelorama import [-h] --plan PLAN

options:
  -h, --help   show this help message and exit
  --plan PLAN  Workspace-relative typed JSON
```

### `./mossrail governance`

Ajuda executável: `./mossrail governance --help`.

```text
usage: mossrail governance [-h] {verify} ...

positional arguments:
  {verify}
    verify    Evaluate an explicit defensive governance plan

options:
  -h, --help  show this help message and exit
```

### `./mossrail governance verify`

Ajuda executável: `./mossrail governance verify --help`.

```text
usage: mossrail governance verify [-h] --plan PLAN
                                  [--part {access,import,storage,limits,concurrency,recovery,attestation}]

options:
  -h, --help            show this help message and exit
  --plan PLAN           Workspace-relative typed JSON
  --part {access,import,storage,limits,concurrency,recovery,attestation}
```

### `./mossrail optimize`

Ajuda executável: `./mossrail optimize --help`.

```text
usage: mossrail optimize [-h] {compare} ...

positional arguments:
  {compare}
    compare   Run a bounded optimization comparison plan

options:
  -h, --help  show this help message and exit
```

### `./mossrail optimize compare`

Ajuda executável: `./mossrail optimize compare --help`.

```text
usage: mossrail optimize compare [-h] --plan PLAN
                                 [--part {render,stream,media,geometry,schedule,quality,effects,hlod,precompile,prune}]

options:
  -h, --help            show this help message and exit
  --plan PLAN           Workspace-relative typed JSON
  --part {render,stream,media,geometry,schedule,quality,effects,hlod,precompile,prune}
```

### `./mossrail specialized`

Ajuda executável: `./mossrail specialized --help`.

```text
usage: mossrail specialized [-h] {catalog,run} ...

positional arguments:
  {catalog,run}
    catalog      List installed contracts with job examples
    run          Execute a registered specialized preview

options:
  -h, --help     show this help message and exit
```

### `./mossrail specialized catalog`

Ajuda executável: `./mossrail specialized catalog --help`.

```text
usage: mossrail specialized catalog [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail specialized run`

Ajuda executável: `./mossrail specialized run --help`.

```text
usage: mossrail specialized run [-h] (--job JOB_PATH | --sample) [--raw] tool

positional arguments:
  tool

options:
  -h, --help      show this help message and exit
  --job JOB_PATH  Workspace-relative tool job JSON
  --sample
  --raw           Return the verified backend output directly
```

### `./mossrail render2d`

Ajuda executável: `./mossrail render2d --help`.

```text
usage: mossrail render2d [-h] {render} ...

positional arguments:
  {render}
    render    Render a deterministic RGBA frame

options:
  -h, --help  show this help message and exit
```

### `./mossrail render2d render`

Ajuda executável: `./mossrail render2d render --help`.

```text
usage: mossrail render2d render [-h] --scene SCENE [--tick TICK] [--format {json,png}]

options:
  -h, --help           show this help message and exit
  --scene SCENE        Workspace-relative render scene JSON
  --tick TICK
  --format {json,png}
```

### `./mossrail render3d`

Ajuda executável: `./mossrail render3d --help`.

```text
usage: mossrail render3d [-h] {visibility,present,post,displays} ...

positional arguments:
  {visibility,present,post,displays}
    visibility          Dispatch visibility and draw existing maquette instances
    present             Render and compose headless camera views
    post                Composite projected decals, optical layers and volumes
    displays            Route camera views to independent monitor targets

options:
  -h, --help            show this help message and exit
```

### `./mossrail render3d visibility`

Ajuda executável: `./mossrail render3d visibility --help`.

```text
usage: mossrail render3d visibility [-h] --job JOB_PATH

options:
  -h, --help      show this help message and exit
  --job JOB_PATH  Workspace-relative visibility job JSON
```

### `./mossrail render3d present`

Ajuda executável: `./mossrail render3d present --help`.

```text
usage: mossrail render3d present [-h] --job JOB_PATH [--format {json,png}]

options:
  -h, --help           show this help message and exit
  --job JOB_PATH       Workspace-relative presentation job JSON
  --format {json,png}
```

### `./mossrail render3d post`

Ajuda executável: `./mossrail render3d post --help`.

```text
usage: mossrail render3d post [-h] --job JOB_PATH [--format {json,png}]

options:
  -h, --help           show this help message and exit
  --job JOB_PATH       Workspace-relative effects job JSON
  --format {json,png}
```

### `./mossrail render3d displays`

Ajuda executável: `./mossrail render3d displays --help`.

```text
usage: mossrail render3d displays [-h] --job JOB_PATH [--format {json,zip}]
                                  [--desktop-preflight]
                                  [--show-seconds SHOW_SECONDS | --sdl-dummy]
                                  [--display-index TARGET=INDEX]

options:
  -h, --help            show this help message and exit
  --job JOB_PATH        Workspace-relative monitor layout JSON
  --format {json,zip}
  --desktop-preflight
  --show-seconds SHOW_SECONDS
  --sdl-dummy           Verify through SDL without opening desktop windows
  --display-index TARGET=INDEX
```

### `./mossrail genres`

Ajuda executável: `./mossrail genres --help`.

```text
usage: mossrail genres [-h] {catalog,demo,run,scaffold} ...

positional arguments:
  {catalog,demo,run,scaffold}
    catalog             List named genre starters and their actions

options:
  -h, --help            show this help message and exit
```

### `./mossrail genres catalog`

Ajuda executável: `./mossrail genres catalog --help`.

```text
usage: mossrail genres catalog [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail genres demo`

Ajuda executável: `./mossrail genres demo --help`.

```text
usage: mossrail genres demo [-h] [--seed SEED] slug

positional arguments:
  slug

options:
  -h, --help   show this help message and exit
  --seed SEED
```

### `./mossrail genres run`

Ajuda executável: `./mossrail genres run --help`.

```text
usage: mossrail genres run [-h] [--seed SEED] --script SCRIPT [--saved SAVED] slug

positional arguments:
  slug

options:
  -h, --help       show this help message and exit
  --seed SEED
  --script SCRIPT
  --saved SAVED    Workspace-relative checkpoint JSON
```

### `./mossrail genres scaffold`

Ajuda executável: `./mossrail genres scaffold --help`.

```text
usage: mossrail genres scaffold [-h] [--seed SEED] --directory DIRECTORY slug

positional arguments:
  slug

options:
  -h, --help            show this help message and exit
  --seed SEED
  --directory DIRECTORY
```

### `./mossrail test-framework`

Ajuda executável: `./mossrail test-framework --help`.

```text
usage: mossrail test-framework [-h] {catalog,run,device} ...

positional arguments:
  {catalog,run,device}
    catalog             List the fixed QA groups and their scope
    run                 Run the QA scenario on the current host
    device              Verify independently recorded evidence on a chosen local USB device

options:
  -h, --help            show this help message and exit
```

### `./mossrail test-framework catalog`

Ajuda executável: `./mossrail test-framework catalog --help`.

```text
usage: mossrail test-framework catalog [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail test-framework run`

Ajuda executável: `./mossrail test-framework run --help`.

```text
usage: mossrail test-framework run [-h] [--require-device]

options:
  -h, --help        show this help message and exit
  --require-device  Exit 3 unless physical device proof exists
```

### `./mossrail test-framework device`

Ajuda executável: `./mossrail test-framework device --help`.

```text
usage: mossrail test-framework device [-h] --adb ADB --adb-sha256 ADB_SHA256 --serial SERIAL
                                      --receipt RECEIPT --receipt-sha256 RECEIPT_SHA256
                                      --artifact ARTIFACT --instrumentation-sha256
                                      INSTRUMENTATION_SHA256 --authorize-usb

options:
  -h, --help            show this help message and exit
  --adb ADB
  --adb-sha256 ADB_SHA256
  --serial SERIAL
  --receipt RECEIPT
  --receipt-sha256 RECEIPT_SHA256
  --artifact ARTIFACT
  --instrumentation-sha256 INSTRUMENTATION_SHA256
  --authorize-usb
```

### `./mossrail platforms`

Ajuda executável: `./mossrail platforms --help`.

```text
usage: mossrail platforms [-h] {catalog,probe,desktop,web,apple,inspect-android,xr} ...

positional arguments:
  {catalog,probe,desktop,web,apple,inspect-android,xr}

options:
  -h, --help            show this help message and exit
```

### `./mossrail platforms catalog`

Ajuda executável: `./mossrail platforms catalog --help`.

```text
usage: mossrail platforms catalog [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail platforms probe`

Ajuda executável: `./mossrail platforms probe --help`.

```text
usage: mossrail platforms probe [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail platforms desktop`

Ajuda executável: `./mossrail platforms desktop --help`.

```text
usage: mossrail platforms desktop [-h] --spec SPEC [--out OUT]

options:
  -h, --help   show this help message and exit
  --spec SPEC
  --out OUT
```

### `./mossrail platforms web`

Ajuda executável: `./mossrail platforms web --help`.

```text
usage: mossrail platforms web [-h] --base BASE --out OUT [--force-canvas]

options:
  -h, --help      show this help message and exit
  --base BASE
  --out OUT
  --force-canvas
```

### `./mossrail platforms apple`

Ajuda executável: `./mossrail platforms apple --help`.

```text
usage: mossrail platforms apple [-h] --base BASE --out OUT [--appid APPID]

options:
  -h, --help     show this help message and exit
  --base BASE
  --out OUT
  --appid APPID
```

### `./mossrail platforms inspect-android`

Ajuda executável: `./mossrail platforms inspect-android --help`.

```text
usage: mossrail platforms inspect-android [-h] --apk APK --sdk SDK --package PACKAGE

options:
  -h, --help         show this help message and exit
  --apk APK
  --sdk SDK
  --package PACKAGE
```

### `./mossrail platforms xr`

Ajuda executável: `./mossrail platforms xr --help`.

```text
usage: mossrail platforms xr [-h] --snapshot SNAPSHOT

options:
  -h, --help           show this help message and exit
  --snapshot SNAPSHOT
```

### `./mossrail agent-benchmark`

Ajuda executável: `./mossrail agent-benchmark --help`.

```text
usage: mossrail agent-benchmark [-h] {cases,baseline,plan,compare} ...

positional arguments:
  {cases,baseline,plan,compare}

options:
  -h, --help            show this help message and exit
```

### `./mossrail agent-benchmark cases`

Ajuda executável: `./mossrail agent-benchmark cases --help`.

```text
usage: mossrail agent-benchmark cases [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail agent-benchmark baseline`

Ajuda executável: `./mossrail agent-benchmark baseline --help`.

```text
usage: mossrail agent-benchmark baseline [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail agent-benchmark plan`

Ajuda executável: `./mossrail agent-benchmark plan --help`.

```text
usage: mossrail agent-benchmark plan [-h] --scenario SCENARIO --agent AGENT --model MODEL
                                     --wall-ms WALL_MS --tokens TOKENS --api-calls API_CALLS

options:
  -h, --help            show this help message and exit
  --scenario SCENARIO
  --agent AGENT
  --model MODEL
  --wall-ms WALL_MS
  --tokens TOKENS
  --api-calls API_CALLS
```

### `./mossrail agent-benchmark compare`

Ajuda executável: `./mossrail agent-benchmark compare --help`.

```text
usage: mossrail agent-benchmark compare [-h] --plan PLAN_PATH [--receipt RECEIPTS]

options:
  -h, --help          show this help message and exit
  --plan PLAN_PATH
  --receipt RECEIPTS
```

### `./mossrail components`

Ajuda executável: `./mossrail components --help`.

```text
usage: mossrail components [-h] {catalog,run} ...

positional arguments:
  {catalog,run}
    catalog      Inspect shipped and optional component contracts
    run          Apply ordered atomic component commands

options:
  -h, --help     show this help message and exit
```

### `./mossrail components catalog`

Ajuda executável: `./mossrail components catalog --help`.

```text
usage: mossrail components catalog [-h] [--plan PLAN]

options:
  -h, --help   show this help message and exit
  --plan PLAN  Optional component definitions plan
```

### `./mossrail components run`

Ajuda executável: `./mossrail components run --help`.

```text
usage: mossrail components run [-h] --plan PLAN [--restore RESTORE_FILE] [--format FORMAT]
                               [--local-transport] [--native-check]

options:
  -h, --help            show this help message and exit
  --plan PLAN           Workspace-relative component plan JSON
  --restore RESTORE_FILE
                        Workspace-relative component checkpoint
  --format FORMAT
  --local-transport     Exchange declared peer frames over a private Unix socket pair
  --native-check        Use the fixed native runtime telemetry binding
```

### `./mossrail build-system`

Ajuda executável: `./mossrail build-system --help`.

```text
usage: mossrail build-system [-h] {plan,run,inspect,split-debug,compare,package,verify} ...

positional arguments:
  {plan,run,inspect,split-debug,compare,package,verify}

options:
  -h, --help            show this help message and exit
```

### `./mossrail build-system plan`

Ajuda executável: `./mossrail build-system plan --help`.

```text
usage: mossrail build-system plan [-h] [--profile PROFILE] [--toolchain TOOLCHAIN]
                                  [--arch ARCH] [--jobs JOBS] [--target TARGET]

options:
  -h, --help            show this help message and exit
  --profile PROFILE
  --toolchain TOOLCHAIN
  --arch ARCH           Target machine; mandatory for cross toolchains
  --jobs JOBS
  --target TARGET
```

### `./mossrail build-system run`

Ajuda executável: `./mossrail build-system run --help`.

```text
usage: mossrail build-system run [-h] [--profile PROFILE] [--toolchain TOOLCHAIN]
                                 [--arch ARCH] [--jobs JOBS] [--target TARGET] [--mode MODE]
                                 [--cache CACHE]

options:
  -h, --help            show this help message and exit
  --profile PROFILE
  --toolchain TOOLCHAIN
  --arch ARCH           Target machine; mandatory for cross toolchains
  --jobs JOBS
  --target TARGET
  --mode MODE
  --cache CACHE         Trusted private workspace-relative cache directory
```

### `./mossrail build-system inspect`

Ajuda executável: `./mossrail build-system inspect --help`.

```text
usage: mossrail build-system inspect [-h] --file FILE

options:
  -h, --help   show this help message and exit
  --file FILE  Workspace-relative path
```

### `./mossrail build-system split-debug`

Ajuda executável: `./mossrail build-system split-debug --help`.

```text
usage: mossrail build-system split-debug [-h] --file FILE --output OUTPUT --debug DEBUG

options:
  -h, --help       show this help message and exit
  --file FILE      Workspace-relative path
  --output OUTPUT  Workspace-relative path
  --debug DEBUG    Workspace-relative path
```

### `./mossrail build-system compare`

Ajuda executável: `./mossrail build-system compare --help`.

```text
usage: mossrail build-system compare [-h] --left LEFT --right RIGHT

options:
  -h, --help     show this help message and exit
  --left LEFT    Workspace-relative path
  --right RIGHT  Workspace-relative path
```

### `./mossrail build-system package`

Ajuda executável: `./mossrail build-system package --help`.

```text
usage: mossrail build-system package [-h] --plan PLAN --private-key PRIVATE_KEY

options:
  -h, --help            show this help message and exit
  --plan PLAN           Workspace-relative path
  --private-key PRIVATE_KEY
                        Workspace-relative path
```

### `./mossrail build-system verify`

Ajuda executável: `./mossrail build-system verify --help`.

```text
usage: mossrail build-system verify [-h] --file FILE --public-key PUBLIC_KEY

options:
  -h, --help            show this help message and exit
  --file FILE           Workspace-relative path
  --public-key PUBLIC_KEY
                        Workspace-relative path
```

### `./mossrail game-ui`

Ajuda executável: `./mossrail game-ui --help`.

```text
usage: mossrail game-ui [-h] {render,inspect} ...

positional arguments:
  {render,inspect}

options:
  -h, --help        show this help message and exit
```

### `./mossrail game-ui render`

Ajuda executável: `./mossrail game-ui render --help`.

```text
usage: mossrail game-ui render [-h] --scene SCENE

options:
  -h, --help     show this help message and exit
  --scene SCENE  Workspace-relative UI scene JSON
```

### `./mossrail game-ui inspect`

Ajuda executável: `./mossrail game-ui inspect --help`.

```text
usage: mossrail game-ui inspect [-h] --scene SCENE

options:
  -h, --help     show this help message and exit
  --scene SCENE  Workspace-relative UI scene JSON
```

### `./mossrail world-stream`

Ajuda executável: `./mossrail world-stream --help`.

```text
usage: mossrail world-stream [-h] {run} ...

positional arguments:
  {run}
    run       Load bounded regions, LOD and environment data

options:
  -h, --help  show this help message and exit
```

### `./mossrail world-stream run`

Ajuda executável: `./mossrail world-stream run --help`.

```text
usage: mossrail world-stream run [-h] --plan PLAN [--restore RESTORE] [--format FORMAT]

options:
  -h, --help         show this help message and exit
  --plan PLAN        Workspace-relative open-world plan
  --restore RESTORE  Workspace-relative sparse region checkpoint
  --format FORMAT
```

### `./mossrail art-workflow`

Ajuda executável: `./mossrail art-workflow --help`.

```text
usage: mossrail art-workflow [-h] {sprites,inspect-ora,inspect-aseprite,mesh} ...

positional arguments:
  {sprites,inspect-ora,inspect-aseprite,mesh}
    sprites             Slice, pack and verify pinned RGBA pixels
    inspect-ora         Verify and inspect an OpenRaster stack
    inspect-aseprite    Validate an Aseprite atlas rectangle index
    mesh                Run a fixed trusted background Blender geometry workflow

options:
  -h, --help            show this help message and exit
```

### `./mossrail art-workflow sprites`

Ajuda executável: `./mossrail art-workflow sprites --help`.

```text
usage: mossrail art-workflow sprites [-h] --sheet SHEET --plan PLAN [--format FORMAT]

options:
  -h, --help       show this help message and exit
  --sheet SHEET
  --plan PLAN
  --format FORMAT
```

### `./mossrail art-workflow inspect-ora`

Ajuda executável: `./mossrail art-workflow inspect-ora --help`.

```text
usage: mossrail art-workflow inspect-ora [-h] --file FILE [--layer LAYER]

options:
  -h, --help     show this help message and exit
  --file FILE
  --layer LAYER  Emit an unambiguous layer PNG by name
```

### `./mossrail art-workflow inspect-aseprite`

Ajuda executável: `./mossrail art-workflow inspect-aseprite --help`.

```text
usage: mossrail art-workflow inspect-aseprite [-h] --file FILE --sheet SHEET

options:
  -h, --help     show this help message and exit
  --file FILE
  --sheet SHEET
```

### `./mossrail art-workflow mesh`

Ajuda executável: `./mossrail art-workflow mesh --help`.

```text
usage: mossrail art-workflow mesh [-h] --recipe RECIPE [--texture TEXTURE]
                                  [--lightmap LIGHTMAP]

options:
  -h, --help           show this help message and exit
  --recipe RECIPE
  --texture TEXTURE    Use existing PNG texels in the sample bake
  --lightmap LIGHTMAP  Use existing numeric light probes in the sample bake
```

### `./mossrail lighting`

Ajuda executável: `./mossrail lighting --help`.

```text
usage: mossrail lighting [-h] {bake} ...

positional arguments:
  {bake}
    bake      Bake a bounded local lighting scene

options:
  -h, --help  show this help message and exit
```

### `./mossrail lighting bake`

Ajuda executável: `./mossrail lighting bake --help`.

```text
usage: mossrail lighting bake [-h] --scene SCENE [--format FORMAT]

options:
  -h, --help       show this help message and exit
  --scene SCENE    Workspace-relative lighting scene
  --format FORMAT
```

### `./mossrail animation3d`

Ajuda executável: `./mossrail animation3d --help`.

```text
usage: mossrail animation3d [-h] {run,import-samples,stream-read} ...

positional arguments:
  {run,import-samples,stream-read}
    run                 Sample blends, IK, native skinning and portable frames
    import-samples      Import an authored motion-capture TRS take
    stream-read         Verify and decode a frame range

options:
  -h, --help            show this help message and exit
```

### `./mossrail animation3d run`

Ajuda executável: `./mossrail animation3d run --help`.

```text
usage: mossrail animation3d run [-h] --plan PLAN

options:
  -h, --help   show this help message and exit
  --plan PLAN  Workspace-relative animation plan
```

### `./mossrail animation3d import-samples`

Ajuda executável: `./mossrail animation3d import-samples --help`.

```text
usage: mossrail animation3d import-samples [-h] --motion MOTION

options:
  -h, --help       show this help message and exit
  --motion MOTION  Workspace-relative sampled joint take
```

### `./mossrail animation3d stream-read`

Ajuda executável: `./mossrail animation3d stream-read --help`.

```text
usage: mossrail animation3d stream-read [-h] --file FILE [--first FIRST] [--count COUNT]

options:
  -h, --help     show this help message and exit
  --file FILE    Workspace-relative stream or full animation report
  --first FIRST
  --count COUNT
```

### `./mossrail ecs-flow`

Ajuda executável: `./mossrail ecs-flow --help`.

```text
usage: mossrail ecs-flow [-h] {run} ...

positional arguments:
  {run}
    run       Run a deterministic ECS system plan

options:
  -h, --help  show this help message and exit
```

### `./mossrail ecs-flow run`

Ajuda executável: `./mossrail ecs-flow run --help`.

```text
usage: mossrail ecs-flow run [-h] --plan PLAN

options:
  -h, --help   show this help message and exit
  --plan PLAN  Workspace-relative ECS flow plan
```

### `./mossrail vfx`

Ajuda executável: `./mossrail vfx --help`.

```text
usage: mossrail vfx [-h] {run,preset} ...

positional arguments:
  {run,preset}
    run         Simulate particles, trail and light metadata
    preset      Export editable emitter parameters

options:
  -h, --help    show this help message and exit
```

### `./mossrail vfx run`

Ajuda executável: `./mossrail vfx run --help`.

```text
usage: mossrail vfx run [-h] --graph GRAPH [--track TRACK] [--gpu]

options:
  -h, --help     show this help message and exit
  --graph GRAPH  Workspace-relative particle graph
  --track TRACK  Workspace-relative replay or arena feedback event track
  --gpu          Compare eligible steps using Mesa software compute
```

### `./mossrail vfx preset`

Ajuda executável: `./mossrail vfx preset --help`.

```text
usage: mossrail vfx preset [-h] NAME

positional arguments:
  NAME

options:
  -h, --help  show this help message and exit
```

### `./mossrail arena`

Ajuda executável: `./mossrail arena --help`.

```text
usage: mossrail arena [-h] {run} ...

positional arguments:
  {run}
    run       Simulate game rules and export verified combat receipts

options:
  -h, --help  show this help message and exit
```

### `./mossrail arena run`

Ajuda executável: `./mossrail arena run --help`.

```text
usage: mossrail arena run [-h] --scenario SCENARIO [--format FORMAT]

options:
  -h, --help           show this help message and exit
  --scenario SCENARIO  Workspace-relative versioned arena scenario
  --format FORMAT
```

### `./mossrail profiler`

Ajuda executável: `./mossrail profiler --help`.

```text
usage: mossrail profiler [-h] {capture} ...

positional arguments:
  {capture}
    capture   Measure frames and export trace or folded scopes

options:
  -h, --help  show this help message and exit
```

### `./mossrail profiler capture`

Ajuda executável: `./mossrail profiler capture --help`.

```text
usage: mossrail profiler capture [-h] --project PROJECT --input INPUT [--frames FRAMES]
                                 [--mode MODE] [--gpu] [--format FORMAT] [--baseline BASELINE]
                                 [--max-p95-ns MAX_P95_NS]
                                 [--max-regression-ppm MAX_REGRESSION_PPM]

options:
  -h, --help            show this help message and exit
  --project PROJECT     Workspace-relative sealed Project Kit directory
  --input INPUT         Workspace-relative native input protocol file
  --frames FRAMES
  --mode MODE
  --gpu                 Run an independent Mesa software timer probe
  --format FORMAT
  --baseline BASELINE   Comparable earlier profiler JSON report
  --max-p95-ns MAX_P95_NS
  --max-regression-ppm MAX_REGRESSION_PPM
```

### `./mossrail simulate`

Ajuda executável: `./mossrail simulate --help`.

```text
usage: mossrail simulate [-h] {gameplay} ...

positional arguments:
  {gameplay}
    gameplay  Run replay lanes with virtual input and checkpoint verification

options:
  -h, --help  show this help message and exit
```

### `./mossrail simulate gameplay`

Ajuda executável: `./mossrail simulate gameplay --help`.

```text
usage: mossrail simulate gameplay [-h] --plan PLAN --project PROJECT

options:
  -h, --help         show this help message and exit
  --plan PLAN        Workspace-relative simulation plan
  --project PROJECT  Workspace-relative sealed Project Kit directory
```

### `./mossrail material`

Ajuda executável: `./mossrail material --help`.

```text
usage: mossrail material [-h] {build} ...

positional arguments:
  {build}
    build     Build GLES/desktop shader graphs and test source reload

options:
  -h, --help  show this help message and exit
```

### `./mossrail material build`

Ajuda executável: `./mossrail material build --help`.

```text
usage: mossrail material build [-h] --recipe RECIPE [--reload RELOAD] [--source STAGE]

options:
  -h, --help       show this help message and exit
  --recipe RECIPE  Workspace-relative v1 graph material recipe
  --reload RELOAD  Candidate recipe, applied in order
  --source STAGE   Export one active GLSL source
```

### `./mossrail controller`

Ajuda executável: `./mossrail controller --help`.

```text
usage: mossrail controller [-h] {run} ...

positional arguments:
  {run}
    run       Simulate integer 2D/3D movement and export contacts

options:
  -h, --help  show this help message and exit
```

### `./mossrail controller run`

Ajuda executável: `./mossrail controller run --help`.

```text
usage: mossrail controller run [-h] --course COURSE

options:
  -h, --help       show this help message and exit
  --course COURSE  Workspace-relative versioned controller course
```

### `./mossrail asset-build`

Ajuda executável: `./mossrail asset-build --help`.

```text
usage: mossrail asset-build [-h] --plan PLAN --cache CACHE [--emit EMIT] [--artifact ARTIFACT]

options:
  -h, --help           show this help message and exit
  --plan PLAN          Workspace-relative JSON import plan
  --cache CACHE        Workspace-relative private cache
  --emit EMIT          Emit one declared asset derivative by ID
  --artifact ARTIFACT  Derivative suffix, e.g. thumb.png
```

### `./mossrail balance`

Ajuda executável: `./mossrail balance --help`.

```text
usage: mossrail balance [-h] {run} ...

positional arguments:
  {run}
    run       Compare combat, progression, loot, economy and craft

options:
  -h, --help  show this help message and exit
```

### `./mossrail balance run`

Ajuda executável: `./mossrail balance run --help`.

```text
usage: mossrail balance run [-h] --spec SPEC [--candidate CANDIDATE] [--seed SEED]
                            [--trials TRIALS] [--format FORMAT] [--require-pass]

options:
  -h, --help            show this help message and exit
  --spec SPEC           Workspace-relative baseline balance table
  --candidate CANDIDATE
                        Workspace-relative paired candidate balance table
  --seed SEED           Shared RNG seed
  --trials TRIALS       Trajectories per strategy
  --format FORMAT
  --require-pass        Exit 3 if the selected configuration fails a gate
```

### `./mossrail api`

Ajuda executável: `./mossrail api --help`.

```text
usage: mossrail api [-h] {describe,serve,session-fd} ...

positional arguments:
  {describe,serve,session-fd}
    describe            Print versioned agent API contracts
    serve               Serve scoped JSON-RPC over a private Linux UNIX socket
    session-fd          Use one host-provided connected Linux UNIX stream

options:
  -h, --help            show this help message and exit
```

### `./mossrail api describe`

Ajuda executável: `./mossrail api describe --help`.

```text
usage: mossrail api describe [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail api serve`

Ajuda executável: `./mossrail api serve --help`.

```text
usage: mossrail api serve [-h] --socket SOCKET [--method METHOD] [--actor ACTOR]
                          [--allow-write]

options:
  -h, --help       show this help message and exit
  --socket SOCKET  Socket path inside a private existing directory
  --method METHOD  Exact exposed method; repeat to build the allowlist
  --actor ACTOR    Fixed author label, required to enable writes
  --allow-write    Enable explicitly listed scene write methods
```

### `./mossrail api session-fd`

Ajuda executável: `./mossrail api session-fd --help`.

```text
usage: mossrail api session-fd [-h] --fd FD [--method METHOD] [--actor ACTOR] [--allow-write]

options:
  -h, --help       show this help message and exit
  --fd FD          Inherited connected socket descriptor numbered 3 or higher
  --method METHOD  Exact exposed method; repeat to build the allowlist
  --actor ACTOR    Fixed author label, required to enable writes
  --allow-write    Enable explicitly listed scene write methods
```

### `./mossrail tool`

Ajuda executável: `./mossrail tool --help`.

```text
usage: mossrail tool [-h] {list,schema,run} ...

positional arguments:
  {list,schema,run}
    list             List available tools and delegated official entrypoints
    schema           Show a tool input contract
    run              Run a read-only tool with a typed JSON request

options:
  -h, --help         show this help message and exit
```

### `./mossrail tool list`

Ajuda executável: `./mossrail tool list --help`.

```text
usage: mossrail tool list [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail tool schema`

Ajuda executável: `./mossrail tool schema --help`.

```text
usage: mossrail tool schema [-h] name

positional arguments:
  name

options:
  -h, --help  show this help message and exit
```

### `./mossrail tool run`

Ajuda executável: `./mossrail tool run --help`.

```text
usage: mossrail tool run [-h] --request REQUEST name

positional arguments:
  name

options:
  -h, --help         show this help message and exit
  --request REQUEST  Workspace-relative JSON input
```

### `./mossrail batch`

Ajuda executável: `./mossrail batch --help`.

```text
usage: mossrail batch [-h] --plan PLAN [--dry-run | --apply] [--timeout-ms TIMEOUT_MS]
                      [--cancel-file CANCEL_FILE] [--format {json,jsonl,text}]
                      [--quiet | --verbose]

options:
  -h, --help            show this help message and exit
  --plan PLAN           Workspace-relative JSON plan v1
  --dry-run             Preview the proposed terminal transaction without writing
  --apply               Allow one final revision-checked scene transaction
  --timeout-ms TIMEOUT_MS
                        Deadline checked between steps
  --cancel-file CANCEL_FILE
                        Workspace-relative stop marker checked between steps
  --format {json,jsonl,text}
  --quiet               Emit only a batch summary
  --verbose             Include diagnostic codes in text output
```

### `./mossrail completion`

Ajuda executável: `./mossrail completion --help`.

```text
usage: mossrail completion [-h] SHELL

positional arguments:
  SHELL       Choose bash or zsh

options:
  -h, --help  show this help message and exit
```

### `./mossrail collab`

Ajuda executável: `./mossrail collab --help`.

```text
usage: mossrail collab [-h]
                       {review,branch-create,branch-advance,approval,merge-plan,merge-verify,merge-promote,merge-reconcile,merge-rollback,native-check}
                       ...

positional arguments:
  {review,branch-create,branch-advance,approval,merge-plan,merge-verify,merge-promote,merge-reconcile,merge-rollback,native-check}
    review              Compare selected files to a pinned local Git commit
    branch-create       Plan a new local Mossrail branch in a dedicated bare repository
    branch-advance      Plan a fast-forward of a Mossrail branch from its exact current tip
    approval            Review an exact managed destructive edit and optionally issue one
                        local approval
    merge-plan          Read-only three-way comparison of explicit paths in a local bare
                        repository
    merge-verify        Read-only verification of an existing merge candidate and explicit
                        conflict choices
    merge-promote       Trusted local review and conditional promotion of a fully verified
                        merge candidate
    merge-reconcile     Observe a managed merge intent and optionally record the outcome
                        without moving the ref
    merge-rollback      Review and optionally advance to a corrective commit restoring a
                        journaled merge tree
    native-check        Run a pinned read-only native check under Linux isolation

options:
  -h, --help            show this help message and exit
```

### `./mossrail collab review`

Ajuda executável: `./mossrail collab review --help`.

```text
usage: mossrail collab review [-h] --commit COMMIT --path PATH [--branch BRANCH]

options:
  -h, --help       show this help message and exit
  --commit COMMIT
  --path PATH
  --branch BRANCH  Optional direct local branch tip to verify against --commit
```

### `./mossrail collab branch-create`

Ajuda executável: `./mossrail collab branch-create --help`.

```text
usage: mossrail collab branch-create [-h] --branch BRANCH --target TARGET --operator OPERATOR
                                     [--commit]

options:
  -h, --help           show this help message and exit
  --branch BRANCH      Short name inside refs/heads/mossrail/
  --target TARGET      Exact SHA-1 of the verified local target commit
  --operator OPERATOR  Locally declared operator label; not authentication
  --commit             Apply the reviewed update; default only previews
```

### `./mossrail collab branch-advance`

Ajuda executável: `./mossrail collab branch-advance --help`.

```text
usage: mossrail collab branch-advance [-h] --branch BRANCH --target TARGET --operator OPERATOR
                                      [--commit] --expected EXPECTED

options:
  -h, --help           show this help message and exit
  --branch BRANCH      Short name inside refs/heads/mossrail/
  --target TARGET      Exact SHA-1 of the verified local target commit
  --operator OPERATOR  Locally declared operator label; not authentication
  --commit             Apply the reviewed update; default only previews
  --expected EXPECTED  Full SHA-1 of the branch tip expected at commit
```

### `./mossrail collab approval`

Ajuda executável: `./mossrail collab approval --help`.

```text
usage: mossrail collab approval [-h] --policy POLICY --project-id APPROVAL_PROJECT --actor
                                ACTOR --method {scene.apply,scene.revert} --request REQUEST
                                [--pin PIN] [--inbox INBOX] [--key KEY]
                                [--approve-review APPROVE_REVIEW] [--ttl TTL]

options:
  -h, --help            show this help message and exit
  --policy POLICY       Operator-owned access policy outside the project
  --project-id APPROVAL_PROJECT
                        Trusted project ID
  --actor ACTOR         Host-selected actor matching the managed session
  --method {scene.apply,scene.revert}
  --request REQUEST     Local JSON parameters, without actor or authority
  --pin PIN             Trusted static engine SHA-256 for isolated local validation
  --inbox INBOX         Private external approval inbox
  --key KEY             Private external key file; never pass the key bytes
  --approve-review APPROVE_REVIEW
                        Explicit exact review SHA-256 to issue the approval
  --ttl TTL             Lifetime of issued approval, 1–300 seconds
```

### `./mossrail collab merge-plan`

Ajuda executável: `./mossrail collab merge-plan --help`.

```text
usage: mossrail collab merge-plan [-h] --branch BRANCH --base BASE --local LOCAL --incoming
                                  INCOMING --path PATH

options:
  -h, --help           show this help message and exit
  --branch BRANCH      Mossrail short branch name
  --base BASE          Exact loose SHA-1 of an explicitly selected common ancestor
  --local LOCAL        Exact current Mossrail branch tip
  --incoming INCOMING  Exact loose SHA-1 of incoming commit
  --path PATH          One explicit project-relative path; repeat to compare
```

### `./mossrail collab merge-verify`

Ajuda executável: `./mossrail collab merge-verify --help`.

```text
usage: mossrail collab merge-verify [-h] --branch BRANCH --base BASE --local LOCAL --incoming
                                    INCOMING --path PATH --plan PLAN --candidate CANDIDATE
                                    [--resolve RESOLVE] [--whole-tree]

options:
  -h, --help            show this help message and exit
  --branch BRANCH       Mossrail short branch name
  --base BASE           Exact loose SHA-1 of an explicitly selected common ancestor
  --local LOCAL         Exact current Mossrail branch tip
  --incoming INCOMING   Exact loose SHA-1 of incoming commit
  --path PATH           One explicit project-relative path; repeat to compare
  --plan PLAN           Previously reviewed merge plan SHA-256
  --candidate CANDIDATE
                        Exact SHA-1 of the externally built merge candidate
  --resolve RESOLVE     PATH=local or PATH=incoming for each conflict
  --whole-tree          Require an exact result across the bounded, supported whole tree
```

### `./mossrail collab merge-promote`

Ajuda executável: `./mossrail collab merge-promote --help`.

```text
usage: mossrail collab merge-promote [-h] --branch BRANCH --base BASE --local LOCAL --incoming
                                     INCOMING --path PATH --plan PLAN --candidate CANDIDATE
                                     [--resolve RESOLVE] --operator OPERATOR
                                     [--approve-review APPROVE_REVIEW] [--authority AUTHORITY]
                                     [--journal JOURNAL] [--approval-receipt APPROVAL_RECEIPT]

options:
  -h, --help            show this help message and exit
  --branch BRANCH       Mossrail short branch name
  --base BASE           Exact loose SHA-1 of an explicitly selected common ancestor
  --local LOCAL         Exact current Mossrail branch tip
  --incoming INCOMING   Exact loose SHA-1 of incoming commit
  --path PATH           One explicit project-relative path; repeat to compare
  --plan PLAN           Previously reviewed merge plan SHA-256
  --candidate CANDIDATE
                        Exact SHA-1 of the externally built merge candidate
  --resolve RESOLVE     PATH=local or PATH=incoming for each conflict
  --operator OPERATOR   Operator label asserted by a trusted local terminal
  --approve-review APPROVE_REVIEW
                        Exact SHA-256 of the previously inspected whole-tree promotion review
  --authority AUTHORITY
                        External private host grant; requires --journal
  --journal JOURNAL     External private transaction directory; requires --authority
  --approval-receipt APPROVAL_RECEIPT
                        Detached Ed25519 receipt required by a v2 grant on writes
```

### `./mossrail collab merge-reconcile`

Ajuda executável: `./mossrail collab merge-reconcile --help`.

```text
usage: mossrail collab merge-reconcile [-h] --branch BRANCH --authority AUTHORITY --journal
                                       JOURNAL --transaction TRANSACTION [--record]

options:
  -h, --help            show this help message and exit
  --branch BRANCH       Exact Mossrail short branch name
  --authority AUTHORITY
                        External private host grant
  --journal JOURNAL     External private transaction directory
  --transaction TRANSACTION
                        Full transaction SHA-256
  --record              Record an unambiguous observation under lock
```

### `./mossrail collab merge-rollback`

Ajuda executável: `./mossrail collab merge-rollback --help`.

```text
usage: mossrail collab merge-rollback [-h] --branch BRANCH --authority AUTHORITY --journal
                                      JOURNAL --transaction TRANSACTION --corrective
                                      CORRECTIVE [--approve-review APPROVE_REVIEW]
                                      [--approval-receipt APPROVAL_RECEIPT]

options:
  -h, --help            show this help message and exit
  --branch BRANCH       Exact Mossrail short branch name
  --authority AUTHORITY
                        External private host grant with rollback permission
  --journal JOURNAL     External private transaction directory
  --transaction TRANSACTION
                        SHA-256 of the earlier managed merge transaction
  --corrective CORRECTIVE
                        Exact SHA-1 of the prebuilt one-parent corrective commit
  --approve-review APPROVE_REVIEW
                        SHA-256 of the freshly inspected rollback review
  --approval-receipt APPROVAL_RECEIPT
                        Detached Ed25519 receipt required by a v2 grant on writes
```

### `./mossrail collab native-check`

Ajuda executável: `./mossrail collab native-check --help`.

```text
usage: mossrail collab native-check [-h] --sha256 SHA256 --operation
                                    {version,runtime-check,scene-graph-resolve}
                                    [--scene SCENE]

options:
  -h, --help            show this help message and exit
  --sha256 SHA256       Expected hash of the trusted static engine
  --operation {version,runtime-check,scene-graph-resolve}
  --scene SCENE         Workspace-relative scene for scene-graph-resolve only
```

### `./mossrail docs`

Ajuda executável: `./mossrail docs --help`.

```text
usage: mossrail docs [-h] {index} ...

positional arguments:
  {index}

options:
  -h, --help  show this help message and exit
```

### `./mossrail docs index`

Ajuda executável: `./mossrail docs index --help`.

```text
usage: mossrail docs index [-h] [--check]

options:
  -h, --help  show this help message and exit
  --check
```

### `./mossrail cinematic`

Ajuda executável: `./mossrail cinematic --help`.

```text
usage: mossrail cinematic [-h] {render} ...

positional arguments:
  {render}
    render    Render native scene, audio and captions into a new folder

options:
  -h, --help  show this help message and exit
```

### `./mossrail cinematic render`

Ajuda executável: `./mossrail cinematic render --help`.

```text
usage: mossrail cinematic render [-h] --sequence SEQUENCE [--choices CHOICES] [--out OUT]
                                 [--skip]

options:
  -h, --help           show this help message and exit
  --sequence SEQUENCE  Workspace-relative cinematic v1 JSON
  --choices CHOICES    Workspace-relative explicit replay choices JSON
  --out OUT            New output directory for native frames, WAV and SRT
  --skip               Validate the branch timeline without creating media
```

### `./mossrail feedback`

Ajuda executável: `./mossrail feedback --help`.

```text
usage: mossrail feedback [-h] {capture,spatial} ...

positional arguments:
  {capture,spatial}
    capture          Capture 2D game frames with metadata and overlays
    spatial          Capture actual CPU 3D depth, normals and overdraw

options:
  -h, --help         show this help message and exit
```

### `./mossrail feedback capture`

Ajuda executável: `./mossrail feedback capture --help`.

```text
usage: mossrail feedback capture [-h] --project PROJECT --input INPUT --frames FRAMES --out
                                 OUT [--region X Y W H] [--route ROUTE]
                                 [--reference REFERENCE] [--lighting]

options:
  -h, --help            show this help message and exit
  --project PROJECT     Trusted native project entry relative to the workspace
  --input INPUT         Workspace-relative native input replay
  --frames FRAMES       Comma-separated native tick indexes
  --out OUT             New local feedback output directory
  --region X Y W H
  --route ROUTE         Workspace-relative route JSON with native world-pixel points
  --reference REFERENCE
                        Workspace-relative PNG compared to the last native frame
  --lighting            Compare against the aligned native neutral-lighting render
```

### `./mossrail feedback spatial`

Ajuda executável: `./mossrail feedback spatial --help`.

```text
usage: mossrail feedback spatial [-h] --scene SCENE --out OUT

options:
  -h, --help     show this help message and exit
  --scene SCENE  Trusted workspace-relative Space3D world
  --out OUT      New local debug output directory
```

### `./mossrail diagnostics`

Ajuda executável: `./mossrail diagnostics --help`.

```text
usage: mossrail diagnostics [-h] {report} ...

positional arguments:
  {report}
    report    Read, group and compare typed diagnostics

options:
  -h, --help  show this help message and exit
```

### `./mossrail diagnostics report`

Ajuda executável: `./mossrail diagnostics report --help`.

```text
usage: mossrail diagnostics report [-h] --manifest MANIFEST [--require-clean]

options:
  -h, --help           show this help message and exit
  --manifest MANIFEST  Workspace-relative diagnostic observation manifest
  --require-clean      Return exit 3 if an error or warning is present
```

### `./mossrail cycle`

Ajuda executável: `./mossrail cycle --help`.

```text
usage: mossrail cycle [-h] {review,export} ...

positional arguments:
  {review,export}
    review         Review a strict local production recipe
    export         Review a strict local production recipe

options:
  -h, --help       show this help message and exit
```

### `./mossrail cycle review`

Ajuda executável: `./mossrail cycle review --help`.

```text
usage: mossrail cycle review [-h] --recipe RECIPE

options:
  -h, --help       show this help message and exit
  --recipe RECIPE  Workspace-relative production-cycle v1 JSON
```

### `./mossrail cycle export`

Ajuda executável: `./mossrail cycle export --help`.

```text
usage: mossrail cycle export [-h] --recipe RECIPE --out OUT --approve-sha APPROVE_SHA

options:
  -h, --help            show this help message and exit
  --recipe RECIPE       Workspace-relative production-cycle v1 JSON
  --out OUT             New local archive path
  --approve-sha APPROVE_SHA
                        Exact reviewed package SHA-256
```

### `./mossrail procedural`

Ajuda executável: `./mossrail procedural --help`.

```text
usage: mossrail procedural [-h] {generate} ...

positional arguments:
  {generate}
    generate  Create a read-only technical preview from a seeded plan

options:
  -h, --help  show this help message and exit
```

### `./mossrail procedural generate`

Ajuda executável: `./mossrail procedural generate --help`.

```text
usage: mossrail procedural generate [-h] --plan PLAN [--region X Y W H] [--variant VARIANT]
                                    [--require-pass]

options:
  -h, --help         show this help message and exit
  --plan PLAN        Workspace-relative procedural-world v1 JSON
  --region X Y W H   Replace one rectangular region only
  --variant VARIANT  Seed for cells within the selected region
  --require-pass     Exit 3 on a violated generated-world constraint
```

### `./mossrail monitor`

Ajuda executável: `./mossrail monitor --help`.

```text
usage: mossrail monitor [-h] {create,status,mark,scene,cancel,run} ...

positional arguments:
  {create,status,mark,scene,cancel,run}
    create              Create one local agent session
    status              Read the same history in JSON or human text
    mark                Record a bounded unverified observation
    scene               Record a verified current scene-journal summary
    cancel              Request cancellation of a running session
    run                 Run one fixed native headless project sample locally

options:
  -h, --help            show this help message and exit
```

### `./mossrail monitor create`

Ajuda executável: `./mossrail monitor create --help`.

```text
usage: mossrail monitor create [-h] --journal JOURNAL --session SESSION --agent AGENT

options:
  -h, --help         show this help message and exit
  --journal JOURNAL  Project-relative private single-directory name
  --session SESSION  Safe local session identifier
  --agent AGENT      Safe local agent identifier
```

### `./mossrail monitor status`

Ajuda executável: `./mossrail monitor status --help`.

```text
usage: mossrail monitor status [-h] --journal JOURNAL [--session SESSION]
                               [--format {json,text}]

options:
  -h, --help            show this help message and exit
  --journal JOURNAL     Project-relative private single-directory name
  --session SESSION     Safe local session identifier
  --format {json,text}
```

### `./mossrail monitor mark`

Ajuda executável: `./mossrail monitor mark --help`.

```text
usage: mossrail monitor mark [-h] --journal JOURNAL --session SESSION --observation
                             OBSERVATION

options:
  -h, --help            show this help message and exit
  --journal JOURNAL     Project-relative private single-directory name
  --session SESSION     Safe local session identifier
  --observation OBSERVATION
                        Workspace-relative redacted observation JSON
```

### `./mossrail monitor scene`

Ajuda executável: `./mossrail monitor scene --help`.

```text
usage: mossrail monitor scene [-h] --journal JOURNAL --session SESSION --scene SCENE

options:
  -h, --help         show this help message and exit
  --journal JOURNAL  Project-relative private single-directory name
  --session SESSION  Safe local session identifier
  --scene SCENE      Workspace-relative scene to audit without modifying it
```

### `./mossrail monitor cancel`

Ajuda executável: `./mossrail monitor cancel --help`.

```text
usage: mossrail monitor cancel [-h] --journal JOURNAL --session SESSION

options:
  -h, --help         show this help message and exit
  --journal JOURNAL  Project-relative private single-directory name
  --session SESSION  Safe local session identifier
```

### `./mossrail monitor run`

Ajuda executável: `./mossrail monitor run --help`.

```text
usage: mossrail monitor run [-h] --journal JOURNAL --session SESSION --project PROJECT
                            --frames FRAMES

options:
  -h, --help         show this help message and exit
  --journal JOURNAL  Project-relative private single-directory name
  --session SESSION  Safe local session identifier
  --project PROJECT  Trusted project file under the workspace
  --frames FRAMES    Native headless frames, 1 through 3600
```

### `./mossrail gameplay`

Ajuda executável: `./mossrail gameplay --help`.

```text
usage: mossrail gameplay [-h] {validate} ...

positional arguments:
  {validate}
    validate  Join native telemetry, game-specific checks and optional level/mission checks

options:
  -h, --help  show this help message and exit
```

### `./mossrail gameplay validate`

Ajuda executável: `./mossrail gameplay validate --help`.

```text
usage: mossrail gameplay validate [-h] --suite SUITE [--require-pass]

options:
  -h, --help      show this help message and exit
  --suite SUITE   Workspace-relative gameplay-validation v1 JSON
  --require-pass  Return exit 3 if any evaluated check fails
```

### `./mossrail art-direction`

Ajuda executável: `./mossrail art-direction --help`.

```text
usage: mossrail art-direction [-h] {render} ...

positional arguments:
  {render}
    render    Render a preset to a new folder and measure its native-resolution difference

options:
  -h, --help  show this help message and exit
```

### `./mossrail art-direction render`

Ajuda executável: `./mossrail art-direction render --help`.

```text
usage: mossrail art-direction render [-h] --profile PROFILE --preset PRESET --out OUT
                                     [--require-match]

options:
  -h, --help         show this help message and exit
  --profile PROFILE  Workspace-relative art-direction v1 JSON
  --preset PRESET    Declared preset identifier
  --out OUT          New output directory in an existing local parent
  --require-match    Publish nothing and exit 3 if the reference gate fails
```

### `./mossrail design`

Ajuda executável: `./mossrail design --help`.

```text
usage: mossrail design [-h] {analyze} ...

positional arguments:
  {analyze}
    analyze   Simulate progression constraints, economy and combat without changing files

options:
  -h, --help  show this help message and exit
```

### `./mossrail design analyze`

Ajuda executável: `./mossrail design analyze --help`.

```text
usage: mossrail design analyze [-h] --spec SPEC --seed SEED --trials TRIALS [--require-pass]

options:
  -h, --help       show this help message and exit
  --spec SPEC      Workspace-relative game-design v1 JSON
  --seed SEED      Deterministic analysis seed 0..4294967295
  --trials TRIALS  Trials per difficulty from 1 through 4096
  --require-pass   Return exit 3 if an observed restriction fails
```

### `./mossrail metrics`

Ajuda executável: `./mossrail metrics --help`.

```text
usage: mossrail metrics [-h] {report} ...

positional arguments:
  {report}
    report    Aggregate explicit observed events without changing the workspace

options:
  -h, --help  show this help message and exit
```

### `./mossrail metrics report`

Ajuda executável: `./mossrail metrics report --help`.

```text
usage: mossrail metrics report [-h] --events EVENTS

options:
  -h, --help       show this help message and exit
  --events EVENTS  Workspace-relative metrics events JSON
```

### `./mossrail context`

Ajuda executável: `./mossrail context --help`.

```text
usage: mossrail context [-h] {import-surfaces,gather,query,summary,delta,index,semantic} ...

positional arguments:
  {import-surfaces,gather,query,summary,delta,index,semantic}
    import-surfaces     List audited import boundaries without loading project content
    gather              Batch tools, document excerpts, diagnostics and inert import audit
    index               Query the local project index; --cache explicitly opts into storing
                        projections
    semantic            Query source, documentation and scene symbols in one revision

options:
  -h, --help            show this help message and exit
```

### `./mossrail context import-surfaces`

Ajuda executável: `./mossrail context import-surfaces --help`.

```text
usage: mossrail context import-surfaces [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail context gather`

Ajuda executável: `./mossrail context gather --help`.

```text
usage: mossrail context gather [-h] --plan PLAN [--max-bytes MAX_BYTES]

options:
  -h, --help            show this help message and exit
  --plan PLAN
  --max-bytes MAX_BYTES
```

### `./mossrail context query`

Ajuda executável: `./mossrail context query --help`.

```text
usage: mossrail context query [-h] [--expected-revision EXPECTED_REVISION]
                              [--contains CONTAINS] [--limit LIMIT] [--cursor CURSOR]
                              [--parent PARENT] [--roots] [--has {sprite,motion,collider2d}]
                              [--fields FIELDS] [--max-bytes MAX_BYTES]
                              path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --contains CONTAINS
  --limit LIMIT
  --cursor CURSOR
  --parent PARENT
  --roots
  --has {sprite,motion,collider2d}
  --fields FIELDS
  --max-bytes MAX_BYTES
```

### `./mossrail context summary`

Ajuda executável: `./mossrail context summary --help`.

```text
usage: mossrail context summary [-h] --expected-revision EXPECTED_REVISION
                                [--contains CONTAINS] [--limit LIMIT] [--cursor CURSOR]
                                [--parent PARENT] [--depth DEPTH]
                                path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --contains CONTAINS
  --limit LIMIT
  --cursor CURSOR
  --parent PARENT
  --depth DEPTH
```

### `./mossrail context delta`

Ajuda executável: `./mossrail context delta --help`.

```text
usage: mossrail context delta [-h] --expected-revision EXPECTED_REVISION [--contains CONTAINS]
                              [--limit LIMIT] [--cursor CURSOR] --base-revision BASE_REVISION
                              [--kind {added,removed,changed}] [--fields FIELDS]
                              path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --contains CONTAINS
  --limit LIMIT
  --cursor CURSOR
  --base-revision BASE_REVISION
  --kind {added,removed,changed}
  --fields FIELDS
```

### `./mossrail context index`

Ajuda executável: `./mossrail context index --help`.

```text
usage: mossrail context index [-h] --source SOURCE [--cache] [--kind KIND]
                              [--contains CONTAINS] [--property PROPERTY] [--role ROLE]
                              [--target TARGET] [--incoming INCOMING]
                              [--expected-revision EXPECTED_REVISION] [--limit LIMIT]
                              [--offset OFFSET] [--diagnostics]

options:
  -h, --help            show this help message and exit
  --source SOURCE
  --cache
  --kind KIND
  --contains CONTAINS
  --property PROPERTY
  --role ROLE
  --target TARGET
  --incoming INCOMING
  --expected-revision EXPECTED_REVISION
  --limit LIMIT
  --offset OFFSET
  --diagnostics
```

### `./mossrail context semantic`

Ajuda executável: `./mossrail context semantic --help`.

```text
usage: mossrail context semantic [-h] --source SOURCE [--asset ASSET] [--kind KIND]
                                 [--purpose PURPOSE] [--role ROLE] [--target TARGET]
                                 [--incoming INCOMING] [--expected-revision EXPECTED_REVISION]
                                 [--contains CONTAINS] [--property PROPERTY_NAME]
                                 [--usage {unused-within-scope}] [--diagnostics]
                                 [--limit LIMIT] [--offset OFFSET] [--max-bytes MAX_BYTES]
                                 [--wait-ms WAIT_MS] [--fingerprints] [--baseline BASELINE]

options:
  -h, --help            show this help message and exit
  --source SOURCE
  --asset ASSET         Explicit asset scope; indexed metadata, not contents
  --kind KIND
  --purpose PURPOSE
  --role ROLE
  --target TARGET
  --incoming INCOMING
  --expected-revision EXPECTED_REVISION
  --contains CONTAINS
  --property PROPERTY_NAME
  --usage {unused-within-scope}
  --diagnostics
  --limit LIMIT
  --offset OFFSET
  --max-bytes MAX_BYTES
  --wait-ms WAIT_MS
  --fingerprints
  --baseline BASELINE   Compare with a previous semantic fingerprint JSON in the workspace
```

### `./mossrail inspect`

Ajuda executável: `./mossrail inspect --help`.

```text
usage: mossrail inspect [-h] path

positional arguments:
  path

options:
  -h, --help  show this help message and exit
```

### `./mossrail validate`

Ajuda executável: `./mossrail validate --help`.

```text
usage: mossrail validate [-h] path

positional arguments:
  path

options:
  -h, --help  show this help message and exit
```

### `./mossrail query`

Ajuda executável: `./mossrail query --help`.

```text
usage: mossrail query [-h] [--contains CONTAINS] [--parent PARENT] [--roots]
                      [--has {sprite,motion,collider2d}] [--fields FIELDS] [--limit LIMIT]
                      [--offset OFFSET] [--expected-revision EXPECTED_REVISION]
                      path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --contains CONTAINS
  --parent PARENT
  --roots
  --has {sprite,motion,collider2d}
  --fields FIELDS       Comma-separated field names
  --limit LIMIT
  --offset OFFSET
  --expected-revision EXPECTED_REVISION
```

### `./mossrail npc`

Ajuda executável: `./mossrail npc --help`.

```text
usage: mossrail npc [-h] {plan,apply-action,simulate} ...

positional arguments:
  {plan,apply-action,simulate}
    simulate            Run a bounded authored fictional gameplay scenario

options:
  -h, --help            show this help message and exit
```

### `./mossrail npc plan`

Ajuda executável: `./mossrail npc plan --help`.

```text
usage: mossrail npc plan [-h] request

positional arguments:
  request     Workspace-relative GOAP request JSON

options:
  -h, --help  show this help message and exit
```

### `./mossrail npc apply-action`

Ajuda executável: `./mossrail npc apply-action --help`.

```text
usage: mossrail npc apply-action [-h] request

positional arguments:
  request     Workspace-relative GOAP request JSON

options:
  -h, --help  show this help message and exit
```

### `./mossrail npc simulate`

Ajuda executável: `./mossrail npc simulate --help`.

```text
usage: mossrail npc simulate [-h] --scenario SCENARIO [--require-goal]

options:
  -h, --help           show this help message and exit
  --scenario SCENARIO  Workspace-relative NPC simulation JSON
  --require-goal       Return exit 3 if a declared goal is never reached
```

### `./mossrail project`

Ajuda executável: `./mossrail project --help`.

```text
usage: mossrail project [-h] {migrate,init,seal,check} ...

positional arguments:
  {migrate,init,seal,check}
    init                Initialize an empty directory from a verified local seed

options:
  -h, --help            show this help message and exit
```

### `./mossrail project migrate`

Ajuda executável: `./mossrail project migrate --help`.

```text
usage: mossrail project migrate [-h] --id KIT_PROJECT_ID [--entry ENTRY]

options:
  -h, --help           show this help message and exit
  --id KIT_PROJECT_ID
  --entry ENTRY
```

### `./mossrail project init`

Ajuda executável: `./mossrail project init --help`.

```text
usage: mossrail project init [-h] --id KIT_PROJECT_ID --source SOURCE

options:
  -h, --help           show this help message and exit
  --id KIT_PROJECT_ID
  --source SOURCE
```

### `./mossrail project seal`

Ajuda executável: `./mossrail project seal --help`.

```text
usage: mossrail project seal [-h]

options:
  -h, --help  show this help message and exit
```

### `./mossrail project check`

Ajuda executável: `./mossrail project check --help`.

```text
usage: mossrail project check [-h] [--strict]

options:
  -h, --help  show this help message and exit
  --strict    Also require the normative layout documents
```

### `./mossrail level`

Ajuda executável: `./mossrail level --help`.

```text
usage: mossrail level [-h] {check,blockout} ...

positional arguments:
  {check,blockout}
    blockout        Assemble, inspect and replay a modular 2D greybox

options:
  -h, --help        show this help message and exit
```

### `./mossrail level check`

Ajuda executável: `./mossrail level check --help`.

```text
usage: mossrail level check [-h] --project PROJECT [--rules RULES]

options:
  -h, --help         show this help message and exit
  --project PROJECT
  --rules RULES
```

### `./mossrail level blockout`

Ajuda executável: `./mossrail level blockout --help`.

```text
usage: mossrail level blockout [-h] --spec SPEC [--require-pass]

options:
  -h, --help      show this help message and exit
  --spec SPEC     Workspace-relative level-blockout v1 specification
  --require-pass  Return exit 3 if a goal or sight gate fails
```

### `./mossrail visual-script`

Ajuda executável: `./mossrail visual-script --help`.

```text
usage: mossrail visual-script [-h] {inspect,run,diff,profile,profile-diff,profile-edit} ...

positional arguments:
  {inspect,run,diff,profile,profile-diff,profile-edit}
    profile             Evaluate a typed visual profile
    profile-diff        Compare validated profile structures
    profile-edit        Return a typed constant edit after exact-revision review

options:
  -h, --help            show this help message and exit
```

### `./mossrail visual-script inspect`

Ajuda executável: `./mossrail visual-script inspect --help`.

```text
usage: mossrail visual-script inspect [-h] graph

positional arguments:
  graph

options:
  -h, --help  show this help message and exit
```

### `./mossrail visual-script run`

Ajuda executável: `./mossrail visual-script run --help`.

```text
usage: mossrail visual-script run [-h] [--state STATE] [--max-steps MAX_STEPS] [--trace TRACE]
                                  graph inputs

positional arguments:
  graph
  inputs

options:
  -h, --help            show this help message and exit
  --state STATE
  --max-steps MAX_STEPS
  --trace TRACE
```

### `./mossrail visual-script diff`

Ajuda executável: `./mossrail visual-script diff --help`.

```text
usage: mossrail visual-script diff [-h] graph after

positional arguments:
  graph
  after

options:
  -h, --help  show this help message and exit
```

### `./mossrail visual-script profile`

Ajuda executável: `./mossrail visual-script profile --help`.

```text
usage: mossrail visual-script profile [-h] --plan PLAN

options:
  -h, --help   show this help message and exit
  --plan PLAN
```

### `./mossrail visual-script profile-diff`

Ajuda executável: `./mossrail visual-script profile-diff --help`.

```text
usage: mossrail visual-script profile-diff [-h] --before BEFORE --after AFTER

options:
  -h, --help       show this help message and exit
  --before BEFORE
  --after AFTER
```

### `./mossrail visual-script profile-edit`

Ajuda executável: `./mossrail visual-script profile-edit --help`.

```text
usage: mossrail visual-script profile-edit [-h] --plan PLAN --node NODE --value VALUE
                                           --expected-sha EXPECTED_SHA

options:
  -h, --help            show this help message and exit
  --plan PLAN
  --node NODE
  --value VALUE
  --expected-sha EXPECTED_SHA
```

### `./mossrail replay`

Ajuda executável: `./mossrail replay --help`.

```text
usage: mossrail replay [-h]
                       {capture,reproduce,compare,travel,crash,reproduce-crash,share,verify-share,unpack-share,reproduce-share}
                       ...

positional arguments:
  {capture,reproduce,compare,travel,crash,reproduce-crash,share,verify-share,unpack-share,reproduce-share}
    share               Export a controls-only, privacy-minimized replay

options:
  -h, --help            show this help message and exit
```

### `./mossrail replay capture`

Ajuda executável: `./mossrail replay capture --help`.

```text
usage: mossrail replay capture [-h] [--input INPUT] --frames FRAMES --out OUT

options:
  -h, --help       show this help message and exit
  --input INPUT
  --frames FRAMES
  --out OUT
```

### `./mossrail replay reproduce`

Ajuda executável: `./mossrail replay reproduce --help`.

```text
usage: mossrail replay reproduce [-h] --capsule CAPSULE [--current-input CURRENT_INPUT]
                                 [--allow-engine-change]

options:
  -h, --help            show this help message and exit
  --capsule CAPSULE
  --current-input CURRENT_INPUT
  --allow-engine-change
```

### `./mossrail replay compare`

Ajuda executável: `./mossrail replay compare --help`.

```text
usage: mossrail replay compare [-h] --baseline BASELINE --current CURRENT
                               [--max-ticks MAX_TICKS] [--tolerance TOLERANCE]

options:
  -h, --help            show this help message and exit
  --baseline BASELINE
  --current CURRENT
  --max-ticks MAX_TICKS
  --tolerance TOLERANCE
```

### `./mossrail replay travel`

Ajuda executável: `./mossrail replay travel --help`.

```text
usage: mossrail replay travel [-h] --capsule CAPSULE --plan PLAN

options:
  -h, --help         show this help message and exit
  --capsule CAPSULE
  --plan PLAN
```

### `./mossrail replay crash`

Ajuda executável: `./mossrail replay crash --help`.

```text
usage: mossrail replay crash [-h] [--input INPUT] --frames FRAMES [--timeout-ms TIMEOUT_MS]
                             --out OUT

options:
  -h, --help            show this help message and exit
  --input INPUT
  --frames FRAMES
  --timeout-ms TIMEOUT_MS
  --out OUT
```

### `./mossrail replay reproduce-crash`

Ajuda executável: `./mossrail replay reproduce-crash --help`.

```text
usage: mossrail replay reproduce-crash [-h] --receipt RECEIPT --out OUT

options:
  -h, --help         show this help message and exit
  --receipt RECEIPT
  --out OUT
```

### `./mossrail replay share`

Ajuda executável: `./mossrail replay share --help`.

```text
usage: mossrail replay share [-h] (--input INPUT | --capsule CAPSULE) [--frames FRAMES] --out
                             OUT

options:
  -h, --help         show this help message and exit
  --input INPUT
  --capsule CAPSULE
  --frames FRAMES
  --out OUT
```

### `./mossrail replay verify-share`

Ajuda executável: `./mossrail replay verify-share --help`.

```text
usage: mossrail replay verify-share [-h] --share SHARE [--expect-sha256 EXPECT_SHA256]

options:
  -h, --help            show this help message and exit
  --share SHARE
  --expect-sha256 EXPECT_SHA256
```

### `./mossrail replay unpack-share`

Ajuda executável: `./mossrail replay unpack-share --help`.

```text
usage: mossrail replay unpack-share [-h] --share SHARE [--expect-sha256 EXPECT_SHA256] --out
                                    OUT

options:
  -h, --help            show this help message and exit
  --share SHARE
  --expect-sha256 EXPECT_SHA256
  --out OUT
```

### `./mossrail replay reproduce-share`

Ajuda executável: `./mossrail replay reproduce-share --help`.

```text
usage: mossrail replay reproduce-share [-h] --share SHARE [--expect-sha256 EXPECT_SHA256]
                                       --project PROJECT

options:
  -h, --help            show this help message and exit
  --share SHARE
  --expect-sha256 EXPECT_SHA256
  --project PROJECT
```

### `./mossrail prefab`

Ajuda executável: `./mossrail prefab --help`.

```text
usage: mossrail prefab [-h] {pin,validate,materialize,repin} ...

positional arguments:
  {pin,validate,materialize,repin}

options:
  -h, --help            show this help message and exit
```

### `./mossrail prefab pin`

Ajuda executável: `./mossrail prefab pin --help`.

```text
usage: mossrail prefab pin [-h] path

positional arguments:
  path

options:
  -h, --help  show this help message and exit
```

### `./mossrail prefab validate`

Ajuda executável: `./mossrail prefab validate --help`.

```text
usage: mossrail prefab validate [-h] manifest

positional arguments:
  manifest

options:
  -h, --help  show this help message and exit
```

### `./mossrail prefab materialize`

Ajuda executável: `./mossrail prefab materialize --help`.

```text
usage: mossrail prefab materialize [-h] manifest

positional arguments:
  manifest

options:
  -h, --help  show this help message and exit
```

### `./mossrail prefab repin`

Ajuda executável: `./mossrail prefab repin --help`.

```text
usage: mossrail prefab repin [-h] --path PATH --expect-old EXPECT_OLD manifest

positional arguments:
  manifest

options:
  -h, --help            show this help message and exit
  --path PATH
  --expect-old EXPECT_OLD
```

### `./mossrail scene`

Ajuda executável: `./mossrail scene --help`.

```text
usage: mossrail scene [-h]
                      {apply,revert,history,ecs-plan,physics-preview,diff,audit,watch} ...

positional arguments:
  {apply,revert,history,ecs-plan,physics-preview,diff,audit,watch}

options:
  -h, --help            show this help message and exit
```

### `./mossrail scene apply`

Ajuda executável: `./mossrail scene apply --help`.

```text
usage: mossrail scene apply [-h] --expected-revision EXPECTED_REVISION [--actor ACTOR] --ops
                            OPS [--dry-run]
                            path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --actor ACTOR
  --ops OPS             Workspace-relative command JSON file
  --dry-run
```

### `./mossrail scene revert`

Ajuda executável: `./mossrail scene revert --help`.

```text
usage: mossrail scene revert [-h] --expected-revision EXPECTED_REVISION [--actor ACTOR]
                             path transaction

positional arguments:
  path
  transaction

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --actor ACTOR
```

### `./mossrail scene history`

Ajuda executável: `./mossrail scene history --help`.

```text
usage: mossrail scene history [-h] [--limit LIMIT] [--offset OFFSET] path

positional arguments:
  path

options:
  -h, --help       show this help message and exit
  --limit LIMIT
  --offset OFFSET
```

### `./mossrail scene ecs-plan`

Ajuda executável: `./mossrail scene ecs-plan --help`.

```text
usage: mossrail scene ecs-plan [-h] --expected-revision EXPECTED_REVISION --snapshot SNAPSHOT
                               path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --snapshot SNAPSHOT   Workspace-relative authoring ECS snapshot
```

### `./mossrail scene physics-preview`

Ajuda executável: `./mossrail scene physics-preview --help`.

```text
usage: mossrail scene physics-preview [-h] --expected-revision EXPECTED_REVISION --probe PROBE
                                      path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --probe PROBE         Workspace-relative probe JSON
```

### `./mossrail scene diff`

Ajuda executável: `./mossrail scene diff --help`.

```text
usage: mossrail scene diff [-h] --expected-revision EXPECTED_REVISION --base-revision
                           BASE_REVISION [--kind {added,removed,changed}]
                           [--contains CONTAINS] [--fields FIELDS] [--limit LIMIT]
                           [--offset OFFSET]
                           path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --base-revision BASE_REVISION
  --kind {added,removed,changed}
  --contains CONTAINS
  --fields FIELDS
  --limit LIMIT
  --offset OFFSET
```

### `./mossrail scene audit`

Ajuda executável: `./mossrail scene audit --help`.

```text
usage: mossrail scene audit [-h] --expected-revision EXPECTED_REVISION [--limit LIMIT]
                            [--offset OFFSET]
                            path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --expected-revision EXPECTED_REVISION
  --limit LIMIT
  --offset OFFSET
```

### `./mossrail scene watch`

Ajuda executável: `./mossrail scene watch --help`.

```text
usage: mossrail scene watch [-h] --after-revision AFTER_REVISION [--timeout-ms TIMEOUT_MS]
                            path

positional arguments:
  path

options:
  -h, --help            show this help message and exit
  --after-revision AFTER_REVISION
  --timeout-ms TIMEOUT_MS
```

### `./mossrail rpc`

Ajuda executável: `./mossrail rpc --help`.

```text
usage: mossrail rpc [-h] [--allow-write]

options:
  -h, --help     show this help message and exit
  --allow-write
```

### `./mossrail mcp`

Ajuda executável: `./mossrail mcp --help`.

```text
usage: mossrail mcp [-h] [--allow-write]

options:
  -h, --help     show this help message and exit
  --allow-write
```

## CLI nativa

### Sintaxe anunciada nas ajudas nativas

As linhas abaixo são invocações documentadas pelo executável, não novos comandos de ajuda. Nem toda invocação nativa expõe `--help` próprio. As entradas de ajuda verificadas vêm a seguir.

```text
engine --new DIR --template platformer|topdown-rpg|roguelike
engine --validate PROJECT [--input INPUT] [--visual-graph GRAPH.json]
engine --project PROJECT [--frames 120] [--input INPUT] [--out renders]
engine --sfx EFFECT.json --out EFFECT.wav [--seed 1]
engine asset --help | scene --help | trailer --help | review --help | schema
engine workshop --help
engine navigation path GRID.json
engine physics-query SCENE.json
engine rigid-2d SCENE.json
engine rigid-shape-2d SCENE.json
engine mesh import --in MODEL --out MAQUETTE.json
engine timeline --help
engine pose3d sample --in CLIP.json --time SECONDS
engine pose3d skin --help
engine scene-graph resolve SCENE.json
engine ecs apply INPUT.json [--summary] | import-scene SCENE.json
engine scene-visual render SCENE.json --out NEW_DIR [--time-ms 0]
engine localization --help
engine gameplay-framework --help
engine animation-2d --help
engine runtime-check
engine kernel replay PROJECT SCHEDULE.json INPUT.json
engine --help | --version
engine schema [--json]
engine capabilities [--json]
engine grid compile --in BOARD.json --out TABLE.json
engine atelier plan --in PIPELINE [--json]
engine atelier run --in PIPELINE --out BUNDLE [--cache VERIFIED_BUNDLE] [--json]
engine art check --in DIRECTION [--json]
engine ui inspect --in INTERFACE --view ID --size "[320,180]" [--tokens JSON] [--json]
engine ui preview --in INTERFACE --view ID --size "[320,180]" --out PNG [--tokens JSON] [--input ACTION] [--at "[X,Y]"]
engine ui brand --in BRAND --out DIRECTORY
engine review choices --in CHOICES --out DIRECTORY
engine review character --in CHARACTER --out DIRECTORY
engine build explain --in GRAPH [--cache FILE] [--json]
engine asset inspect --in ASSET [--json]
engine asset import --in PNG --spec IMPORT --out ASSET [--preview | --faithful] [--json]
engine asset composite --in ASSET --background PNG --out DIRECTORY [--at "[0,0]"] [--frame ID] [--json]
engine asset patch --in ASSET --patch PATCH [--out VARIANT | --dry-run] [--json]
engine asset render --in ASSET --out DIRECTORY [--reduced-motion] [--json]
engine asset diff --before ASSET --after VARIANT [--out DIRECTORY] [--json]
engine scene paint --in PAINT_SCENE --out DIRECTORY [--tick N] [--json]
engine scene session --in SCENE [--out LOG_DIRECTORY] [--saves SAVE_DIRECTORY]
engine scene render --in SCENE --out DIRECTORY [--tick N] [--debug] [--json]
engine trailer render --in EDL --out DIRECTORY [--mp4] [--json]
engine review verify --in LEGACY_RENDER_BUNDLE [--json]
engine review style --in STYLE --out DIRECTORY [--json]
engine review report --in ASSET --out DIRECTORY [--json]
engine workshop inspect --in WORLD.json
engine workshop poses|session|maquette|nd-view --in WORLD.json --out NEW_DIRECTORY
engine workshop session3d --in WORLD3D.json [--out LOG_DIRECTORY]
engine workshop path --in WORLD.json --input TARGET.json --out NEW_DIRECTORY
engine workshop replay --in WORLD.json --input REPLAY.json --out NEW_DIRECTORY
engine workshop compare --before WORLD.json --in WORLD.json --input REPLAY.json --out NEW_DIRECTORY
engine timeline validate TIMELINE.json
engine timeline sample TIMELINE.json TIME [FROM]
engine localization validate CATALOG.json
engine localization audit CATALOG.json LOCALE
engine localization resolve CATALOG.json LOCALE KEY [ARGS.json]
engine localization asset CATALOG.json LOCALE KEY
engine runtime-check  # deterministic native stack trace in JSON
engine game inspect --in GAME
engine game audio --in GAME
engine game session --in GAME --out DIRECTORY
engine game scaffold --in GAME --out DIRECTORY --id ID
engine game capture --in GAME --replay INPUT --out DIRECTORY [--portrait]
```

### `./build/engine`

Ajuda executável: `./build/engine --help`.

```text
pixel-engine 1.0.3
Usage:
  engine --new DIR --template platformer|topdown-rpg|roguelike
  engine --validate PROJECT [--input INPUT] [--visual-graph GRAPH.json]
  engine --project PROJECT [--frames 120] [--input INPUT] [--out renders]
      [--scale 3] [--capture 60] [--screenshots EVERY_N_FRAMES] [--ecs 0|1] [--ecs-frame FRAME] [--visual-frame FRAME] [--headless 0|1] [--neutral-lighting 0|1] [--profile 0|1]
      [--save-root DIR --save-slot NAME [--resume 0|1] [--autosave EVERY_N_FRAMES]] (Linux, headless only)
      [--visual-graph GRAPH.json] (observer; not combined with checkpoints)
  engine --sfx EFFECT.json --out EFFECT.wav [--seed 1]
  engine asset --help | scene --help | trailer --help | review --help | schema
  engine workshop --help
  engine navigation path GRID.json
  engine physics-query SCENE.json
  engine rigid-2d SCENE.json
  engine rigid-shape-2d SCENE.json
  engine mesh import --in MODEL --out MAQUETTE.json
  engine timeline --help
  engine pose3d sample --in CLIP.json --time SECONDS
  engine pose3d skin --help
  engine scene-graph resolve SCENE.json
  engine ecs apply INPUT.json [--summary] | import-scene SCENE.json
  engine scene-visual render SCENE.json --out NEW_DIR [--time-ms 0]
  engine localization --help
  engine gameplay-framework --help
  engine animation-2d --help
  engine runtime-check
  engine kernel replay PROJECT SCHEDULE.json INPUT.json
  engine --help | --version

PROJECT is a directory, mossrail.toml, project.json, or project.toml.
```

### `./build/engine asset`

Ajuda executável: `./build/engine asset --help`.

```text
Authoring commands (schema v1):
  engine schema [--json]
  engine workshop --help
  engine capabilities [--json]
  engine grid compile --in BOARD.json --out TABLE.json
  engine atelier plan --in PIPELINE [--json]
  engine atelier run --in PIPELINE --out BUNDLE [--cache VERIFIED_BUNDLE] [--json]
  engine art check --in DIRECTION [--json]
  engine ui inspect --in INTERFACE --view ID --size "[320,180]" [--tokens JSON] [--json]
  engine ui preview --in INTERFACE --view ID --size "[320,180]" --out PNG [--tokens JSON] [--input ACTION] [--at "[X,Y]"]
  engine ui brand --in BRAND --out DIRECTORY
  engine review choices --in CHOICES --out DIRECTORY
  engine review character --in CHARACTER --out DIRECTORY
  engine build explain --in GRAPH [--cache FILE] [--json]
  engine asset inspect --in ASSET [--json]
  engine asset import --in PNG --spec IMPORT --out ASSET [--preview | --faithful] [--json]
  engine asset composite --in ASSET --background PNG --out DIRECTORY [--at "[0,0]"] [--frame ID] [--json]
  engine asset patch --in ASSET --patch PATCH [--out VARIANT | --dry-run] [--json]
  engine asset render --in ASSET --out DIRECTORY [--reduced-motion] [--json]
  engine asset diff --before ASSET --after VARIANT [--out DIRECTORY] [--json]
  engine scene paint --in PAINT_SCENE --out DIRECTORY [--tick N] [--json]
  engine scene session --in SCENE [--out LOG_DIRECTORY] [--saves SAVE_DIRECTORY]
  engine scene render --in SCENE --out DIRECTORY [--tick N] [--debug] [--json]
  engine trailer render --in EDL --out DIRECTORY [--mp4] [--json]
  engine review verify --in LEGACY_RENDER_BUNDLE [--json]
  engine review style --in STYLE --out DIRECTORY [--json]
  engine review report --in ASSET --out DIRECTORY [--json]
```

### `./build/engine scene`

Ajuda executável: `./build/engine scene --help`.

```text
Authoring commands (schema v1):
  engine schema [--json]
  engine workshop --help
  engine capabilities [--json]
  engine grid compile --in BOARD.json --out TABLE.json
  engine atelier plan --in PIPELINE [--json]
  engine atelier run --in PIPELINE --out BUNDLE [--cache VERIFIED_BUNDLE] [--json]
  engine art check --in DIRECTION [--json]
  engine ui inspect --in INTERFACE --view ID --size "[320,180]" [--tokens JSON] [--json]
  engine ui preview --in INTERFACE --view ID --size "[320,180]" --out PNG [--tokens JSON] [--input ACTION] [--at "[X,Y]"]
  engine ui brand --in BRAND --out DIRECTORY
  engine review choices --in CHOICES --out DIRECTORY
  engine review character --in CHARACTER --out DIRECTORY
  engine build explain --in GRAPH [--cache FILE] [--json]
  engine asset inspect --in ASSET [--json]
  engine asset import --in PNG --spec IMPORT --out ASSET [--preview | --faithful] [--json]
  engine asset composite --in ASSET --background PNG --out DIRECTORY [--at "[0,0]"] [--frame ID] [--json]
  engine asset patch --in ASSET --patch PATCH [--out VARIANT | --dry-run] [--json]
  engine asset render --in ASSET --out DIRECTORY [--reduced-motion] [--json]
  engine asset diff --before ASSET --after VARIANT [--out DIRECTORY] [--json]
  engine scene paint --in PAINT_SCENE --out DIRECTORY [--tick N] [--json]
  engine scene session --in SCENE [--out LOG_DIRECTORY] [--saves SAVE_DIRECTORY]
  engine scene render --in SCENE --out DIRECTORY [--tick N] [--debug] [--json]
  engine trailer render --in EDL --out DIRECTORY [--mp4] [--json]
  engine review verify --in LEGACY_RENDER_BUNDLE [--json]
  engine review style --in STYLE --out DIRECTORY [--json]
  engine review report --in ASSET --out DIRECTORY [--json]
```

### `./build/engine trailer`

Ajuda executável: `./build/engine trailer --help`.

```text
Authoring commands (schema v1):
  engine schema [--json]
  engine workshop --help
  engine capabilities [--json]
  engine grid compile --in BOARD.json --out TABLE.json
  engine atelier plan --in PIPELINE [--json]
  engine atelier run --in PIPELINE --out BUNDLE [--cache VERIFIED_BUNDLE] [--json]
  engine art check --in DIRECTION [--json]
  engine ui inspect --in INTERFACE --view ID --size "[320,180]" [--tokens JSON] [--json]
  engine ui preview --in INTERFACE --view ID --size "[320,180]" --out PNG [--tokens JSON] [--input ACTION] [--at "[X,Y]"]
  engine ui brand --in BRAND --out DIRECTORY
  engine review choices --in CHOICES --out DIRECTORY
  engine review character --in CHARACTER --out DIRECTORY
  engine build explain --in GRAPH [--cache FILE] [--json]
  engine asset inspect --in ASSET [--json]
  engine asset import --in PNG --spec IMPORT --out ASSET [--preview | --faithful] [--json]
  engine asset composite --in ASSET --background PNG --out DIRECTORY [--at "[0,0]"] [--frame ID] [--json]
  engine asset patch --in ASSET --patch PATCH [--out VARIANT | --dry-run] [--json]
  engine asset render --in ASSET --out DIRECTORY [--reduced-motion] [--json]
  engine asset diff --before ASSET --after VARIANT [--out DIRECTORY] [--json]
  engine scene paint --in PAINT_SCENE --out DIRECTORY [--tick N] [--json]
  engine scene session --in SCENE [--out LOG_DIRECTORY] [--saves SAVE_DIRECTORY]
  engine scene render --in SCENE --out DIRECTORY [--tick N] [--debug] [--json]
  engine trailer render --in EDL --out DIRECTORY [--mp4] [--json]
  engine review verify --in LEGACY_RENDER_BUNDLE [--json]
  engine review style --in STYLE --out DIRECTORY [--json]
  engine review report --in ASSET --out DIRECTORY [--json]
```

### `./build/engine review`

Ajuda executável: `./build/engine review --help`.

```text
Authoring commands (schema v1):
  engine schema [--json]
  engine workshop --help
  engine capabilities [--json]
  engine grid compile --in BOARD.json --out TABLE.json
  engine atelier plan --in PIPELINE [--json]
  engine atelier run --in PIPELINE --out BUNDLE [--cache VERIFIED_BUNDLE] [--json]
  engine art check --in DIRECTION [--json]
  engine ui inspect --in INTERFACE --view ID --size "[320,180]" [--tokens JSON] [--json]
  engine ui preview --in INTERFACE --view ID --size "[320,180]" --out PNG [--tokens JSON] [--input ACTION] [--at "[X,Y]"]
  engine ui brand --in BRAND --out DIRECTORY
  engine review choices --in CHOICES --out DIRECTORY
  engine review character --in CHARACTER --out DIRECTORY
  engine build explain --in GRAPH [--cache FILE] [--json]
  engine asset inspect --in ASSET [--json]
  engine asset import --in PNG --spec IMPORT --out ASSET [--preview | --faithful] [--json]
  engine asset composite --in ASSET --background PNG --out DIRECTORY [--at "[0,0]"] [--frame ID] [--json]
  engine asset patch --in ASSET --patch PATCH [--out VARIANT | --dry-run] [--json]
  engine asset render --in ASSET --out DIRECTORY [--reduced-motion] [--json]
  engine asset diff --before ASSET --after VARIANT [--out DIRECTORY] [--json]
  engine scene paint --in PAINT_SCENE --out DIRECTORY [--tick N] [--json]
  engine scene session --in SCENE [--out LOG_DIRECTORY] [--saves SAVE_DIRECTORY]
  engine scene render --in SCENE --out DIRECTORY [--tick N] [--debug] [--json]
  engine trailer render --in EDL --out DIRECTORY [--mp4] [--json]
  engine review verify --in LEGACY_RENDER_BUNDLE [--json]
  engine review style --in STYLE --out DIRECTORY [--json]
  engine review report --in ASSET --out DIRECTORY [--json]
```

### `./build/engine workshop`

Ajuda executável: `./build/engine workshop --help`.

```text
engine workshop inspect --in WORLD.json
engine workshop poses|session|maquette|nd-view --in WORLD.json --out NEW_DIRECTORY
engine workshop session3d --in WORLD3D.json [--out LOG_DIRECTORY]
engine workshop path --in WORLD.json --input TARGET.json --out NEW_DIRECTORY
engine workshop replay --in WORLD.json --input REPLAY.json --out NEW_DIRECTORY
engine workshop compare --before WORLD.json --in WORLD.json --input REPLAY.json --out NEW_DIRECTORY
```

### `./build/engine navigation`

Ajuda executável: `./build/engine navigation --help`.

```text
engine navigation path GRID.json
```

### `./build/engine physics-query`

Ajuda executável: `./build/engine physics-query --help`.

```text
engine physics-query SCENE.json
```

### `./build/engine mesh`

Ajuda executável: `./build/engine mesh --help`.

```text
engine mesh import --in MODEL --out MAQUETTE.json
```

### `./build/engine timeline`

Ajuda executável: `./build/engine timeline --help`.

```text
Usage:
  engine timeline validate TIMELINE.json
  engine timeline sample TIMELINE.json TIME [FROM]
TIME and FROM are seconds. With FROM, includes markers crossed in (FROM,TIME].
```

### `./build/engine pose3d`

Ajuda executável: `./build/engine pose3d --help`.

```text
Usage: engine pose3d sample --in CLIP.json --time SECONDS [--time SECONDS ...] [--json]
       engine pose3d skin --in SKIN.json --time SECONDS [--time SECONDS ...] [--json]
```

### `./build/engine scene-graph`

Ajuda executável: `./build/engine scene-graph --help`.

```text
Usage: engine scene-graph resolve FILE.json
Outputs each node's world matrix [a,b,c,d,tx,ty] in source order.
```

### `./build/engine ecs`

Ajuda executável: `./build/engine ecs --help`.

```text
Usage: engine ecs apply BATCH.json [--summary] or engine ecs import-scene SCENE.json
```

### `./build/engine scene-visual`

Ajuda executável: `./build/engine scene-visual --help`.

```text
Usage: engine scene-visual render SCENE.json --out NEW_DIR [--time-ms 0..86400000]
```

### `./build/engine localization`

Ajuda executável: `./build/engine localization --help`.

```text
engine localization validate CATALOG.json
engine localization audit CATALOG.json LOCALE
engine localization resolve CATALOG.json LOCALE KEY [ARGS.json]
engine localization asset CATALOG.json LOCALE KEY
```

### `./build/engine runtime-check`

Ajuda executável: `./build/engine runtime-check --help`.

```text
engine runtime-check  # deterministic native stack trace in JSON
```

### `./build/engine kernel`

Ajuda executável: `./build/engine kernel --help`.

```text
engine kernel replay PROJECT SCHEDULE.json INPUT.json
```

### `./build/engine game`

Ajuda executável: `./build/engine game --help`.

```text
engine game inspect --in GAME
engine game audio --in GAME
engine game session --in GAME --out DIRECTORY
engine game scaffold --in GAME --out DIRECTORY --id ID
engine game capture --in GAME --replay INPUT --out DIRECTORY [--portrait]
```

### `./build/engine gameplay-framework`

Ajuda executável: `./build/engine gameplay-framework --help`.

```text
Usage: engine gameplay-framework run PROFILE.json --project PROJECT --frames N [--input INPUT]
Run an opt-in, deterministic local 2D Scene with native gameplay rules.
Writes a versioned JSON report to stdout. Does not modify the project.
```

### `./build/engine animation-2d`

Ajuda executável: `./build/engine animation-2d --help`.

```text
Usage: engine animation-2d sample PROFILE.json --rig RIG.json [--target-rig RIG.json]
       [--palette SCENE.json --out NEW_DIR]
Sample native 2D animation clips, transitions, layers, retarget and IK.
```

## Módulos anunciados por descoberta

As entradas são dados da saída de `./mossrail capabilities`, não comandos executados para gerar a referência.

| Módulo | Entrada declarada | Guia |
| --- | --- | --- |
| `acceptance_evidence` | `python3 tools/mossrail_acceptance_evidence.py` | [documentação](../mossrail_acceptance_evidence.md) |
| `agent_api` | `./mossrail api describe` | [documentação](../SDK-AGENTES-LOCAL.md) |
| `agent_benchmark` | `./mossrail agent-benchmark cases` | [documentação](../BENCHMARK-AGENTES.md) |
| `agent_docs` | `./mossrail docs index` | [documentação](../REFERENCIA-AGENTES.md) |
| `agent_monitor` | `./mossrail monitor status --help` | [documentação](../MONITORAMENTO-AGENTES.md) |
| `anchored_world` | `python3 tools/mossrail_anchored_world.py --help` | [documentação](../MUNDOS-ADITIVOS.md) |
| `animation3d_flow` | `./mossrail animation3d run` | [documentação](../ANIMACAO-3D-FLUXOS.md) |
| `animation_2d` | `build/engine animation-2d --help` | [documentação](../ANIMACAO-2D-NATIVA.md) |
| `architecture` | `./mossrail architecture verify` | [documentação](../ARQUITETURA-VERIFICAVEL.md) |
| `arena_gameplay` | `./mossrail arena run` | [documentação](../ARENA-COMBATE.md) |
| `art_check` | `python3 tools/mossrail_art_check.py --root PROJECT --manifest MANIFEST` | [documentação](../ART-CONSISTENCY.md) |
| `art_direction` | `./mossrail art-direction render --help` | [documentação](../DIRECAO-ARTISTICA.md) |
| `art_workflow` | `./mossrail art-workflow sprites` | [documentação](../OFICINA-ARTE-INTEROP.md) |
| `asset_build` | `./mossrail asset-build` | [documentação](../PIPELINE-ASSETS.md) |
| `asset_inventory` | `python3 tools/asset_inventory.py` | [documentação](../MOSSRAIL-ASSET-INVENTORY.md) |
| `balance_lab` | `./mossrail balance run` | [documentação](../LAB-BALANCEAMENTO.md) |
| `build_system` | `./mossrail build-system run` | [documentação](../SISTEMA-DE-BUILD.md) |
| `camera_director` | `python3 tools/mossrail_camera.py --help` | [documentação](../CAMERAS-DE-GAMEPLAY.md) |
| `cinematic` | `./mossrail cinematic render --help` | [documentação](../SEQUENCIADOR-CINEMATICO.md) |
| `cli_operations` | `./mossrail tool list` | [documentação](../CLI-OPERACOES.md) |
| `combat_rules` | `python3 tools/combat_rules.py` | [documentação](../COMBAT-RULES.md) |
| `components` | `./mossrail components run` | [documentação](../COMPONENTES-REUTILIZAVEIS.md) |
| `context` | `./mossrail context --help` | [documentação](../CONTEXTO-AGENTES.md) |
| `controller_course` | `./mossrail controller run` | [documentação](../CONTROLADORES.md) |
| `diagnostics` | `./mossrail diagnostics report --help` | [documentação](../DIAGNOSTICO-ESTRUTURADO.md) |
| `ecs` | `build/engine ecs apply` | [documentação](../ECS.md) |
| `ecs_flow` | `./mossrail ecs-flow run` | [documentação](../ECS-FLUXOS.md) |
| `editor_workbench` | `make test-editor-workbench PORTABLE_BUILD=DIR` | [documentação](../EDITOR-INTERFACE.md) |
| `engine_layout` | `./scripts/check-engine-layout --namespace runtime` | [documentação](../ENGINE-LAYOUT.md) |
| `foundation` | `./mossrail foundation verify` | [documentação](../FUNDACAO-AI-NATIVE.md) |
| `game_design` | `./mossrail design analyze --spec FILE --seed SEED --trials N` | [documentação](../GAME-DESIGN.md) |
| `game_inventory` | `node tools/game-inventory-cli.cjs` | [documentação](../GAME-INVENTORY.md) |
| `game_ui` | `./mossrail game-ui render` | [documentação](../INTERFACE-JOGOS.md) |
| `gameplay_check` | `python3 tools/gameplay_check.py` | [documentação](../GAMEPLAY-CHECK.md) |
| `gameplay_framework` | `build/engine gameplay-framework --help` | [documentação](../GAMEPLAY-FRAMEWORK-NATIVO.md) |
| `gameplay_simulation` | `./mossrail simulate gameplay` | [documentação](../SIMULACAO-GAMEPLAY.md) |
| `gameplay_validation` | `./mossrail gameplay validate --help` | [documentação](../VALIDACAO-GAMEPLAY.md) |
| `genre_starters` | `./mossrail genres catalog` | [documentação](../TEMPLATES-GENEROS.md) |
| `governance` | `./mossrail governance verify` | [documentação](../GOVERNANCA-LOCAL.md) |
| `level_blockout` | `./mossrail level blockout --help` | [documentação](../LEVEL-BLOCKOUT.md) |
| `level_check` | `./mossrail level check --project PATH` | [documentação](../LEVEL-DESIGN-CHECK.md) |
| `lighting_bake` | `./mossrail lighting bake` | [documentação](../ILUMINACAO-3D.md) |
| `loot_balance` | `python3 tools/loot_balance.py` | [documentação](../LOOT-BALANCE.md) |
| `material_pipeline` | `./mossrail material build` | [documentação](../SHADERS-MATERIAIS.md) |
| `mission_softlock_search` | `./mossrail level check --project PATH --rules RULES` | [documentação](../LEVEL-DESIGN-CHECK.md) |
| `native_benchmark` | `python3 tools/native_benchmark.py --engine build/engine` | [documentação](../NATIVE-BENCHMARK.md) |
| `native_checkpoints` | `build/engine --project PROJECT --headless 1 --save-root DIR --save-slot NAME` | [documentação](../PERSISTENCIA-NATIVA.md) |
| `native_kernel` | `./mossrail kernel replay` | [documentação](../NUCLEO-NATIVO.md) |
| `native_localization` | `build/engine localization --help` | [documentação](../localization_native.md) |
| `native_visual_graph` | `build/engine --project PROJECT --visual-graph GRAPH` | [documentação](../VISUAL-GRAPH-NATIVE.md) |
| `npc_goap` | `./mossrail npc plan` | [documentação](../GAME-GOAP.md) |
| `npc_simulation` | `./mossrail npc simulate --help` | [documentação](../IA-GAMEPLAY.md) |
| `open_world` | `./mossrail world-stream run` | [documentação](../MUNDOS-ABERTOS.md) |
| `optimization` | `./mossrail optimize compare` | [documentação](../OTIMIZACAO-LOCAL.md) |
| `physics_2d_extensions` | `build/engine rigid-shape-2d --help` | [documentação](../FISICA-2D-EXTENSOES.md) |
| `pixelorama` | `./mossrail pixelorama import` | [documentação](../PIXELORAMA.md) |
| `platform_routes` | `./mossrail platforms catalog` | [documentação](../PLATAFORMAS.md) |
| `playtest_metrics` | `python3 tools/playtest_metrics.py` | [documentação](../PLAYTEST-METRICS.md) |
| `portable_accessibility` | `python3 tools/portable_runtime/package_accessibility.py --help` | [documentação](../ACESSIBILIDADE-PORTATIL.md) |
| `portable_localization` | `python3 tools/portable_runtime/package_localization.py --help` | [documentação](../LOCALIZACAO-PORTATIL.md) |
| `portable_narrative` | `python3 tools/portable_runtime/package_narrative.py --help` | [documentação](../MISSOES-NARRATIVA-PORTATIL.md) |
| `portable_playtest` | `python3 tools/portable_runtime/package_playtest.py --help` | [documentação](../PLAYTEST-PORTATIL.md) |
| `procedural_world` | `./mossrail procedural generate --help` | [documentação](../GERACAO-PROCEDURAL.md) |
| `production` | `python3 tools/mossrail_production.py --plan PLAN status` | [documentação](../PRODUCTION.md) |
| `production_cycle` | `./mossrail cycle review --help` | [documentação](../CICLO-DE-PRODUCAO.md) |
| `production_metrics` | `./mossrail metrics report --events FILE` | [documentação](../METRICAS-DE-PRODUCAO.md) |
| `project_index` | `python3 tools/mossrail_project_index.py` | [documentação](../mossrail_project_index.md) |
| `project_kit` | `./mossrail --workspace PROJECT project check --strict` | [documentação](../PROJECT-KIT.md) |
| `quest_graph` | `node tools/quest-run.cjs` | [documentação](../QUEST-GRAPH.md) |
| `quest_inventory_bridge` | `tools/gameplay-quest-inventory.js` | [documentação](../GAMEPLAY-QUEST-INVENTORY.md) |
| `quest_inventory_portable` | `python3 tools/mossrail_gameplay_portable.py` | [documentação](../PORTABLE-GAMEPLAY-BRIDGE.md) |
| `release_readiness` | `python3 tools/mossrail_release_readiness.py --require-complete` | [documentação](../RELEASE-READINESS.md) |
| `render2d` | `./mossrail render2d render` | [documentação](../RENDERIZACAO-2D.md) |
| `render3d_visibility` | `./mossrail render3d visibility` | [documentação](../RENDERIZACAO-3D.md) |
| `replay_capsule` | `./mossrail replay capture --help` | [documentação](../REPLAY-CAPSULE.md) |
| `replay_compare` | `python3 tools/replay_compare.py` | [documentação](../REPLAY-COMPARE.md) |
| `replay_tools` | `./mossrail replay --help` | [documentação](../REPLAY-WORKFLOW.md) |
| `runtime_inspection` | `build/engine --project PROJECT --headless 1 --ecs 1` | [documentação](../ECS.md) |
| `runtime_profiler` | `./mossrail profiler capture` | [documentação](../PROFILER-RUNTIME.md) |
| `scene_bundle` | `python3 tools/scene_bundle.py` | [documentação](../SCENE-BUNDLE.md) |
| `scene_bundle_verify` | `python3 tools/scene_bundle_verify.py` | [documentação](../SCENE-BUNDLE-VERIFY.md) |
| `scene_capture` | `build/engine scene-visual render` | [documentação](../../SCENE-VISUAL.md) |
| `scene_dependencies` | `python3 tools/scene_dependencies.py` | [documentação](../SCENE-DEPENDENCIES.md) |
| `semantic_index` | `./mossrail context semantic --help` | [documentação](../CONTEXTO-SEMANTICO.md) |
| `spatial_audio_mix` | `python3 tools/mossrail_audio_mix.py --help` | [documentação](../MIXAGEM-ESPACIAL.md) |
| `specialized_tools` | `./mossrail specialized catalog` | [documentação](../FERRAMENTAS-ESPECIALIZADAS.md) |
| `test_framework` | `./mossrail test-framework run` | [documentação](../FRAMEWORK-TESTES.md) |
| `versioned_persistence` | `python3 tools/mossrail_save.py --help` | [documentação](../PERSISTENCIA-VERSIONADA.md) |
| `vfx_particle_graph` | `./mossrail vfx run` | [documentação](../PARTICULAS-VFX.md) |
| `visual_diff` | `python3 tools/mossrail_visual_diff.py --help` | [documentação](../VISUAL-DIFF.md) |
| `visual_feedback` | `./mossrail feedback --help` | [documentação](../FEEDBACK-VISUAL.md) |
| `visual_probe` | `build/engine --project PROJECT --frames COUNT --visual-frame INDEX --out OUTPUT` | [documentação](../VISUAL-PROBE.md) |
| `visual_profiles` | `./mossrail visual-script profile --help` | [documentação](../PERFIS-VISUAIS.md) |
| `visual_quality` | `make test-visual-quality PORTABLE_BUILD=DIR` | [documentação](../VISUAL-QUALITY.md) |
| `visual_script` | `./mossrail visual-script inspect GRAPH` | [documentação](../VISUAL-SCRIPT.md) |
| `visual_script_web` | `python3 tools/portable_runtime/package_visual_script.py` | [documentação](../VISUAL-SCRIPT-WEB.md) |
| `world_navigation` | `python3 tools/mossrail_navigation_world.py --help` | [documentação](../NAVEGACAO-MUNDOS.md) |
