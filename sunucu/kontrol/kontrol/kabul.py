"""Admission rules of the agent line (sunucu/KARAR.md, rules 1 to 5 and 11).

Every request to create work or to start a run passes through these functions.
They are pure: the caller reads the state and passes it in. A refusal returns
a short code that the caller records and shows on the board.
"""
MAX_SUBTASKS = 5
MAX_DEPTH = 2
MAX_ACTIVE_PER_AGENT = 1
MAX_OPEN_PRS_PER_TEAM = 2


def may_create(request, state):
    """May this request create a task or a subtask? Returns (allowed, code)."""
    if state["stopped"]:
        return False, "stopped"
    # Only the board creates work. Chat, review findings and timers never do.
    if request["source"] != "board":
        return False, "chat_never_creates"
    if request["kind"] == "task":
        return (True, "ok") if request["role"] == "owner" else (False, "owner_only")
    parent = request.get("parent")
    if request["role"] != "lead" or not parent or parent["team"] != request["team"]:
        return False, "own_task_only"
    if parent["depth"] >= MAX_DEPTH:
        return False, "too_deep"
    if parent["children"] >= MAX_SUBTASKS:
        return False, "too_many_children"
    return True, "ok"


def may_start(agent, team, state):
    """May this agent start a new run now? Returns (allowed, code)."""
    if state["stopped"]:
        return False, "stopped"
    if agent["active"] >= MAX_ACTIVE_PER_AGENT:
        return False, "agent_busy"
    if team["open_prs"] >= MAX_OPEN_PRS_PER_TEAM:
        return False, "team_pr_limit"
    return True, "ok"
