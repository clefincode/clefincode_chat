import html
import re
from datetime import timedelta

import frappe
from frappe.utils import cint, get_datetime, now_datetime

SETTINGS = "ClefinCode Chat Settings"
CHANNEL = "ClefinCode Chat Channel"
PROFILE = "ClefinCode Chat Profile"
AGENT = "ClefinCode AI Agent Profile"
MESSAGE = "ClefinCode Chat Message"
REPLY = "ClefinCode Chat Support AI Reply"


def _support_role():
    role = frappe.db.get_single_value(SETTINGS, "role")
    if not role:
        frappe.throw("Set the support role in ClefinCode Chat Settings first.")
    if role not in frappe.get_roles() and "System Manager" not in frappe.get_roles():
        frappe.throw("You are not authorized to manage the AI Support Assistant.", exc=frappe.PermissionError)
    return role


def _channel_for_support(channel):
    _support_role()
    doc = frappe.get_doc(CHANNEL, channel)
    if doc.type != "Guest":
        frappe.throw("The AI Support Assistant is available only for Guest channels.")
    if doc.chat_status == "Closed":
        frappe.throw("This support channel is closed.")
    return doc


def _is_eligible_bot(bot):
    """The selector eligibility rule is exactly Is AI Bot = enabled."""
    return bool(bot and cint(bot.get("is_ai_bot")))


def _is_configured_support_bot(bot):
    """Accept either a Flow Agent-backed bot or a provider AI Response bot."""
    if not _is_eligible_bot(bot):
        return False
    flow_agent = (bot.get("flow_agent") or "").strip()
    if flow_agent:
        return bool(
            frappe.db.exists("Flow Agent", flow_agent)
            and cint(frappe.db.get_value("Flow Agent", flow_agent, "enabled"))
        )
    agent_profile = bot.get("ai_agent_profile")
    if not agent_profile or not frappe.db.exists(AGENT, agent_profile):
        return False
    purpose = frappe.db.get_value(AGENT, agent_profile, "agent_purpose")
    return purpose in (None, "", "AI Response")


def _validate_flow_execution_user(user, flow_agent_name):
    """Ensure Flow runs as a real support staff account, never as Guest/Admin."""
    user = (user or "").strip()
    if not user or user in ("Guest", "Administrator"):
        frappe.throw(
            "Choose a support System User to execute this Flow Agent. Guest and Administrator cannot be used.",
            exc=frappe.PermissionError,
        )
    info = frappe.db.get_value("User", user, ["enabled", "user_type"], as_dict=True)
    if not info or not cint(info.enabled) or info.user_type != "System User":
        frappe.throw("The Flow Agent execution user must be an enabled System User.", exc=frappe.PermissionError)
    previous_user = frappe.session.user
    try:
        frappe.set_user(user)
        if not frappe.db.get_value("Flow Agent", flow_agent_name, "enabled"):
            frappe.throw(f"Flow Agent '{flow_agent_name}' is disabled.")
        frappe.has_permission("Flow Agent", "read", flow_agent_name, throw=True)
        model_name = frappe.db.get_value("Flow Agent", flow_agent_name, "model")
        if model_name:
            frappe.has_permission("Flow Model", "read", model_name, throw=True)
    finally:
        frappe.set_user(previous_user)
    return user


def _flow_execution_user(channel, bot):
    """Resolve the configured support identity for a Flow-backed support bot.

    When the channel uses the global Default Support AI Bot, the matching
    Default Support Flow Execution User in ClefinCode Chat Settings is
    authoritative. This intentionally takes precedence over the channel's
    cached execution user and the Chat Profile owner, which may be Guest or
    Administrator.

    For a bot selected specifically on a channel (not the global default),
    preserve the existing per-channel execution-user behavior.
    """
    bot_profile = bot.get("name") or getattr(bot, "name", None)
    flow_agent_name = (bot.get("flow_agent") or "").strip()
    default_bot = frappe.db.get_single_value(SETTINGS, "default_support_ai_bot")

    if bot_profile and bot_profile == default_bot:
        user = (
            frappe.db.get_single_value(
                SETTINGS, "default_support_ai_execution_user"
            ) or ""
        ).strip()
        if not user:
            frappe.throw(
                "Set Default Support Flow Execution User in ClefinCode Chat Settings "
                "for the configured Default Support AI Bot.",
                exc=frappe.PermissionError,
            )
    else:
        user = channel.get("support_ai_execution_user") or bot.get("owner")

    return _validate_flow_execution_user(user, flow_agent_name)


