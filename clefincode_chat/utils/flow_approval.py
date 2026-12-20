"""Helpers for reading and answering Frappe Flow approval pauses."""
import json


def _plain(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    for method_name in ("as_dict", "model_dump", "dict"):
        method = getattr(value, method_name, None)
        if callable(method):
            try:
                result = method()
                if isinstance(result, dict):
                    return result
            except Exception:
                pass
    try:
        data = vars(value)
        return data if isinstance(data, dict) else {}
    except (TypeError, AttributeError):
        return {}


def get_pending_flow_approval(session_or_name):
    """Return the currently pending approval batch, using Flow's durable event log.

    Flow emits approval_required with {seq, calls}; a resumed run consumes the batch.
    This mirrors Flow's transcript reducer rather than guessing from a status label.
    """
    import frappe

    session = (
        frappe.get_doc("Flow Session", session_or_name)
        if isinstance(session_or_name, str) else session_or_name
    )
    try:
        session.sync()
    except Exception:
        # Reading the durable log below may still work if a sync is unavailable.
        pass
    result = session.entries(path="active") or {}
    rows = result.get("entries", []) if isinstance(result, dict) else result
    rows = [_plain(row) for row in (rows or [])]
    rows = [row for row in rows if isinstance(row, dict)]
    rows.sort(key=lambda row: int(row.get("seq") or 0))

    pending = None
    subagent_pending = {}
    for row in rows:
        event_type = str(row.get("type") or row.get("event") or "").lower()
        subagent_id = row.get("subagent_id")
        if subagent_id:
            child_pending = subagent_pending.get(subagent_id)
            if event_type == "run_started":
                subagent_pending.pop(subagent_id, None)
            elif event_type == "approval_required":
                calls = row.get("calls") or []
                subagent_pending[subagent_id] = {
                    "approval_seq": row.get("seq"),
                    "subagent_id": subagent_id,
                    "calls": [_plain(call) for call in calls if isinstance(_plain(call), dict)],
                }
            elif event_type == "tool_result" and child_pending:
                call_id = row.get("tool_call_id")
                remaining = [call for call in child_pending["calls"] if call.get("id") != call_id]
                if remaining:
                    child_pending["calls"] = remaining
                else:
                    subagent_pending.pop(subagent_id, None)
            elif event_type == "run_ended" and row.get("reason") != "paused":
                subagent_pending.pop(subagent_id, None)
            continue

        if event_type == "run_started":
            pending = None
        elif event_type == "approval_required":
            calls = row.get("calls") or []
            pending = {
                "approval_seq": row.get("seq"),
                "calls": [_plain(call) for call in calls if isinstance(_plain(call), dict)],
            }
        elif event_type == "tool_result" and pending:
            call_id = row.get("tool_call_id")
            remaining = [call for call in pending["calls"] if call.get("id") != call_id]
            pending = ({**pending, "calls": remaining} if remaining else None)
        elif event_type == "run_ended" and row.get("reason") != "paused":
            pending = None

    # Flow's transcript answers the session's own batch first; while it runs,
    # it then answers the oldest paused sub-agent batch.
    if not pending and subagent_pending:
        pending = min(subagent_pending.values(), key=lambda item: int(item.get("approval_seq") or 0))

    if not pending or pending.get("approval_seq") is None or not pending.get("calls"):
        return None

    # Keep the original call payload for the UI and Flow's exact call IDs.
    display_calls = []
    for call in pending["calls"]:
        args = call.get("args") or call.get("arguments") or {}
        prompt = str(call.get("prompt") or "").strip()
        summary = args.get("description") if isinstance(args, dict) else None
        if not summary:
            summary = prompt.splitlines()[0] if prompt else call.get("name") or "Requested action"
        try:
            details = json.dumps(args, ensure_ascii=False, indent=2, default=str)
        except Exception:
            details = str(args)
        display_calls.append({
            "id": call.get("id"),
            "name": call.get("name") or "Requested action",
            "summary": str(summary)[:500],
            "details": details[:12000],
        })
    return [{"approval_seq": pending["approval_seq"], "calls": display_calls}]
