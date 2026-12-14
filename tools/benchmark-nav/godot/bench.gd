extends SceneTree

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 1:
		quit(2)
		return
	var scenarios = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
	var results := []
	for scenario in scenarios:
		var rows: Array = scenario["grid"]
		var grid := AStarGrid2D.new()
		grid.region = Rect2i(0, 0, rows[0].length(), rows.size())
		grid.default_compute_heuristic = AStarGrid2D.HEURISTIC_MANHATTAN
		grid.default_estimate_heuristic = AStarGrid2D.HEURISTIC_MANHATTAN
		grid.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_NEVER
		grid.jumping_enabled = false
		grid.update()
		for y in rows.size():
			var row: String = rows[y]
			for x in row.length():
				if row[x] == "#":
					grid.set_point_solid(Vector2i(x,y))
		var starts: Array[Vector2i] = []
		var goals: Array[Vector2i] = []
		for q in scenario["queries"]:
			starts.append(Vector2i(q[0],q[1]))
			goals.append(Vector2i(q[2],q[3]))
		var times := []
		var found := PackedByteArray()
		var costs := PackedInt32Array()
		found.resize(starts.size())
		costs.resize(starts.size())
		var keys := []
		for round_index in 7:
			var start := Time.get_ticks_usec()
			for i in starts.size():
				var path := grid.get_id_path(starts[i],goals[i])
				found[i] = int(not path.is_empty())
				costs[i] = maxi(0, path.size() - 1) * 1000
			var elapsed := Time.get_ticks_usec() - start
			if round_index > 1:
				times.append(elapsed * 1000)
			var current := []
			for i in starts.size():
				current.append([found[i] == 1, costs[i]])
			if round_index == 0:
				keys = current
			elif current != keys:
				quit(3)
				return
		results.append({"id":scenario["id"], "keys":keys, "times_ns":times})
	print("BENCH:" + JSON.stringify(results))
	quit()
