"""Single-writer frame graph for offscreen GL render passes."""
from dataclasses import dataclass

from mossrail_document import fail


# Visibility from an incoherent shader write is required only for the following
# consumer accesses. Ordered framebuffer writes followed by glReadPixels are coherent.
BARRIER = {"shader":0x2000, "indirect":0x0040, "readback":0x0200,
           "vertex":0x0001, "texture":0x0008, "image":0x0020}


@dataclass(frozen=True)
class Pass:
    name: str
    reads: tuple = ()  # tuple[(resource, consuming access)]
    writes: tuple = ()  # tuple[(resource, write domain: shader or ordered)]


def compile_schedule(passes, external, outputs):
    """Select the live subgraph, validate it, and emit per-edge GL barrier masks."""
    def need(ok,message):
        if not ok:
            fail("MR_RENDER3D_GRAPH",message)
    writers = {}
    names = set()
    external = set(external)
    for p in passes:
        need(p.name not in names, f"Repeated pass {p.name}.")
        names.add(p.name)
        for key, domain in p.writes:
            need(domain in {"shader","ordered"}, f"Unknown write domain {domain}.")
            need(key not in writers and key not in external, f"Multiple owners for {key}.")
            writers[key] = p,domain
    schedule, visited, active = [], set(), set()

    def visit(p):
        need(p.name not in active, f"Cycle at pass {p.name}.")
        if p.name in visited:
            return
        active.add(p.name)
        mask = 0
        for key, usage in p.reads:
            need(usage in BARRIER, f"Unknown read access {usage}.")
            if key in external:
                continue
            need(key in writers, f"No producer for {key}.")
            before, domain = writers[key]
            visit(before)
            if domain == "shader":
                mask |= BARRIER[usage]
        active.remove(p.name)
        visited.add(p.name)
        schedule.append((p.name,mask))

    for key in outputs:
        need(key in external or key in writers, f"No producer for output {key}.")
        if key in writers:
            visit(writers[key][0])
    return tuple(schedule)


def execute(schedule, actions, barrier):
    """Run graph-selected callbacks, inserting barriers immediately before use."""
    for name, mask in schedule:
        if name not in actions:
            fail("MR_RENDER3D_GRAPH",f"Missing callback for {name}.")
    for name, mask in schedule:
        if mask:
            barrier(mask)
        actions[name]()