def _eligible_support_ai_bots():
    return frappe.get_all(
        PROFILE,
        filters={"is_ai_bot": 1, "is_deleted": 0},
        fields=["name", "full_name", "is_ai_bot", "ai_agent_profile", "flow_agent"],
        order_by="full_name asc, name asc",
        limit_page_length=0,
    )

def _bot_options():
    """Options for Guest Info; deliberately uses the same list as Settings."""
    return [
        {"name": bot.name, "full_name": bot.full_name, "ai_agent_profile": bot.ai_agent_profile, "flow_agent": bot.flow_agent}
        for bot in _eligible_support_ai_bots()
    ]


@frappe.whitelist()
def search_support_ai_bots(doctype=None, txt=None, searchfield=None, start=0, page_len=20, filters=None):
    """Frappe Link-field query for Default Support AI Bot in Chat Settings."""
    txt = (txt or "").strip().lower()
    start = cint(start)
    page_len = cint(page_len) or 20
    matches = []
    for bot in _eligible_support_ai_bots():
        name = bot.name or ""
        label = bot.full_name or name
        if txt and txt not in name.lower() and txt not in label.lower():
            continue
        matches.append([name, label])
    return matches[start:start + page_len]


def _resolve_channel_bot(doc, persist=True):
    """Resolve the channel bot and persist the global default execution user.

    Existing Guest channels are also repaired lazily: when they use the global
    default bot, the configured Default Support Flow Execution User is copied
    into the channel's hidden execution-user field if that field is available.
    Runtime execution still reads the Settings value as the source of truth.
    """
    default_bot = frappe.db.get_single_value(SETTINGS, "default_support_ai_bot")
    bot_profile = doc.get("support_ai_bot") or default_bot

    if bot_profile and persist:
        if not doc.get("support_ai_bot"):
            doc.db_set("support_ai_bot", bot_profile, update_modified=False)

        if bot_profile == default_bot and frappe.db.has_column(CHANNEL, "support_ai_execution_user"):
            default_execution_user = frappe.db.get_single_value(
                SETTINGS, "default_support_ai_execution_user"
            )
            if default_execution_user and doc.get("support_ai_execution_user") != default_execution_user:
                doc.db_set(
                    "support_ai_execution_user",
                    default_execution_user,
                    update_modified=False,
                )

    return bot_profile


@frappe.whitelist()
def get_support_ai_state(channel):
    doc = _channel_for_support(channel)
    bot_profile = _resolve_channel_bot(doc)
    pending = frappe.get_all(
        REPLY,
        filters={"chat_channel": channel, "status": "Pending"},
        fields=["name", "source_message", "bot_profile", "response", "creation", "auto_send_at", "auto_send_paused", "auto_send_remaining_seconds"],
        order_by="creation desc",
        limit_page_length=1,
    )

    remaining_seconds = None
    is_paused = False
    if pending:
        # auto_send_at is authoritative and can be shifted when support pauses.
        is_paused = bool(cint(pending[0].get("auto_send_paused")))
        if is_paused:
            remaining_seconds = max(0.0, float(pending[0].get("auto_send_remaining_seconds") or 0))
        else:
            deadline = pending[0].get("auto_send_at")
            if deadline:
                remaining_seconds = max(0.0, (get_datetime(deadline) - now_datetime()).total_seconds())
            else:
                # Backward compatibility for pending records created before V5.
                created_at = get_datetime(pending[0].creation)
                remaining_seconds = max(0.0, 4.0 - (now_datetime() - created_at).total_seconds())
            if remaining_seconds <= 0:
                auto_approve_support_ai_reply(pending[0].name)
                pending = frappe.get_all(
                    REPLY,
                    filters={"chat_channel": channel, "status": "Pending"},
                    fields=["name", "source_message", "bot_profile", "response", "creation", "auto_send_at", "auto_send_paused", "auto_send_remaining_seconds"],
                    order_by="creation desc",
                    limit_page_length=1,
                )
                if pending:
                    is_paused = bool(cint(pending[0].get("auto_send_paused")))
                    remaining_seconds = max(0.0, float(pending[0].get("auto_send_remaining_seconds") or 0)) if is_paused else 0.0
                else:
                    remaining_seconds = None

    bot_profile_name = frappe.db.get_value(PROFILE, bot_profile, "full_name") if bot_profile else None
    return {
        "enabled": cint(doc.get("support_ai_enabled", 1)),
        "bot_profile": bot_profile,
        "bot_profile_name": bot_profile_name or bot_profile,
        "bots": _bot_options(),
        "pending": pending[0] if pending else None,
        "remaining_seconds": remaining_seconds,
        "paused": is_paused,
    }


