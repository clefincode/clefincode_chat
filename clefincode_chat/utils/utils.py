import frappe
from frappe.utils import now_datetime, escape_html
from datetime import timedelta
import requests
from requests.auth import HTTPBasicAuth

@frappe.whitelist()
def choose_user_to_respond(doctype, docname = None):
    user, rule, role = None, None, None
    if doctype == "ClefinCode Chat Settings":
        rule  = frappe.db.get_single_value(doctype, "rule")   
        role  = frappe.db.get_single_value(doctype, "role") 
        last_user = frappe.db.get_single_value(doctype, "last_user")
    
    elif doctype == "ClefinCode WhatsApp Profile":
        rule  = frappe.db.get_value(doctype, docname, "rule")   
        role  = frappe.db.get_value(doctype, docname, "role")  
        last_user = frappe.db.get_value(doctype, docname, "last_user")
        
    elif doctype == "ClefinCode Telegram Profile":
        rule  = frappe.db.get_value(doctype, docname, "rule")   
        role  = frappe.db.get_value(doctype, docname, "role")  
        last_user = frappe.db.get_value(doctype, docname, "last_user")    
    
    elif doctype == "ClefinCode Instagram Profile":
        rule  = frappe.db.get_value(doctype, docname, "rule")   
        role  = frappe.db.get_value(doctype, docname, "role")  
        last_user = frappe.db.get_value(doctype, docname, "last_user")
        
    elif doctype == "ClefinCode Facebook Messenger Profile":
        rule  = frappe.db.get_value(doctype, docname, "rule")   
        role  = frappe.db.get_value(doctype, docname, "role")  
        last_user = frappe.db.get_value(doctype, docname, "last_user")    
        
    if rule == "Round Robin":
        user = get_user_round_robin(last_user, doctype, role)        
    elif rule == "Load Balancing":
        user = get_user_load_balancing(doctype, role)
    else: return
    return user
# ============================================================================
def get_user_round_robin(last_user, doctype, role):
    """
    Get next user based on round robin
    """
    users = frappe.db.get_all("Has Role", {"role": role , "parenttype": "User"}, "parent")
    
    # first time, pick the first
    if not users: return

    if not last_user:
        user_doc = frappe.get_doc("User", users[0].parent)		
        return user_doc.name

    # find out the next online user in the list
    
    userslist, offlineusers = [], []
    for user in users:
        user_doc = frappe.get_doc("User", user.parent)
        if not user_doc.enabled: continue
        offlineusers.append(user_doc.name)
        
        if check_last_active(user_doc):
            userslist.append(user_doc.name)
    
    # if there is no active user at least then assign the channel to an offline user
    if not userslist:
        userslist = offlineusers

    if not last_user in userslist:
        # Add element to list, sort list
        userslist.append(last_user)
    
    userslist.sort()
    index = userslist.index(last_user)

    if index < len(userslist) - 1:
        return userslist[index + 1]
    else:
        return userslist[0]

    # bad last user, assign to the first one
    return userslist[0]
# ============================================================================
def get_user_load_balancing(doctype, role):
    """Assign to the user with least number of open assignments"""
    users = frappe.db.get_all("Has Role", {"role": role, "parenttype": "User"}, "parent")
    userslist, offlineusers = [], []
    for user in users:
        user_doc = frappe.get_doc("User", user.parent)
        if not user_doc.enabled: continue
        offlineusers.append(user_doc.name)

        if check_last_active(user_doc):
            userslist.append(user_doc.name)

    # if there is no active user at least then assign the channel to an offline user
    if not userslist:
        userslist = offlineusers

    counts = {}
    for d in userslist:
        channels = frappe.db.get_all('ClefinCode Chat Channel User', {'user': d}, 'parent', distinct = True)
        counts[d] = 0
        for channel in channels:
            channel_doc = frappe.get_doc("ClefinCode Chat Channel", channel.parent)
            if channel_doc.chat_status == 'Open':
                counts[d] = counts.get(d, 0) + 1

    # sort by dict value
    sorted_counts = sorted(counts.items(), key=lambda k: k[1])
    if not sorted_counts:
        return
    # pick the first user
    return sorted_counts[0][0]
# ============================================================================
def check_last_active(user_doc):
    last_active = user_doc.get('last_active')

    if last_active:
        now = now_datetime()
        time_diff = now - timedelta(minutes=10)
        # Check if last active is between now and 10 minutes ago
        if time_diff <= last_active <= now:
            return True
        else:
            return False
    else:
        return False
# ============================================================================
def get_access_token():
    doc = frappe.get_doc("ClefinCode WhatsApp Integration")
    access_token = doc.get_password("access_token")
    if not access_token:
        frappe.throw("Access Token doesn't exist")
    return access_token
# ============================================================================
def get_confirm_msg_template(whatsapp_number):
    message_template = frappe.db.get_value("ClefinCode WhatsApp Profile" , whatsapp_number, "message_template")
    if not message_template:
        return None
    
    return message_template
# ============================================================================
def get_meta_template_name(message_template):
    meta_template_name = frappe.db.get_value("ClefinCode WhatsApp Template" , message_template, "meta_template_name")
    return meta_template_name
# ============================================================================
def get_msg_template_content(message_template):
    content = frappe.db.get_value("ClefinCode WhatsApp Template" , message_template, "body")
    return content
