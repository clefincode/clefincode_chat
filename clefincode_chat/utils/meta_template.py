import re

import frappe
import requests
from bs4 import BeautifulSoup
from frappe import _

from clefincode_chat.utils.utils import get_access_token

GRAPH_URL = "https://graph.facebook.com/v23.0"
# Meta's statuses -> the options of the Template Status field. Statuses that are not listed leave the template as it is.
STATUS_MAP = {
    "APPROVED": "APPROVED",
    "PENDING": "PENDING",
    "IN_APPEAL": "PENDING",
    "REJECTED": "REJECTED",
    "PAUSED": "REJECTED",
    "DISABLED": "REJECTED",
}

# ============================================================================================================
def get_variable_numbers(text):
    """Return the numbers of the {{1}}, {{2}} ... placeholders of a text, in order and without duplicates."""
    numbers = []
    for number in re.findall(r"{{\s*(\d+)\s*}}", text or ""):
        if int(number) not in numbers:
            numbers.append(int(number))
    return numbers
# ============================================================================================================
def get_body_text(template):
    return BeautifulSoup(template.body or "", "html.parser").get_text()
# ============================================================================================================
def get_body_parameters(template, params):
    """Build the body parameters from the values of the notification.

    Args:
        template: the ClefinCode WhatsApp Template.
        params: a dict {"1": value, "2": value} (as a notification gives it), a list in the order of the
            placeholders, or None.
    """
    numbers = get_variable_numbers(get_body_text(template))
    if isinstance(params, dict):
        values = [params.get(str(n), params.get(n)) for n in numbers]
    else:
        values = list(params or [])[: len(numbers)]
    if numbers and (len(values) < len(numbers) or any(v is None for v in values)):
        frappe.throw(_("Template {0} needs {1} values for its body.").format(template.name, len(numbers)))
    return [{"type": "text", "text": str(v)} for v in values]
# ============================================================================================================
def get_button_components(template):
    """Build one button component for each button row that Meta expects a value for when the message is sent.

    The index of a button is its position among all buttons of the template. A fixed web address or phone number
    is part of the approved template and is not sent again."""
    components = []
    for index, button in enumerate(template.buttons or []):
        kind, parameter = button.type, None
        if kind in ("Custom", "Complete flow"):
            sub_type, parameter = "quick_reply", {"type": "payload", "payload": button.button_text}
        elif kind == "Visit website" and button.url_type == "Dynamic":
            sub_type, parameter = "url", {"type": "text", "text": button.website_url}
        elif kind == "Copy offer code" and button.offer_code:
            sub_type, parameter = "copy_code", {"type": "coupon_code", "coupon_code": button.offer_code}
        if parameter:
            components.append({"type": "button", "sub_type": sub_type, "index": str(index), "parameters": [parameter]})
    return components
# ============================================================================================================
def build_send_components(template, params=None, header_media_id=None):
    """Build the components of a template message: header, body values and buttons.

    Args:
        template: the ClefinCode WhatsApp Template.
        params: the values for {{1}}, {{2}} ... in the body (dict or list).
        header_media_id: the Meta media id of the header, for the Image, Video and Document headers.
    """
    components = []
    header_type = (template.header_type or "").lower()
    if header_type in ("image", "video", "document") and header_media_id:
        components.append({"type": "header", "parameters": [{"type": header_type, header_type: {"id": header_media_id}}]})
    body_parameters = get_body_parameters(template, params)
    if body_parameters:
        components.append({"type": "body", "parameters": body_parameters})
    return components + get_button_components(template)
# ============================================================================================================
def get_template_button(button):
    """Build the button entry of a template that is created in Meta."""
    if button.type == "Visit website":
        url, entry = button.website_url or "", {"type": "URL", "text": button.button_text}
        if button.url_type == "Dynamic":
            entry["url"] = url.rstrip("/") + "/{{1}}"
            entry["example"] = [url.rstrip("/") + "/example"]
        else:
            entry["url"] = url
        return entry
    if button.type == "Call phone number":
        return {"type": "PHONE_NUMBER", "text": button.button_text, "phone_number": button.phone_number}
    if button.type == "Copy offer code":
        return {"type": "COPY_CODE", "example": button.offer_code}
    return {"type": "QUICK_REPLY", "text": button.button_text}
