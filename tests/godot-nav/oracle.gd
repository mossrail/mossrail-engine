extends SceneTree
class CostGrid extends AStarGrid2D:
	func _compute_cost(a: Vector2i, b: Vector2i) -> float:
		return 1414.0 if a.x != b.x and a.y != b.y else 1000.0
	func _estimate_cost(a: Vector2i, b: Vector2i) -> float:
		var d := (a-b).abs()
		return 1414.0 * mini(d.x,d.y) + 1000.0 * absi(d.x-d.y)
func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var cases = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
	var results := []
	for c in cases:
		var a := CostGrid.new()
		a.region = Rect2i(0,0,c.grid[0].length(),c.grid.size())
		a.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_NEVER if c.diagonal == "never" else AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES
		a.update()
		for y in c.grid.size():
			for x in c.grid[y].length():
				a.set_point_solid(Vector2i(x,y),c.grid[y][x]=="#")
		var begin := Vector2i(c.start[0],c.start[1])
		var end := Vector2i(c.goal[0],c.goal[1])
		var route: Array[Vector2i] = []
		if a.region.has_point(begin) and a.region.has_point(end) and not a.is_point_solid(begin) and not a.is_point_solid(end):
			route = a.get_id_path(begin,end)
		var cost := 0
		for i in range(1,route.size()):
			cost += roundi(a._compute_cost(route[i-1],route[i]))
		results.append([not route.is_empty(),cost])
	print("ORACLE:" + JSON.stringify(results))
	quit()
