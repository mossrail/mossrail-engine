"""Evaluate explicit entity and event links against observed native gameplay."""
from mossrail_document import Fault

SCHEMA = "MR_GAMEPLAY_SCHEMA"
MAX_REFERENCES = 64
MAX_FRAMES = 100_000
MAX_ROWS_PER_FRAME = 4096
MAX_ROWS = 2_000_000
BINDING_FIELDS = ("actor", "target", "entity", "item", "object")


def need(condition, message):
    if not condition:
        raise Fault(SCHEMA, message)


def name(value):
    return (type(value) is str and 1 <= len(value) <= 128
            and all(32 <= ord(char) != 127 and not 0xD800 <= ord(char) <= 0xDFFF for char in value))


def fields(value, keys):
    return type(value) is dict and value.keys() == keys


def evaluate(frames, check):
    """Return bounded positive evidence or identify explicitly unobserved links.

    Required entities must appear in native entity listings. Narrative links
    demand a matching identity-bearing event with the entity present on the
    same frame. Objects can ask for a specific identity-bearing event, or
    simply check entity presence without claiming physical reachability.
    This is trace evidence only: a miss does not prove impossibility.
    """
    need(fields(check, {"kind", "id", "required_entities", "narrative", "objects"})
         and check["kind"] == "references" and name(check["id"]),
         "Expected a gameplay reference check with exact fields.")
    required, narratives, objects = (check[key] for key in ("required_entities", "narrative", "objects"))
    need(all(type(rows) is list and len(rows) <= MAX_REFERENCES for rows in (required, narratives, objects)),
         "Expected bounded gameplay reference lists.")
    need(bool(required or narratives or objects), "A gameplay reference check needs at least one reference.")
    need(all(name(x) for x in required), "Required entities must be exact native identifiers.")
    need(all(fields(row, {"entity", "event"}) and name(row["entity"]) and name(row["event"])
             for row in narratives), "Invalid narrative entity/event reference.")
    need(all(fields(row, {"entity", "reachable_via_event"}) and name(row["entity"])
             and (row["reachable_via_event"] is None or name(row["reachable_via_event"])) for row in objects),
         "Invalid object entity/event reference.")
    narrative_pairs = [(row["entity"], row["event"]) for row in narratives]
    object_pairs = [(row["entity"], row["reachable_via_event"]) for row in objects]
    need(all(len(rows) == len(set(rows)) for rows in (required, narrative_pairs, object_pairs)),
         "Duplicate gameplay reference.")
    need(type(frames) is list and 1 <= len(frames) <= MAX_FRAMES, "Expected a bounded native frame trace.")
    pairs = set(narrative_pairs) | {(e, t) for e, t in object_pairs if t is not None}
    types = {t for e, t in pairs}
    wanted = set(required) | {e for e, t in narrative_pairs + object_pairs}

    presence, event_types, bound, same_frame = {}, {}, {}, {}
    previous, seen_rows = -1, 0
    for row in frames:
        need(type(row) is dict and type(row.get("frame")) is int and previous < row["frame"] < MAX_FRAMES
             and all(type(row.get(key)) is list and len(row[key]) <= MAX_ROWS_PER_FRAME
                     for key in ("entities", "events")), "Invalid native frame shape or order.")
        tick = previous = row["frame"]
        entities, events = row["entities"], row["events"]
        seen_rows += len(entities) + len(events)
        need(seen_rows <= MAX_ROWS, "Native reference evidence exceeds its scan budget.")
        active = set()
        for entity in entities:
            need(type(entity) is dict and name(entity.get("id")), "Invalid native entity evidence.")
            entity_id = entity["id"]
            if entity_id in wanted:
                presence.setdefault(entity_id, tick)
                active.add(entity_id)
        for event in events:
            need(type(event) is dict and name(event.get("type")), "Invalid native event evidence.")
            event_type = event["type"]
            if event_type not in types:
                continue
            event_types.setdefault(event_type, tick)
            for role in BINDING_FIELDS:
                entity_id = event.get(role)
                if type(entity_id) is not str or (entity_id, event_type) not in pairs:
                    continue
                pair = entity_id, event_type
                bound.setdefault(pair, tick)
                if entity_id in active:
                    same_frame.setdefault(pair, tick)

    # Preserve check order so the evidence maps back to its input assertions.
    confirmed = []
    for entity in required:
        frame = presence.get(entity)
        confirmed.append({"entity": entity, "passed": frame is not None,
                          "status": "observed" if frame is not None else "unobserved_entity", "frame": frame})

    def missing(entity, event):
        if entity not in presence:
            return "unobserved_entity"
        if event not in event_types:
            return "unobserved_event"
        if (entity, event) not in bound:
            return "unobserved_link"
        return "unobserved_same_frame"

    story = []
    for entity, event in narrative_pairs:
        tick = same_frame.get((entity, event))
        passed = tick is not None
        story.append({"entity": entity, "event": event, "passed": passed,
                      "status": "observed" if passed else missing(entity, event), "frame": tick})

    items = []
    for entity, event in object_pairs:
        entity_frame = presence.get(entity)
        event_frame = bound.get((entity, event))
        passed = entity_frame is not None and (event is None or event_frame is not None)
        status = ("observed_entity_only" if event is None else "observed_link") if passed else missing(entity, event)
        items.append({"entity": entity, "reachable_via_event": event, "passed": passed,
                      "status": status, "entity_frame": entity_frame, "event_frame": event_frame})
    evidence = {"required_entities": confirmed, "narrative": story, "objects": items}
    return {"passed": all(row["passed"] for group in evidence.values() for row in group), "evidence": evidence}