@frappe.whitelist()
def save_support_ai_settings(channel, enabled, bot_profile=None):
    doc = _channel_for_support(channel)
    enabled = cint(enabled)
    execution_user = None
    if enabled and not bot_profile:
        frappe.throw("Select an AI bot before enabling the assistant.")
    if bot_profile:
        bot = frappe.db.get_value(
            PROFILE, bot_profile,
            ["name", "owner", "is_ai_bot", "ai_agent_profile", "flow_agent"], as_dict=True,
        )
        if not _is_configured_support_bot(bot):
            frappe.throw(
                "Select an enabled AI Bot profile with either a valid Flow Agent or an AI Response Agent Profile."
            )
        if bot.flow_agent:
            default_bot = frappe.db.get_single_value(SETTINGS, "default_support_ai_bot")
            if bot_profile == default_bot:
                # The global default bot must use the execution identity
                # explicitly configured in ClefinCode Chat Settings.
                execution_user = _flow_execution_user(doc, bot)
            else:
                # Channel-specific bot selections continue to run as the
                # support staff member who saved the channel configuration.
                execution_user = _validate_flow_execution_user(
                    frappe.session.user, bot.flow_agent
                )
    doc.db_set("support_ai_enabled", enabled, update_modified=True)
    doc.db_set("support_ai_bot", bot_profile or None, update_modified=True)
    if frappe.db.has_column(CHANNEL, "support_ai_execution_user"):
        doc.db_set("support_ai_execution_user", execution_user, update_modified=True)
    return {"enabled": enabled, "bot_profile": bot_profile, "execution_user": execution_user}


def queue_guest_message(channel_name, message_name):
    """Queue an AI draft only for a new Guest message in an enabled Guest channel."""
    channel = frappe.get_doc(CHANNEL, channel_name)
    if channel.type != "Guest" or not cint(channel.get("support_ai_enabled", 1)):
        return
    bot_profile = _resolve_channel_bot(channel)
    if not bot_profile:
        frappe.log_error(
            f"No AI bot is assigned to Guest channel {channel_name} and no Default Support AI Bot is configured.",
            "AI Support Assistant is not configured",
        )
        return
    if not channel.get("support_ai_bot"):
        channel.db_set("support_ai_bot", bot_profile, update_modified=False)
    if frappe.db.exists(REPLY, {"source_message": message_name}):
        return
    bot = frappe.get_doc(PROFILE, bot_profile)
    flow_agent_name = (getattr(bot, "flow_agent", None) or "").strip()
    if flow_agent_name:
        execution_user = _flow_execution_user(channel, bot)
        previous_user = frappe.session.user
        try:
            # Frappe records the current user on the queued job. Flow must run
            # as the delegated support System User, not the website Guest.
            frappe.set_user(execution_user)
            frappe.enqueue(
                "clefincode_chat.api.api_1_4_1.support_ai.generate_support_ai_draft",
                queue="short", enqueue_after_commit=True,
                channel_name=channel_name, message_name=message_name,
                execution_user=execution_user,
            )
        finally:
            frappe.set_user(previous_user)
    else:
        frappe.enqueue(
            "clefincode_chat.api.api_1_4_1.support_ai.generate_support_ai_draft",
            queue="short", enqueue_after_commit=True,
            channel_name=channel_name, message_name=message_name,
        )


def _plain_text(value):
    from bs4 import BeautifulSoup
    return re.sub(r"\s+", " ", BeautifulSoup(value or "", "html.parser").get_text(" ", strip=True)).strip()


