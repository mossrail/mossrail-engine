"""Bounded tile/fact state-space model for the level QA gate."""
from collections import deque

from mossrail_document import encode, sha
from mossrail_level_check import fields, free, point, require, rule_id

STATE_LIMIT = 16384
MOVES = ((1, 0), (0, -1), (-1, 0), (0, 1))


def compile_model(grid, start, goal, rules):
    fields(rules, ('facts', 'goal_requires', 'doors', 'actions'), ('initial',))
    values = rules['facts']
    require(type(values) is list and len(values) <= 12, 'Use up to 12 mission facts.')
    names = [rule_id(v) for v in values]
    require(len(set(names)) == len(names), 'Duplicate mission fact.')
    bits = {name: 1 << index for index, name in enumerate(names)}

    def mask(wanted):
        require(type(wanted) is list and len(wanted) <= len(names), 'Expected a list of mission facts.')
        valid = [rule_id(name) for name in wanted]
        require(len(set(valid)) == len(valid) and all(name in bits for name in valid),
                'Unknown or duplicate mission fact.')
        return sum(bits[name] for name in valid)

    doors, actions = rules['doors'], rules['actions']
    require(type(doors) is list and len(doors) <= 24, 'Use up to 24 mission door cells.')
    require(type(actions) is list and len(actions) <= 16, 'Use up to 16 mission actions.')
    door_map = {}
    for door in doors:
        fields(door, ('at', 'requires'))
        cell = tuple(point(door['at'], 'door.at'))
        requirement = mask(door['requires'])
        require(free(grid, cell) and cell not in door_map and requirement != 0,
                'Doors require an open distinct tile and at least one known fact.')
        door_map[cell] = requirement
    by_cell = {}
    ids = set()
    for index, action in enumerate(actions):
        fields(action, ('id', 'at', 'requires'), ('grant', 'consume'))
        label = rule_id(action['id'])
        cell = tuple(point(action['at'], f'{label}.at'))
        requirement, grant, consume = (mask(action.get(key, [])) for key in ('requires', 'grant', 'consume'))
        require(label not in ids and free(grid, cell) and cell not in door_map,
                'Actions require a free non-door tile and a unique ID.')
        require((consume & requirement) == consume and consume & grant == 0 and grant | consume,
                'Each action must change facts; consumed facts must also be required and cannot be granted.')
        ids.add(label)
        by_cell.setdefault(cell, []).append((label, 1 << index, requirement, grant, consume))
    initial = mask(rules.get('initial', []))
    require(free(grid, start) and free(grid, goal), 'Mission model needs open spawn and goal cells.')
    require(door_map.get(tuple(start), 0) & initial == door_map.get(tuple(start), 0),
            'Spawn is inside an initially closed door.')
    return names, initial, mask(rules['goal_requires']), door_map, by_cell


def explore(grid, start, goal, rules, state_limit=STATE_LIMIT):
    names, initial_flags, required, door_map, by_cell = compile_model(grid, start, goal, rules)
    start_state = (*start, initial_flags, 0)
    initial = {start_state: None}
    backward = {}
    queue = deque([start_state])
    terminal = []
    goal = tuple(goal)

    def searchable(state):
        x, y, flags, spent = state
        for dx, dy in MOVES:
            cell = (x + dx, y + dy)
            need = door_map.get(cell, 0)
            if free(grid, cell) and flags & need == need:
                yield (*cell, flags, spent), None
        for name, bit, need, grant, consume in by_cell.get((x, y), ()):
            if not (spent & bit) and (flags & need) == need:
                yield (x, y, (flags & ~consume) | grant, spent | bit), name

    while queue:
        state = queue.popleft()
        if state[:2] == goal and state[2] & required == required:
            terminal.append(state)
            continue  # gameplay ends when it satisfies the objective; don't invent post-win failures
        for following, action in searchable(state):
            if following not in initial:
                if len(initial) >= state_limit:
                    return {'status': 'inconclusive', 'states': len(initial), 'state_limit': state_limit}
                initial[following] = (state, action)
                queue.append(following)
            backward.setdefault(following, []).append(state)

    def fact_list(mask):
        return [name for index, name in enumerate(names) if mask & (1 << index)]

    def witness(to):
        current = to
        trace = []
        while initial[current] is not None:
            previous, action = initial[current]
            record = {'cell': list(current[:2])}
            if action is not None:
                record.update(action=action, facts=fact_list(current[2]))
            trace.append(record)
            current = previous
        trace.reverse()
        result = {'start': list(start), 'end': list(to[:2]), 'facts': fact_list(to[2]),
                  'steps': len(trace), 'trace_sha256': sha(encode(trace))}
        if len(trace) <= 48:
            result['trace'] = trace
        else:
            result.update(head=trace[:24], tail=trace[-24:], omitted=len(trace)-48)
        return result

    def blockers(states):
        reach = {s[:2] for s in states}
        available = 0
        for s in states:
            available |= s[2]
        return {'goal_tile_reachable': goal in reach,
                'goal_facts_never_available': fact_list(required & ~available),
                'door_cells_never_entered': [list(cell) for cell in sorted(door_map) if cell not in reach]}

    report = {'states': len(initial), 'state_limit': state_limit, 'winning_states': len(terminal)}
    if not terminal:
        return {**report, 'status': 'impossible', 'blockers': blockers(initial)}

    # Mark each reachable state that still has a route to any terminal win.
    can_win = set(terminal)
    queue = deque(terminal)
    while queue:
        for previous in backward.get(queue.popleft(), ()):
            if previous not in can_win:
                can_win.add(previous)
                queue.append(previous)
    report['winnable'] = witness(terminal[0])
    report['losing_states'] = len(initial) - len(can_win)
    for state in initial:  # BFS insertion order gives the shortest deterministic witness
        if state not in can_win:
            report.update(status='softlock', softlock=witness(state))
            break
    else:
        report['status'] = 'solvable'
    return report
