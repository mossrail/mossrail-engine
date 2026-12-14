"""Aggregate usage and reported cost from already validated metrics events."""


def summarize(events):
    """Aggregate known counts without pricing estimates or currency conversion.

    Token totals are unknown until at least one token observation is supplied.
    Currency totals contain only explicitly reported integer micro-unit costs.
    Counts represent events emitted by the instrumented tasks, not inferred
    activity. The caller validates the event stream and terminal uniqueness.
    """
    result = {
        "tokens_input": None,
        "tokens_output": None,
        "tokens_total": None,
        "api_calls": 0,
        "api_errors": 0,
        "correction_attempts": 0,
        "human_interventions": 0,
        "tasks_succeeded": 0,
        "tasks_failed": 0,
    }
    token_input = token_output = 0
    seen_tokens = False
    costs = {}
    for event in events:
        kind = event["kind"]
        if kind == "tokens":
            seen_tokens = True
            token_input += event["input"]
            token_output += event["output"]
        elif kind == "api_call":
            result["api_calls"] += 1
            if not event["ok"]:
                result["api_errors"] += 1
        elif kind == "correction":
            result["correction_attempts"] += 1
        elif kind == "human_intervention":
            result["human_interventions"] += 1
        elif kind == "task_finished":
            key = "tasks_succeeded" if event["success"] else "tasks_failed"
            result[key] += 1
        elif kind == "cost":
            currency = event["currency"]
            costs[currency] = costs.get(currency, 0) + event["amount_micros"]
    if seen_tokens:
        result.update(tokens_input=token_input, tokens_output=token_output,
                      tokens_total=token_input + token_output)
    result["costs_micros_by_currency"] = dict(sorted(costs.items()))
    return result
