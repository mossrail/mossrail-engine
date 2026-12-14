extends SceneTree
func flattened(t: Transform3D) -> Array:
	return [t.basis.x.x,t.basis.x.y,t.basis.x.z,0,t.basis.y.x,t.basis.y.y,t.basis.y.z,0,
		t.basis.z.x,t.basis.z.y,t.basis.z.z,0,t.origin.x,t.origin.y,t.origin.z,1]
func _initialize() -> void:
	run.call_deferred()
func run() -> void:
	var rig := Node3D.new()
	var shoulder := Node3D.new()
	var hand := Node3D.new()
	root.add_child(rig)
	rig.add_child(shoulder)
	shoulder.add_child(hand)
	var samples := []
	for txt in OS.get_cmdline_user_args():
		var t := fposmod(float(txt),2.0)
		var weight := t if t <= 1.0 else 2.0 - t
		rig.position = Vector3(lerpf(0,4,weight),0,0)
		var q := Quaternion.IDENTITY.slerp(Quaternion(Vector3.BACK,PI/2),weight)
		shoulder.transform = Transform3D(Basis(q),Vector3(0,1,0))
		hand.transform = Transform3D(Basis.from_scale(Vector3(.8 if t >= 1.0 else 1.0,1,1)),Vector3(2,0,0))
		samples.append([flattened(hand.global_transform),flattened(shoulder.global_transform),flattened(rig.global_transform)])
	print("POSES:" + JSON.stringify(samples))
	quit()