# ============================================================================================================
def build_create_components(template):
    """Build the components to create a template in Meta from its header, body, footer and button rows."""
    components = []
    if template.header_type == "Text" and template.header:
        components.append({"type": "HEADER", "format": "TEXT", "text": template.header})
    body = {"type": "BODY", "text": get_body_text(template)}
    numbers = get_variable_numbers(body["text"])
    if numbers:
        # Meta asks for a sample of each value
        body["example"] = {"body_text": [[f"Sample {n}" for n in numbers]]}
    components.append(body)
    if template.footer:
        components.append({"type": "FOOTER", "text": template.footer})
    if template.buttons:
        components.append({"type": "BUTTONS", "buttons": [get_template_button(b) for b in template.buttons]})
    return components
# ============================================================================================================
def fetch_meta_templates(business_account_id):
    """Return every template of a WhatsApp Business Account, with its id, name, language and status."""
    url = f"{GRAPH_URL}/{business_account_id}/message_templates"
    params = {"fields": "id,name,status,language", "limit": 100}
    headers = {"Authorization": f"Bearer {get_access_token()}"}
    templates = []
    while url:
        response = requests.get(url, headers=headers, params=params, timeout=30)
        if not response.ok:
            frappe.throw(_("Meta refused the template list: {0}").format(response.text[:200]))
        data = response.json()
        templates += data.get("data") or []
        url, params = (data.get("paging") or {}).get("next"), None
    return templates
# ============================================================================================================
def sync_account_templates(business_account_id):
    """Update the status of the templates of one WhatsApp Business Account. Returns how many changed."""
    meta_templates = fetch_meta_templates(business_account_id)
    changed = 0
    for template in frappe.get_all(
        "ClefinCode WhatsApp Template",
        filters={"whatsapp_business_account_id": business_account_id, "docstatus": 1},
        fields=["name", "whatsapp_template_id", "meta_template_name", "template_language", "template_status"],
    ):
        match = next((m for m in meta_templates if template.whatsapp_template_id and m.get("id") == template.whatsapp_template_id), None) \
            or next((m for m in meta_templates if m.get("name") == template.meta_template_name and m.get("language") == template.template_language), None)
        status = STATUS_MAP.get((match or {}).get("status"))
        if status and status != template.template_status:
            frappe.db.set_value("ClefinCode WhatsApp Template", template.name, "template_status", status)
            changed += 1
    return changed
# ============================================================================================================
def sync_meta_template_statuses():
    """Daily job: read the approval status of every Meta template from WhatsApp Business Manager."""
    accounts = frappe.get_all("ClefinCode WhatsApp Template", filters={"docstatus": 1, "whatsapp_business_account_id": ["is", "set"]},
                              pluck="whatsapp_business_account_id", distinct=True)
    for account in accounts:
        try:
            sync_account_templates(account)
        except Exception:
            frappe.log_error(title="WhatsApp template status could not be synced", message=frappe.get_traceback())
    frappe.db.commit()
# ============================================================================================================
@frappe.whitelist()
def sync_template_status(template):
    """Button on the template form: refresh the approval status of the templates of its account."""
    doc = frappe.get_doc("ClefinCode WhatsApp Template", template)
    doc.check_permission("write")
    if not doc.whatsapp_business_account_id:
        frappe.throw(_("This template has no WhatsApp Business Account ID, so it is not a Meta template."))
    sync_account_templates(doc.whatsapp_business_account_id)
    frappe.db.commit()
    return frappe.db.get_value("ClefinCode WhatsApp Template", template, "template_status")
