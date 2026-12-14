"""Four deterministic decision modes over a normalized video-game NPC board."""
from mossrail_document import Fault


MODES = ("hfsm", "behavior-tree", "utility", "decision-tree")
FLAGS = ("threat", "visible_target", "heard_target", "remembered_target", "need_food", "scheduled_rest")
STATES = {"flee": "survival.flee", "cover": "survival.cover",
          "chase": "engagement.chase", "search": "engagement.search",
          "rest": "routine.rest", "forage": "routine.forage",
          "patrol": "routine.patrol", "form": "engagement.form"}


def need(ok, message):
    if not ok:
        raise Fault("MR_NPC_SIM_SCHEMA", message)


def hfsm(board, previous):
    """Enter the highest enabled domain, with a carried engagement exit."""
    if board["threat"]:
        branch = "survival"
        # Distinct entry/exit thresholds avoid flip-flop near fatigue 70.
        cover_threshold = 60 if previous == STATES["cover"] else 75
        intent = "cover" if board["fatigue"] >= cover_threshold else "flee"
        reason = "active_threat"
    elif previous == STATES["rest"] and board["fatigue"] > 55 and not board["visible_target"]:
        branch, intent, reason = "routine", "rest", "finish_recovery"
    elif board["visible_target"]:
        branch, intent, reason = "engagement", "chase", "target_in_view"
    elif board["heard_target"] or board["remembered_target"] or previous == STATES["chase"]:
        branch, intent, reason = "engagement", "search", "engagement_exit_search"
    elif board["scheduled_rest"] or board["fatigue"] >= 80:
        branch, intent, reason = "routine", "rest", "routine_recovery"
    elif board["need_food"]:
        branch, intent, reason = "routine", "forage", "routine_hunger"
    else:
        branch, intent, reason = "routine", "patrol", "routine_default"
    return intent, reason, {"domain": branch, "prior_state": previous, "transition": previous != STATES[intent]}


# An ordered selector of sequences: every guard in a sequence must succeed.
# The empty final sequence is an explicit fallback.
BT = (
    (("threat", "visible_target"), "cover"),
    (("threat",), "flee"),
    (("scheduled_rest",), "rest"),
    (("visible_target",), "chase"),
    (("heard_target",), "search"),
    (("remembered_target", "need_food"), "form"),
    (("remembered_target",), "search"),
    (("need_food",), "forage"),
    ((), "patrol"),
)


def behavior(board):
    tried = []
    for guards, action in BT:
        failed = next((guard for guard in guards if not board[guard]), None)
        tried.append({"sequence": action, "failed_guard": failed})
        if failed is None:
            return action, "first_successful_sequence", {"selector": "priority", "tried": tried}
    raise AssertionError("Behavior tree is missing its fallback")


def utility(board):
    fatigue, hunger = board["fatigue"], board["hunger"]
    # None means unavailable, not a low-priority possible action.
    scores = {
        "flee": 180 - fatigue if board["threat"] else None,
        "cover": 95 + fatigue if board["threat"] else None,
        "chase": 110 - fatigue if board["visible_target"] and not board["threat"] else None,
        "search": max(5, 80 - fatigue / 2)
        if (board["heard_target"] or board["remembered_target"]) and not board["threat"] else None,
        "rest": fatigue + (60 if board["scheduled_rest"] else 0) if not board["threat"] else None,
        "forage": hunger + 20 if board["need_food"] and not board["threat"] else None,
        "patrol": 25 if not board["threat"] else None,
        "form": 85 - fatigue / 2 if board["heard_target"] and board["remembered_target"]
        and not board["visible_target"] and not board["threat"] else None,
    }
    chosen = max((intent for intent in scores if scores[intent] is not None), key=scores.__getitem__)
    return chosen, "highest_available_score", {"scores": scores, "tie_break": "declared_action_order"}


# Typed bool branch: (flag, true branch, false branch). Leaves are actions.
TREE = ("threat", ("heard_target", "form", "flee"),
        ("visible_target", "chase",
         ("heard_target", "search",
          ("need_food", "forage",
           ("scheduled_rest", "rest", ("remembered_target", "search", "patrol"))))))


def decision(board):
    branch = TREE
    path = []
    while isinstance(branch, tuple):
        test, if_yes, if_no = branch
        observed = board[test]
        path.append({"flag": test, "value": observed})
        branch = if_yes if observed else if_no
    return branch, "boolean_leaf", {"path": path}


def choose(board, previous, policy):
    """Return one typed NPC intent and diagnostic details, without executing it."""
    need(type(board) is dict and all(type(board.get(flag)) is bool for flag in FLAGS)
         and all(type(board.get(key)) in (int, float) and 0 <= board[key] <= 100
                 for key in ("hunger", "fatigue")), "Expected a normalized NPC decision board.")
    need(previous is None or type(previous) is str and previous in STATES.values(),
         "Expected a valid previous NPC state.")
    need(type(policy) is dict and policy.keys() == {"mode"} and policy["mode"] in MODES,
         "Choose exactly one supported NPC decision mode.")
    mode = policy["mode"]
    if mode == "hfsm":
        intent, reason, debug = hfsm(board, previous)
    else:
        intent, reason, debug = {"behavior-tree": behavior, "utility": utility, "decision-tree": decision}[mode](board)
    return {"state": STATES[intent], "mode": mode, "intent": intent, "reason": reason, "debug": debug}
