"""Authorization boundary for the anonymous website chat API."""
import hmac

from packaging.version import parse

import frappe


def deny():
    frappe.throw("Not permitted", frappe.PermissionError)


def require_guest_room(room, token):
    """A room identifier alone is never a credential."""
    if frappe.session.user != "Guest" or not isinstance(room, str) or not room or not isinstance(token, str) or not token:
        deny()
    channel = frappe.db.get_value(
        "ClefinCode Chat Channel", {"name": room, "type": "Guest", "is_parent": 1},
        ["name", "chat_profile"], as_dict=True,
    )
    if not channel or not channel.chat_profile:
        deny()
    profile = frappe.db.get_value(
        "ClefinCode Chat Profile", {"name": channel.chat_profile, "is_guest": 1, "is_deleted": 0},
        ["token"], as_dict=True,
    )
    if not profile or not profile.token or not hmac.compare_digest(profile.token.encode(), token.encode()):
        deny()
    return frappe.get_doc("ClefinCode Chat Channel", channel.name)


def respondent(channel):
    for member in channel.members:
        if member.user and not member.get("is_removed"):
            return member.user
    deny()


def require_guest_message(message_name, token, own=False):
    if not isinstance(message_name, str) or not message_name:
        deny()
    room = frappe.db.get_value("ClefinCode Chat Message", message_name, "chat_channel")
    channel = require_guest_room(room, token)
    message = frappe.get_doc("ClefinCode Chat Message", message_name)
    if (message.chat_channel != channel.name
            or message.get("only_receive_by") not in (None, "", "Guest")
            or message.get("is_deleted")
            or (own and message.sender_email != "Guest")):
        deny()
    return message


def require_website_identity(email):
    if not isinstance(email, str) or frappe.session.user == "Guest" or email != frappe.session.user:
        deny()


def guest_channel_for_token(token):
    if not isinstance(token, str) or not token:
        return None
    profile = frappe.db.get_value(
        "ClefinCode Chat Profile", {"token": token, "is_guest": 1, "is_deleted": 0},
        ["name", "token"], as_dict=True,
    )
    if not profile or not profile.token or not hmac.compare_digest(profile.token.encode(), token.encode()):
        return None
    room = frappe.db.get_value("ClefinCode Chat Channel", {"chat_profile": profile.name, "type": "Guest", "is_parent": 1}, "name")
    return {"channel": room} if room else None


def guest_room_name():
    if parse(frappe.__version__) >= parse("15.0.0"):
        return "user:Guest"
    return f"{frappe.local.site}:user:Guest"


def publish_guest_hint(room):
    frappe.publish_realtime(event=room, message={"realtime_type": "portal_refresh"},
                            room=guest_room_name(), after_commit=True)


def publish_guest_change(room, results):
    """All Guests share a Socket.IO room; only publish a contentless hint there."""
    publish_guest_hint(room)
    for member in frappe.get_doc("ClefinCode Chat Channel", room).members:
        if member.user and not member.get("is_removed"):
            frappe.publish_realtime(event=room, message=results, user=member.user, after_commit=True)
