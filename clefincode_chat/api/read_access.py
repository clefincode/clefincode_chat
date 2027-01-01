"""Shared authorization checks for historical versioned chat read methods."""
import json

import frappe


def require_self(user):
    actor = frappe.session.user
    if actor == "Guest" or user != actor:
        frappe.throw("Chat access denied", frappe.PermissionError)
    return actor


def require_member(channel, *, historical=False):
    actor = frappe.session.user
    require_self(actor)
    member = frappe.db.get_value(
        "ClefinCode Chat Channel User",
        {"parent": channel, "parenttype": "ClefinCode Chat Channel", "user": actor, "platform": "Chat"},
        ["is_removed", "remove_date"], as_dict=True,
    )
    if not member or (member.is_removed and (not historical or not member.remove_date)):
        frappe.throw("Chat access denied", frappe.PermissionError)
    return member.remove_date if member.is_removed else None


def require_sub_channels(room):
    try:
        channels = json.loads(room) if isinstance(room, str) else room
    except (TypeError, ValueError):
        channels = None
    if not isinstance(channels, list) or not channels or not all(isinstance(c, str) for c in channels):
        frappe.throw("Chat access denied", frappe.PermissionError)
    for channel in channels:
        # Contributors must belong to each requested sub-channel, rather than
        # being admitted to the parent message history.
        require_member(channel)
    return channels


def require_topic(topic):
    actor = require_self(frappe.session.user)
    if not topic:
        frappe.throw("Chat access denied", frappe.PermissionError)
    doc = frappe.get_doc("ClefinCode Chat Topic", topic)
    if not doc.is_private:
        return
    if any(v.user == actor and v.approved for v in doc.viewers):
        return
    for member in frappe.get_doc("ClefinCode Chat Channel", doc.chat_channel).members:
        if member.user == actor and member.platform == "Chat" and not member.is_removed:
            return
    frappe.throw("Chat access denied", frappe.PermissionError)


def limit_room_read(room, room_type, topic=None, cutoff=None):
    if room_type == "Topic":
        require_topic(topic)
        return cutoff
    if room_type == "Contributor":
        require_sub_channels(room)
        return cutoff
    # Group member access may retain historic messages only up to removal.
    removed = require_member(room, historical=(room_type == "Group"))
    if removed:
        return min(str(removed), str(cutoff)) if cutoff else str(removed)
    return cutoff


def limit_media_read(channel, cutoff):
    if frappe.db.exists("ClefinCode Chat Channel", channel):
        removed = require_member(channel, historical=True)
        if removed:
            return min(str(removed), str(cutoff)) if cutoff else str(removed)
    else:
        require_sub_channels(channel)
    return cutoff


def authorize_message_attachment(file_id, message_name):
    """Authorize public attachment linking without changing internal/provider helpers."""
    actor = require_self(frappe.session.user)
    message = frappe.get_doc("ClefinCode Chat Message", message_name)
    if message.sender_email != actor:
        frappe.throw("Chat access denied", frappe.PermissionError)
    require_member(message.sub_channel or message.chat_channel)
    file_doc = frappe.get_doc("File", file_id)
    if file_doc.owner != actor:
        frappe.throw("Chat access denied", frappe.PermissionError)
    if (file_doc.attached_to_doctype or file_doc.attached_to_name) and (
        file_doc.attached_to_doctype != "ClefinCode Chat Message"
        or file_doc.attached_to_name != message_name
    ):
        frappe.throw("Chat access denied", frappe.PermissionError)
    return file_doc


def require_sub_channel_for_write(parent, channel):
    row = frappe.db.get_value("ClefinCode Chat Channel", channel, ["parent_channel", "chat_status"], as_dict=True)
    if not row or row.parent_channel != parent or row.chat_status != "Open":
        frappe.throw("Chat access denied", frappe.PermissionError)
    actor = require_self(frappe.session.user)
    if frappe.db.exists("ClefinCode Chat Channel User", {
        "parent": parent, "parenttype": "ClefinCode Chat Channel", "platform": "Chat", "user": actor,
        "is_removed": 0,
    }):
        return
    if not frappe.db.exists("ClefinCode Chat Channel User", {
        "parent": channel, "parenttype": "ClefinCode Chat Channel", "platform": "Chat", "user": actor,
        "is_removed": 0, "active": 1,
    }):
        frappe.throw("Chat access denied", frappe.PermissionError)


def require_send_access(user_email, room, sub_channel=None, topic=None):
    actor = require_self(user_email)
    if sub_channel:
        require_sub_channel_for_write(room, sub_channel)
    else:
        require_member(room)
    if topic:
        topic_row = frappe.db.get_value("ClefinCode Chat Topic", topic, ["chat_channel", "topic_status"], as_dict=True)
        if not topic_row or topic_row.chat_channel != room or topic_row.topic_status != "Open":
            frappe.throw("Chat access denied", frappe.PermissionError)
    return frappe.db.get_value("User", actor, "full_name") or actor


def require_message_access(message_name, *, own=False):
    actor = require_self(frappe.session.user)
    msg = frappe.get_doc("ClefinCode Chat Message", message_name)
    if own and msg.sender_email != actor:
        frappe.throw("Chat access denied", frappe.PermissionError)
    if msg.only_receive_by and msg.only_receive_by != actor and msg.sender_email != actor:
        frappe.throw("Chat access denied", frappe.PermissionError)
    if msg.sub_channel:
        # Members of the parent may receive all parent messages, whereas a
        # contributor may only act in their assigned sub-channel.
        if not frappe.db.exists("ClefinCode Chat Channel User", {
            "parent": msg.chat_channel, "parenttype": "ClefinCode Chat Channel",
            "platform": "Chat", "user": actor, "is_removed": 0,
        }):
            require_member(msg.sub_channel)
    else:
        require_member(msg.chat_channel)
    return msg


def require_upload_access(file_id=None, attachment=None):
    if not file_id and not attachment:
        return
    actor = require_self(frappe.session.user)
    if file_id:
        file_doc = frappe.get_doc("File", file_id)
        # Reject a conflicting URL; new callers identify files by ID.
        if attachment and file_doc.file_url != attachment:
            from urllib.parse import urlparse, unquote
            if file_doc.file_url != unquote(urlparse(attachment).path):
                frappe.throw("Chat access denied", frappe.PermissionError)
    else:
        from urllib.parse import urlparse, unquote
        url = unquote(urlparse(attachment).path)
        rows = frappe.get_all("File", filters={"file_url": url}, pluck="name")
        if len(rows) != 1:
            frappe.throw("Chat access denied", frappe.PermissionError)
        file_doc = frappe.get_doc("File", rows[0])
    if file_doc.owner != actor or file_doc.attached_to_name:
        frappe.throw("Chat access denied", frappe.PermissionError)
