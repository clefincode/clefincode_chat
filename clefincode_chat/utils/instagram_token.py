import frappe
import requests
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import add_to_date, cint, get_datetime, now_datetime, time_diff_in_hours

INTEGRATION = "ClefinCode Instagram Integration"
REFRESH_URL = "https://graph.instagram.com/refresh_access_token"
# ============================================================================================================
def refresh_instagram_token(force=0):
    """Renew the long-lived Instagram access token, which expires after 60 days.

    Runs daily and returns without a call unless a refresh is due: the expiry is unknown or within
    30 days, and the token was not refreshed in the last 24 hours (Meta refuses younger tokens).
    The System Managers are notified when the token could not be renewed.

    Args:
        force: skip the due check (used by the "Refresh token now" button).

    Returns:
        True when the token was renewed.
    """
    doc = frappe.get_doc(INTEGRATION)
    token = doc.get_password("access_token", raise_exception=False)
    if not token or not (cint(force) or is_refresh_due(doc)):
        return False

    try:
        response = requests.get(REFRESH_URL, params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=15)
        data = response.json()
        if not response.ok or not data.get("access_token"):
            raise ValueError(f"HTTP {response.status_code}: {(data.get('error') or {}).get('message') or 'no access token in the answer'}")
    except Exception as e:
        # the url of a failed request holds the token, never log it
        report_refresh_failure(str(e).replace(token, "***"))
        return False

    now = now_datetime()
    doc.access_token = data["access_token"]
    doc.token_refreshed_on = now
    doc.token_expires_on = add_to_date(now, seconds=cint(data.get("expires_in")))
    doc.save(ignore_permissions=True)
    frappe.db.commit()
    return True
# ============================================================================================================
def is_refresh_due(doc):
    if doc.token_refreshed_on and time_diff_in_hours(now_datetime(), doc.token_refreshed_on) < 24:
        return False
    return not doc.token_expires_on or get_datetime(doc.token_expires_on) <= add_to_date(now_datetime(), days=30)
# ============================================================================================================
def report_refresh_failure(reason):
    frappe.log_error(title="Instagram token could not be renewed", message=reason)
    managers = frappe.get_all("Has Role", filters={"role": "System Manager", "parenttype": "User"}, pluck="parent")
    # Notification Log looks the users up by email address
    emails = frappe.get_all("User", filters={"name": ["in", list(set(managers) - {"Guest"})], "enabled": 1, "email": ["is", "set"]}, pluck="email")
    if emails:
        enqueue_create_notification(emails, {
            "type": "Alert",
            "subject": "Instagram token could not be renewed. Generate a new one in ClefinCode Instagram Integration.",
        })
# ============================================================================================================
@frappe.whitelist()
def refresh_instagram_token_now():
    """Button on the Instagram Integration form. Only for System Managers."""
    frappe.only_for("System Manager")
    return refresh_instagram_token(force=1)
