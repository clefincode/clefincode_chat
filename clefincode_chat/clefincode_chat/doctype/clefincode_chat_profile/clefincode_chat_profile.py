
# Copyright (c) 2023, ClefinCode and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.model.naming import make_autoname
from frappe.utils import cint
from clefincode_chat.utils.flow_compat import flow_supported


class ClefinCodeChatProfile(Document):
    def before_insert(self):
        if self.is_guest == 1:
            self.name = make_autoname("Guest .######")
        elif self.is_support == 1:
            self.name = make_autoname("Support .######")
        else:
            if not self.contact:
                self.create_contact()
            self.name = self.contact

    def validate(self):
        if self.get("flow_agent") and flow_supported():
            allowed_approval_modes = ("Auto", "Ask for approval", "Auto-approve")
            approval_mode = self.get("flow_approval_mode") or "Auto"
            if approval_mode not in allowed_approval_modes:
                frappe.throw("Invalid Flow Approval Mode. Select Auto, Ask for approval, or Auto-approve.")
            self.flow_approval_mode = approval_mode
            # A Flow Agent only makes sense on a bot profile; flow wins over the legacy profile.
            self.is_ai_bot = 1
            if not frappe.db.get_value("Flow Agent", self.flow_agent, "enabled"):
                frappe.throw(f"Flow Agent '{self.flow_agent}' is disabled.")
            if not self.get("full_name"):
                self.full_name = self.flow_agent
        if cint(self.get("is_ai_bot")) and self.get("ai_agent_profile"):
            from clefincode_chat.clefincode_chat.doctype.clefincode_ai_agent_profile.clefincode_ai_agent_profile import (
                AI_RESPONSE, agent_purpose,
            )
            agent = frappe.get_doc("ClefinCode AI Agent Profile", self.ai_agent_profile)
            if agent_purpose(agent) != AI_RESPONSE:
                frappe.throw("An AI chat bot must use an AI Response profile, not an Audio Transcription profile.")
        # Deleted profiles are permanent tombstones, not reusable identities.
        if self.get("is_deleted") and self.contact:
            frappe.throw("A deleted Chat Profile cannot be linked to a Contact.")

    def before_save(self):
        # Never re-create a Contact or restore old identifiers on a tombstone.
        if self.get("is_deleted"):
            return

        if self.is_guest == 1 or self.is_support == 1:
            self.token = frappe.generate_hash()

        if getattr(frappe.flags, "skip_migrate_fcm_devices_contact_sync", False):
            return

        self.update_contact_from_details()

    def create_contact(self):
        previous_flag = getattr(frappe.flags, "skip_profile_sync", False)
        frappe.flags.skip_profile_sync = True
        try:
            contact = frappe.get_doc({
                "doctype": "Contact",
                "first_name": self.full_name or "Unknown",
                "platform": None,
            })
            contact.insert(ignore_permissions=True)

            for detail in self.contact_details:
                info = detail.contact_info
                contact_type = detail.type

                if contact_type in ("Email", "Chat"):
                    contact.append("email_ids", {
                        "email_id": info,
                        "is_primary": detail.default,
                    })
                elif contact_type == "WhatsApp":
                    contact.append("phone_nos", {
                        "phone": info,
                        "is_primary": detail.default,
                        "phone_type": "Mobile",
                    })
                elif contact_type in ("Instagram", "Messenger", "Telegram"):
                    if has_field(contact, "social_contact"):
                        contact.append("social_contact", {
                            "platform": contact_type,
                            "social_id": info,
                        })

                if detail.default:
                    contact.platform = contact_type

            contact.save(ignore_permissions=True)
            self.contact = contact.name
        finally:
            frappe.flags.skip_profile_sync = previous_flag

    def update_contact_from_details(self):
        if not self.contact:
            return

        previous_flag = getattr(frappe.flags, "skip_profile_sync", False)
        frappe.flags.skip_profile_sync = True
        try:
            contact = frappe.get_doc("Contact", self.contact)

            for detail in self.contact_details:
                info = detail.contact_info
                contact_type = detail.type
                is_default = detail.default

                if contact_type in ("Email", "Chat"):
                    existing = next(
                        (email for email in contact.email_ids if email.email_id == info),
                        None,
                    )
                    if existing:
                        existing.is_primary = is_default
                    else:
                        contact.append("email_ids", {
                            "email_id": info,
                            "is_primary": is_default,
                        })

                elif contact_type == "WhatsApp":
                    existing = next(
                        (phone for phone in contact.phone_nos if phone.phone == info),
                        None,
                    )
                    if existing:
                        existing.is_primary = is_default
                    else:
                        contact.append("phone_nos", {
                            "phone": info,
                            "is_primary": is_default,
                            "phone_type": "Mobile",
                        })

                elif contact_type in ("Instagram", "Messenger", "Telegram"):
                    if has_field(contact, "social_contact"):
                        existing = next(
                            (
                                social for social in contact.social_contact
                                if social.platform == contact_type and social.social_id == info
                            ),
                            None,
                        )
                        if existing:
                            existing.is_default = is_default
                        else:
                            contact.append("social_contact", {
                                "platform": contact_type,
                                "social_id": info,
                                "is_default": is_default,
                            })

                if is_default:
                    contact.platform = "Chat" if contact_type == "Email" else contact_type

            contact.save(ignore_permissions=True)
        finally:
            frappe.flags.skip_profile_sync = previous_flag


def has_field(doc, fieldname):
        return bool(doc.meta.get_field(fieldname))
