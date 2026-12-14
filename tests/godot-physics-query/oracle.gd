extends SceneTree

func _initialize() -> void:
	call_deferred("_execute")

func vec(row: Array) -> Vector2:
	return Vector2(float(row[0]), float(row[1]))

func coordinates(v: Vector2) -> Array:
	return [v.x, v.y]

func _execute() -> void:
	var fixture: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	var map := Node2D.new()
	root.add_child(map)
	var objects := {}
	for item: Dictionary in fixture.colliders:
		var obj: CollisionObject2D
		if item.get("area", false):
			obj = Area2D.new()
		else:
			obj = StaticBody2D.new()
		var rect: Array = item.box
		obj.collision_layer = int(item.get("layer", 1))
		obj.collision_mask = int(item.get("mask", 1))
		obj.position = vec(rect) + Vector2(rect[2], rect[3]) / 2.0
		obj.set_meta("fixture_id", int(item.id))
		var shape := RectangleShape2D.new()
		shape.size = Vector2(rect[2], rect[3])
		var child := CollisionShape2D.new()
		child.shape = shape
		obj.add_child(child)
		map.add_child(obj)
		objects[int(item.id)] = obj.get_rid()
	# Physics servers must register those fixture objects before queries.
	await physics_frame
	await physics_frame
	var space: PhysicsDirectSpaceState2D = map.get_world_2d().direct_space_state
	var result: Array = []
	for q: Dictionary in fixture.queries:
		var mask: int = int(q.get("mask", 4294967295))
		var excluded: Array[RID] = []
		for id in q.get("exclude", []):
			excluded.append(objects[int(id)])
		if q.type == "raycast":
			var query := PhysicsRayQueryParameters2D.create(vec(q.from), vec(q.to), mask, excluded)
			query.collide_with_bodies = q.get("bodies", true)
			query.collide_with_areas = q.get("areas", false)
			query.hit_from_inside = q.get("hit_from_inside", false)
			var ray := space.intersect_ray(query)
			if ray.is_empty():
				result.append(null)
			else:
				var obj: CollisionObject2D = ray.collider
				result.append({"id": obj.get_meta("fixture_id"), "point": coordinates(ray.position), "normal": coordinates(ray.normal), "area": obj is Area2D})
		else:
			var rect: Array = q.box
			var shape := RectangleShape2D.new()
			shape.size = Vector2(rect[2], rect[3])
			var query := PhysicsShapeQueryParameters2D.new()
			query.shape = shape
			query.transform = Transform2D(0.0, vec(rect) + shape.size / 2.0)
			query.collision_mask = mask
			query.exclude = excluded
			query.collide_with_bodies = q.get("bodies", true)
			query.collide_with_areas = q.get("areas", false)
			var ids: Array[int] = []
			for p: Dictionary in space.intersect_shape(query, 64):
				ids.append(p.collider.get_meta("fixture_id"))
			ids.sort()
			result.append(ids)
	print(JSON.stringify({"results":result}))
	quit()
