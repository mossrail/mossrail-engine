"""Timing and resource measures for validated §73 metric event streams."""


def summarize(events):
    """Summarize known task durations and measured build/runtime resources."""
    markers = {}
    build_total = None
    runtime_frames = runtime_duration = 0
    peak_memory = executable_size = None
    for event in events:
        kind = event["kind"]
        if kind in {"task_started", "first_playable", "implementation_completed"}:
            times = markers.setdefault(event["task"], {})
            at = event["at_ms"]
            times[kind] = min(times.get(kind, at), at)
        elif kind in {"build", "runtime"}:
            memory = event["memory_bytes"]
            peak_memory = memory if peak_memory is None else max(peak_memory, memory)
            if kind == "build":
                size = event["executable_bytes"]
                executable_size = size if executable_size is None else max(executable_size, size)
                build_total = (0 if build_total is None else build_total) + event["duration_ms"]
            else:
                runtime_frames += event["frames"]
                runtime_duration += event["duration_ms"]

    def duration(end):
        known = [times[end] - times["task_started"] for times in markers.values()
                 if end in times and "task_started" in times]
        return sum(known) if known else None

    return {
        "time_to_first_game_ms": duration("first_playable"),
        "implementation_time_ms": duration("implementation_completed"),
        "build_time_ms": build_total,
        "runtime_fps_milli": runtime_frames * 1_000_000 // runtime_duration if runtime_duration else None,
        "peak_memory_bytes": peak_memory,
        "executable_size_bytes": executable_size,
    }