def generate_support_ai_draft(channel_name, message_name, execution_user=None):
    """Generate a private proposal; never expose it to the guest before approval."""
    try:
        channel = frappe.get_doc(CHANNEL, channel_name)
        bot_profile = _resolve_channel_bot(channel)
        if channel.type != "Guest" or not cint(channel.get("support_ai_enabled", 1)) or not bot_profile:
            return
        if frappe.db.exists(REPLY, {"source_message": message_name}):
            return
        source = frappe.get_doc(MESSAGE, message_name)
        guest_profile = frappe.db.get_value(PROFILE, channel.chat_profile, "is_guest") if channel.chat_profile else 0
        if source.chat_channel != channel_name or not cint(guest_profile) or cint(source.is_deleted):
            return
        bot = frappe.get_doc(PROFILE, bot_profile)
        if not _is_configured_support_bot(bot):
            frappe.log_error(
                f"AI bot profile {bot.name} must have Is AI Bot enabled and either a valid Flow Agent or AI Response Agent Profile.",
                "AI Support Assistant bot configuration is incomplete",
            )
            return
        rows = frappe.get_all(
            MESSAGE,
            filters={"chat_channel": channel_name, "is_deleted": 0, "only_receive_by": ["is", "not set"]},
            fields=["sender", "content", "send_date"],
            order_by="creation desc", limit_page_length=15,
        )
        rows.reverse()
        transcript = []
        for row in rows:
            label = "Guest" if row.sender == "Guest" else (row.sender or "Support")
            text = _plain_text(row.content)
            if text:
                transcript.append(f"{label}: {text}")
        prompt = (
            "Draft the next concise, helpful customer-support response for this guest. "
            "Use the conversation context, do not claim actions have been completed unless confirmed, "
            "and ask a focused clarification when necessary. Return only the message to send.\n\n"
            + "Conversation:\n" + "\n".join(transcript)
        )
        flow_agent_name = (getattr(bot, "flow_agent", None) or "").strip()
        if flow_agent_name:
            configured_execution_user = _flow_execution_user(channel, bot)
            queued_execution_user = (execution_user or "").strip()
            if queued_execution_user and queued_execution_user != configured_execution_user:
                frappe.throw(
                    "The queued Flow support job does not match the currently configured "
                    "support execution user. Send a new guest message to retry.",
                    exc=frappe.PermissionError,
                )
            execution_user = configured_execution_user
            if frappe.session.user != execution_user:
                frappe.throw(
                    "The queued Flow support job is not running as its configured support user. Re-save the AI Support settings.",
                    exc=frappe.PermissionError,
                )
            from clefincode_chat.api.api_1_4_1.ai_agent import call_flow_agent
            flow_result = call_flow_agent(
                flow_agent_name,
                prompt,
                title=f"Website Support - {channel_name} - {bot.name}",
                source="Manual",
                execution_user=execution_user,
                conversation_scope=["guest-support", channel_name, bot.name],
                approval_mode="Auto-approve",
            )
            answer = flow_result.get("response") if isinstance(flow_result, dict) else flow_result
        else:
            if not bot.ai_agent_profile:
                frappe.throw("The selected AI Bot has neither a Flow Agent nor an AI Agent Profile.")
            agent = frappe.get_doc(AGENT, bot.ai_agent_profile)
            from clefincode_chat.api.api_1_4_1.ai_agent import call_ai_service
            answer = call_ai_service(
                profile_key=agent.name,
                profile_doctype=AGENT,
                prompt=prompt,
                system_prompt=(getattr(bot, "instruction", None) or getattr(agent, "summary_prompt", None) or "You are a professional customer support assistant."),
                use_responses_endpoint=False,
            )
            if isinstance(answer, dict):
                answer = answer.get("output_text") or answer.get("text") or str(answer)
        answer = str(answer or "").strip()
        if not answer:
            return
        channel.reload()
        if not cint(channel.get("support_ai_enabled", 1)) or _resolve_channel_bot(channel, persist=False) != bot.name:
            return
        reply = frappe.get_doc({
            "doctype": REPLY, "chat_channel": channel_name,
            "source_message": message_name, "bot_profile": bot.name,
            "response": answer, "status": "Pending",
            "auto_send_at": now_datetime() + timedelta(seconds=4),
            "auto_send_paused": 0,
            "auto_send_remaining_seconds": 0,
        }).insert(ignore_permissions=True)
        frappe.db.commit()
        # The pending card is visible to support immediately. If no decision
        # arrives within four seconds, the delayed job sends the same reply.
        frappe.enqueue_in(
            timedelta(seconds=4),
            "clefincode_chat.api.api_1_4_1.support_ai.auto_approve_support_ai_reply",
            queue="short",
            reply_name=reply.name,
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), "AI Support Assistant generation failed")


