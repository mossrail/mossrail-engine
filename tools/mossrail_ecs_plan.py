"""Translate an ECS authoring snapshot into reviewable scene edits."""
import math

from mossrail_document import fail, identifier


def invalid():
    fail("MR_ECS_SNAPSHOT", "Expected a version-1 authoring ECS snapshot with valid scene nodes, local transforms and parents.")


def operations(scene, snapshot):
    if not isinstance(snapshot,dict) or type(snapshot.get("version")) is not int or snapshot["version"]!=1:
        invalid()
    slots=snapshot.get("slots"); types=snapshot.get("types")
    if not isinstance(slots,list) or len(slots)>100000 or not isinstance(types,dict):
        invalid()
    def generation(value):
        return type(value) is int and 0<=value<=4294967295
    for state in slots:
        if (not isinstance(state,list) or len(state)!=2 or not generation(state[0]) or
            type(state[1]) is not bool or state[1] and state[0]==0):
            invalid()

    def rows(name, schema):
        comp=types.get(name)
        if not isinstance(comp,dict) or comp.get("fields")!=schema:
            invalid()
        values=comp.get("rows")
        if not isinstance(values,list) or len(values)>16384:
            invalid()
        found={}
        for entry in values:
            if not isinstance(entry,list) or len(entry)!=2: invalid()
            idx, row=entry
            if (type(idx) is not int or not 0<=idx<len(slots) or not slots[idx][1] or idx in found or
                not isinstance(row,dict) or row.keys()!=schema.keys()):
                invalid()
            found[idx]=row
        return found

    nodes=rows("SceneNode",{"id":"string"})
    local=rows("Transform2D",dict.fromkeys(("x","y","rotation_degrees","sx","sy"),"number"))
    parents=rows("Parent",{"slot":"integer","generation":"integer"})
    by_id={}
    for idx,row in nodes.items():
        name=identifier(row["id"])
        if name in by_id: invalid()
        by_id[name]=idx
    if set(by_id)!={n["id"] for n in scene["nodes"]}:
        fail("MR_ECS_TOPOLOGY","Snapshot must contain exactly the scene's existing IDs. Add/remove/rename using scene apply.")
    if not nodes.keys()<=local.keys() or not parents.keys()<=nodes.keys(): invalid()
    result=[]
    for n in scene["nodes"]:
        name=n["id"]; slot=by_id[name]; at=local[slot]; parent=parents.get(slot)
        if any(type(i) not in (float,int) or not -1e9<=i<=1e9 or not math.isfinite(i) for i in at.values()):
            invalid()
        parent_id=None
        if parent is not None:
            dest=parent["slot"]; gen=parent["generation"]
            if type(dest) is not int or dest not in nodes or not generation(gen) or gen!=slots[dest][0]:
                invalid()
            parent_id=nodes[dest]["id"]
        if n.get("parent")!=parent_id:
            result.append({"op":"reparent","id":name,"parent":parent_id})
        previous=n.get("local",{})
        current={"position":[at["x"],at["y"]],"rotation_degrees":at["rotation_degrees"],"scale":[at["sx"],at["sy"]]}
        defaults={"position":[0,0],"rotation_degrees":0,"scale":[1,1]}
        patch={k:v for k,v in current.items() if previous.get(k,defaults[k])!=v}
        if patch:
            result.append({"op":"set_local","id":name,"local":patch})
        if len(result)>256:
            fail("MR_OPERATIONS","ECS snapshot differs by more than 256 operations. Stage smaller edits.")
    return result