# ============================================================================
def check_template_status(message_template):
    template_status = frappe.db.get_value("ClefinCode WhatsApp Template" , message_template, "template_status")
    if not template_status or template_status == "REJECTED":
        return False
    
    return True
# ============================================================================================================
def get_access_token_instagram():
    doc = frappe.get_doc("ClefinCode Instagram Integration")
    access_token = doc.get_password("access_token")
    if not access_token:
        frappe.throw("Access Token doesn't exist")
    return access_token
# ============================================================================================================
def get_access_token_messenger():
    doc = frappe.get_doc("ClefinCode Facebook Messenger Integration")
    access_token = doc.get_password("access_token")
    if not access_token:
        frappe.throw("Access Token doesn't exist")
    return access_token
# ============================================================================
def get_auth_token_twillio():
    doc = frappe.get_doc("ClefinCode Twilio Integration")
    auth_token = doc.get_password("auth_token")
    if not auth_token:
        frappe.throw("Access Token doesn't exist")
    return auth_token

# ============================================================================================================

def check_twilio_template_status():
  
    try:
       
        pending_templates = frappe.get_all(
            "CiC Twilio Template",
            filters={"template_status": "PENDING"},
            fields=["name", "whatsapp_template_id"]
        )

        if not pending_templates:
            frappe.logger().info("There are currently no pending templates.")
            return

     
        integration_doc = frappe.get_doc("ClefinCode Twilio Integration")
        account_sid = integration_doc.get("account_sid")
        auth_token = get_auth_token_twillio()

        if not account_sid or not auth_token:
            frappe.throw("Twilio credentials not found in ClefinCode WhatsApp Integration")

        
        for template in pending_templates:
            sid = template.get("whatsapp_template_id")
            if not sid:
                continue

            url = f"https://content.twilio.com/v1/Content/{sid}/ApprovalRequests"
            resp = requests.get(url, auth=HTTPBasicAuth(account_sid, auth_token), timeout=30)

            try:
                data = resp.json()
            except Exception:
                frappe.log_error(resp.text, "Twilio JSON Parse Error")
                continue

            if resp.status_code != 200:
                frappe.log_error(resp.text, f"Twilio status check failed ({sid})")
                continue

            if "whatsapp" in data:
                status = data["whatsapp"].get("status", "").upper()
                rejection_reason = data["whatsapp"].get("rejection_reason", "")

            
                frappe.db.set_value(
                    "CiC Twilio Template",
                    template["name"],
                    {
                        "template_status": status,
                    }
                )

                frappe.log_error(f" Updated {template['name']} → {status} ({rejection_reason})")
                frappe.logger().info(f" Updated {template['name']} → {status} ({rejection_reason})")

        frappe.db.commit()

    except Exception as e:
        frappe.log_error(f"check_twilio_template_status error: {str(e)}", "CiC Twilio Template Checker")

# ============================================================================================================


def save_original_filename(doc, method):
 
    if not doc.file_name:
        return

    if not doc.get("custom_original_name_"):
        doc.custom_original_name_ = doc.file_name

    if hasattr(frappe.local, "uploaded_filename") and frappe.local.uploaded_filename:
        doc.custom_original_name_ = frappe.local.uploaded_filename


# ==========================================================================================
# Meta error code 10 with one of these subcodes means "outside of the allowed (24 hour) messaging window"
META_OUTSIDE_WINDOW_SUBCODES = (2018278, 2534022)
def get_meta_send_error_content(response):
    """Return the chat note shown when Instagram or Messenger refuses to send a message.

    Args:
        response: the failed requests response from the Meta send API.

    The 24 hour text is shown only when Meta reports the closed messaging window.
    Any other failure shows the error text that Meta returned."""
    try:
        error = response.json().get("error") or {}
    except (ValueError, AttributeError):
        error = {}
    if not isinstance(error, dict):
        error = {}
    if error.get("code") == 10 and error.get("error_subcode") in META_OUTSIDE_WINDOW_SUBCODES:
        text = "You can no longer send a message to this receiver because 24 hours have passed since their last message. Please wait for the receiver to send you a new message to reopen the conversation window."
    else:
        reason = error.get("message") or response.reason or "HTTP %s" % response.status_code
        text = "The message could not be sent: " + escape_html(str(reason))
    return f'<div class="handle-error-whatsapp" data-template="handle_error_whatsapp"><p style="color:#0089FF">{text}</p></div>'


def build_meta_body_parameters(body, params):
    """Resolve numbered notification variables in Meta's positional order."""
    import json
    import re
    from bs4 import BeautifulSoup

    numbers = sorted({int(n) for n in re.findall(r"{{\s*(\d+)\s*}}", BeautifulSoup(body or "", "html.parser").get_text())})
    if isinstance(params, str):
        params = json.loads(params)
    if isinstance(params, dict):
        values = [params.get(str(n), params.get(n)) for n in numbers]
    elif isinstance(params, (list, tuple)):
        values = list(params)
    elif params is None:
        values = []
    else:
        frappe.throw("WhatsApp template values must be a mapping or list.")
    if len(values) != len(numbers) or any(value is None for value in values):
        frappe.throw("WhatsApp template needs a value for each body placeholder.")
    return [{"type": "text", "text": str(value)} for value in values]
