extends SceneTree
# The hierarchy is deliberately asymmetric: rotating the parent rotates the
# child's animated local X into world Y. The observed region uses world coords.
func _initialize() -> void:
	var parent := Node2D.new()
	parent.position = Vector2(20, 10)
	parent.rotation = PI / 2.0
	var actor := Node2D.new()
	parent.add_child(actor)
	root.add_child(parent)
	var animation := Animation.new()
	animation.length = 1
	var track := animation.add_track(Animation.TYPE_VALUE)
	animation.track_insert_key(track, 0.0, 0.0)
	animation.track_insert_key(track, 1.0, 8.0)
	var box := Rect2(Vector2(19, 13), Vector2(4, 4))
	var rows := []
	for tick in range(9):
		actor.position.x = animation.value_track_interpolate(track, tick / 8.0)
		var point := actor.global_position
		var intersects := Rect2(point,Vector2(1,1)).intersects(box)
		rows.append([point.x,point.y,intersects])
	print("ORACLE:" + JSON.stringify(rows))
	quit()
