
import frappe
from frappe import _
from frappe.utils import get_datetime, add_to_date, now_datetime
from html import escape


@frappe.whitelist()
def create_meeting(room, subject, duration=30, starts_on=None):
    """Create a Google Meet event and publish it in ClefinCode Chat."""

    if frappe.session.user == "Guest":
        frappe.throw(_("Login required"))

    subject = (subject or "").strip()
    if not subject:
        frappe.throw(_("Meeting subject is required"))

    try:
        duration = int(duration)
    except (TypeError, ValueError):
        frappe.throw(_("Invalid meeting duration"))

    if duration < 5 or duration > 480:
        frappe.throw(_("Duration must be between 5 and 480 minutes"))

    if not frappe.db.exists("ClefinCode Chat Channel", room):
        frappe.throw(_("Chat channel not found"))

    # Verify that the logged-in user is an active internal chat member.
    # Resolve the current ERPNext user through Contact -> Chat Profile.
    contact = frappe.db.get_value(
        "Contact",
        {"user": frappe.session.user},
        "name",
    )

    if not contact:
        frappe.throw(_("No Contact is linked to your ERPNext user"))

    sender_profile = frappe.db.get_value(
        "ClefinCode Chat Profile",
        {"contact": contact},
        "name",
    )

    if not sender_profile:
        frappe.throw(_("Your ClefinCode Chat Profile was not found"))

    # ClefinCode Chat membership is profile-based.
    membership = frappe.get_all(
        "ClefinCode Chat Channel User",
        filters={
            "parent": room,
            "parenttype": "ClefinCode Chat Channel",
            "parentfield": "members",
            "profile_id": sender_profile,
            "user": frappe.session.user,
            "platform": "Chat",
            "is_removed": 0,
        },
        fields=["name", "profile_id"],
        limit=1,
    )

    if not membership:
        frappe.throw(_("You are not an active member of this conversation"), exc=frappe.PermissionError)

    if not sender_profile:
        frappe.throw(_("Your chat profile was not found"))

    channel = frappe.get_doc("ClefinCode Chat Channel", room)

    if not channel.is_parent or channel.type not in ("Direct", "Group"):
        frappe.throw(_("Meetings are only supported in internal conversations"))

    # Use the current user's calendar, otherwise the shared ClefinCode calendar.
    calendar = frappe.db.get_value(
        "Google Calendar",
        {"enable": 1, "user": frappe.session.user},
        "name",
    )

    if not calendar:
        calendar = frappe.db.get_value(
            "Google Calendar",
            {"name": "ClefinCode Meetings", "enable": 1},
            "name",
        )

    if not calendar:
        frappe.throw(_("No enabled Google Calendar is configured"))

    current_time = now_datetime()
    start = get_datetime(starts_on) if starts_on else current_time

    if start < current_time:
        frappe.throw(_("Meeting start time cannot be in the past"))

    end = add_to_date(start, minutes=duration)

    event = frappe.get_doc({
        "doctype": "Event",
        "subject": subject,
        "starts_on": start,
        "ends_on": end,
        "send_reminder": 0,
    })

    event.insert(ignore_permissions=True)

    # Reuse Raven's proven Event configuration sequence.
    event.reload()
    event.update({
        "sync_with_google_calendar": 1,
        "add_video_conferencing": 1,
        "google_calendar": calendar,
    })
    event.save(ignore_permissions=True)
    event.reload()

    meet_link = event.get("google_meet_link")

    if not meet_link or not meet_link.startswith("https://meet.google.com/"):
        frappe.throw(
            _("Google did not return a Meet URL. Check Google Calendar synchronization.")
        )

    # Add active internal chat participants to the ERPNext Event.
    participants = frappe.get_all(
        "ClefinCode Chat Channel User",
        filters={
            "parent": room,
            "parenttype": "ClefinCode Chat Channel",
            "parentfield": "members",
            "platform": "Chat",
            "is_removed": 0,
        },
        fields=["profile_id"],
    )

    added = set()

    for member in participants:
        contact_name = frappe.db.get_value(
            "ClefinCode Chat Profile",
            member.profile_id,
            "contact",
        )

        if not contact_name or contact_name in added:
            continue

        email = frappe.db.get_value(
            "Contact",
            contact_name,
            "user",
        )

        if email:
            event.append("event_participants", {
                "reference_doctype": "Contact",
                "reference_docname": contact_name,
                "email": email,
            })
            added.add(contact_name)

    event.save(ignore_permissions=True)

    # Publish through ClefinCode Chat, never through Raven Message.
    content = (
        "<p><b>Google Meet: "
        + escape(subject)
        + "</b></p>"
        + '<p><a href="'
        + escape(meet_link, quote=True)
        + '" target="_blank" rel="noopener noreferrer">'
        + escape(meet_link)
        + "</a></p>"
    )

    from clefincode_chat.api.api_1_4_1 import api

    api.send(
        content=content,
        user=sender_profile,
        room=room,
        email=frappe.session.user,
        message_type="",
        defer_ai_reply=1,
    )

    return {
        "event": event.name,
        "meet_link": meet_link,
        "subject": subject,
    }
