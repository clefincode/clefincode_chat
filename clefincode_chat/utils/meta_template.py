import re

import frappe
from bs4 import BeautifulSoup
from frappe import _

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