def _publish_reply(reply_name, decision_by=None, require_auto_due=False):
    reply = frappe.get_doc(REPLY, reply_name)
    if reply.status != "Pending":
        return {"sent": False, "status": reply.status}
    channel = frappe.get_doc(CHANNEL, reply.chat_channel)
    if channel.type != "Guest" or not cint(channel.get("support_ai_enabled", 1)) or channel.support_ai_bot != reply.bot_profile:
        reply.db_set("status", "Cancelled")
        return {"sent": False, "status": "Cancelled"}
    current = frappe.db.sql(
        f"select status, auto_send_paused, auto_send_at from `tab{REPLY}` where name=%s for update",
        (reply_name,), as_dict=True,
    )
    if not current or current[0].status != "Pending":
        return {"sent": False, "status": current[0].status if current else "Missing"}
    if require_auto_due:
        if cint(current[0].auto_send_paused):
            return {"sent": False, "status": "Pending", "paused": True}
        deadline = current[0].auto_send_at
        if deadline and get_datetime(deadline) > now_datetime():
            return {"sent": False, "status": "Pending", "not_due": True}
    frappe.db.set_value(REPLY, reply_name, "status", "Sending", update_modified=True)
    frappe.db.commit()
    bot = frappe.get_doc(PROFILE, reply.bot_profile)
    from clefincode_chat.api.api_1_4_1.api import send
    try:
        result = send(content=reply.response, user=bot.full_name or bot.name, room=reply.chat_channel, email=bot.name)
    except Exception:
        frappe.db.set_value(REPLY, reply_name, "status", "Failed", update_modified=True)
        raise
    message_name = None
    try:
        message_name = result.get("results", [{}])[0].get("new_message_name")
    except Exception:
        pass
    if not message_name:
        frappe.db.set_value(REPLY, reply_name, "status", "Failed", update_modified=True)
        frappe.throw("The AI response could not be sent to the guest.")
    reply.db_set({
        "status": "Approved", "decision_by": decision_by,
        "decision_at": now_datetime(), "sent_message": message_name,
    }, update_modified=True)
    return {"sent": True, "status": "Approved", "message_name": message_name}


def auto_approve_support_ai_reply(reply_name):
    """Send only when the persisted deadline has expired and is not paused."""
    try:
        _publish_reply(reply_name, decision_by=None, require_auto_due=True)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "AI Support Assistant auto-approval failed")


@frappe.whitelist()
def set_support_ai_reply_pause(reply_name, paused):
    """Pause or resume the automatic-send countdown for a pending AI reply."""
    _support_role()
    reply = frappe.get_doc(REPLY, reply_name)
    _channel_for_support(reply.chat_channel)
    paused = cint(paused)
    rows = frappe.db.sql(
        f"select status, auto_send_paused, auto_send_at, auto_send_remaining_seconds from `tab{REPLY}` where name=%s for update",
        (reply_name,), as_dict=True,
    )
    if not rows or rows[0].status != "Pending":
        frappe.db.commit()
        return {"status": rows[0].status if rows else "Missing", "paused": False}
    row = rows[0]
    now = now_datetime()
    if paused and not cint(row.auto_send_paused):
        deadline = get_datetime(row.auto_send_at) if row.auto_send_at else get_datetime(reply.creation) + timedelta(seconds=4)
        remaining = max(0.0, (deadline - now).total_seconds())
        if remaining <= 0:
            frappe.db.commit()
            auto_approve_support_ai_reply(reply_name)
            return {"status": frappe.db.get_value(REPLY, reply_name, "status"), "paused": False}
        frappe.db.set_value(REPLY, reply_name, {
            "auto_send_paused": 1,
            "auto_send_remaining_seconds": remaining,
        }, update_modified=True)
        frappe.db.commit()
        return {"status": "Pending", "paused": True, "remaining_seconds": remaining}
    if not paused and cint(row.auto_send_paused):
        remaining = max(0.0, float(row.auto_send_remaining_seconds or 0))
        deadline = now + timedelta(seconds=remaining)
        frappe.db.set_value(REPLY, reply_name, {
            "auto_send_paused": 0,
            "auto_send_remaining_seconds": 0,
            "auto_send_at": deadline,
        }, update_modified=True)
        frappe.db.commit()
        frappe.enqueue_in(
            timedelta(seconds=remaining),
            "clefincode_chat.api.api_1_4_1.support_ai.auto_approve_support_ai_reply",
            queue="short", reply_name=reply_name,
        )
        return {"status": "Pending", "paused": False, "remaining_seconds": remaining}
    frappe.db.commit()
    return {"status": "Pending", "paused": bool(cint(row.auto_send_paused)), "remaining_seconds": row.auto_send_remaining_seconds}


@frappe.whitelist()
def decide_support_ai_reply(reply_name, decision):
    _support_role()
    reply = frappe.get_doc(REPLY, reply_name)
    _channel_for_support(reply.chat_channel)
    decision = (decision or "").strip().lower()
    if reply.status != "Pending":
        return {"status": reply.status, "sent": False}
    if decision == "approve":
        return _publish_reply(reply_name, decision_by=frappe.session.user)
    if decision == "cancel":
        current = frappe.db.sql(
            f"select status from `tab{REPLY}` where name=%s for update",
            (reply_name,), as_dict=True,
        )
        if not current or current[0].status != "Pending":
            return {"status": current[0].status if current else "Missing", "sent": False}
        reply.db_set({"status": "Cancelled", "decision_by": frappe.session.user, "decision_at": now_datetime()}, update_modified=True)
        frappe.db.commit()
        return {"status": "Cancelled", "sent": False}
    frappe.throw("Decision must be approve or cancel.")
