# Copyright (c) 2024, Ahmad Kamaleddin and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from clefincode_chat.api.api_1_4_1.api import get_contact_first_name

DELETED_LABEL = "Deleted Account"
PROFILE = "ClefinCode Chat Profile"


class ClefinCodeChatChannel(Document):
    def get_group_name(self):
        # Keep explicit group names (do not rename groups after a user leaves).
        if self.channel_name:
            return self.channel_name

        members = frappe.db.sql(
            """
            SELECT DISTINCT profile.full_name, profile.is_deleted
            FROM `tabClefinCode Chat Profile` AS profile
            INNER JOIN `tabClefinCode Chat Channel User` AS member
                ON member.profile_id = profile.name
            WHERE member.parent = %s
              AND COALESCE(member.is_removed, 0) != 1
            ORDER BY profile.full_name ASC
            """,
            (self.name,),
            as_dict=True,
        )
        names = []
        for member in members:
            if member.is_deleted:
                names.append(DELETED_LABEL)
            elif member.full_name:
                names.append(member.full_name.split()[0])
        return ", ".join(names) if names else "Inactive Group"

    def get_members(self):
        members = []
        if self.members:
            for member in self.members:
                members.append(member.user)
            if self.type == "Guest":
                members.append("Guest")
        return members

    def get_channel_name_for_contributor(self):
        if self.type == "Group":
            return self.get_group_name()
        if self.type != "Direct":
            return ""

        names = []
        for member in (self.members or [])[:2]:
            profile = (
                frappe.db.get_value(
                    PROFILE, member.profile_id,
                    ["full_name", "is_deleted"], as_dict=True,
                ) if member.profile_id else None
            )
            if profile and profile.is_deleted:
                names.append(DELETED_LABEL)
            elif profile and profile.full_name:
                names.append(profile.full_name.split()[0])
            else:
                names.append(get_contact_first_name(member.user))
        return ", ".join(name for name in names if name)

    def validate(self):
        self._validate_transcription_agent()
        self._set_default_support_ai_bot()
        self._validate_support_ai_bot()
        self._build_channel_info()

    def _is_valid_support_ai_bot(self, bot_profile):
        """Return whether a profile is a usable Flow or provider-backed bot.

        Guest message delivery saves the channel document. An invalid or stale
        optional AI configuration must never prevent the guest from sending a
        normal support message.
        """
        if not bot_profile or not frappe.db.exists(PROFILE, bot_profile):
            return False

        bot = frappe.db.get_value(
            PROFILE, bot_profile,
            ["is_ai_bot", "ai_agent_profile", "flow_agent"], as_dict=True,
        )
        if not bot or not int(bot.is_ai_bot or 0):
            return False

        flow_agent = (bot.flow_agent or "").strip()
        if flow_agent:
            return bool(
                frappe.db.exists("Flow Agent", flow_agent)
                and int(frappe.db.get_value("Flow Agent", flow_agent, "enabled") or 0)
            )

        if not bot.ai_agent_profile:
            return False
        if not frappe.db.exists("ClefinCode AI Agent Profile", bot.ai_agent_profile):
            return False

        purpose = frappe.db.get_value(
            "ClefinCode AI Agent Profile", bot.ai_agent_profile, "agent_purpose"
        )
        return purpose in (None, "", "AI Response")

    def _set_default_support_ai_bot(self):
        if self.type != "Guest" or self.get("support_ai_bot"):
            return

        default_bot = frappe.db.get_single_value(
            "ClefinCode Chat Settings", "default_support_ai_bot"
        )
        # Only apply a valid default. A misconfigured optional AI bot must not
        # break guest-channel creation or message delivery.
        if self._is_valid_support_ai_bot(default_bot):
            self.support_ai_bot = default_bot
            # New Guest channels inherit the configured default and start with
            # the assistant enabled. Existing explicit per-channel choices are
            # left untouched because this method returns when a bot is set.
            if self.get("support_ai_enabled") is None:
                self.support_ai_enabled = 1

    def _validate_support_ai_bot(self):
        if self.type != "Guest" or not self.get("support_ai_bot"):
            return

        # Do not throw from channel.validate(): this method also runs during
        # ordinary guest message delivery. Strict validation is performed by
        # save_support_ai_settings() before a support user enables the feature.
        # Clear stale/invalid assignments so they cannot trigger AI generation.
        if not self._is_valid_support_ai_bot(self.support_ai_bot):
            self.support_ai_bot = None
            self.support_ai_enabled = 0

    def _validate_transcription_agent(self):
        if not self.get("transcription_agent"):
            return
        # Channel documents are saved during message delivery; check the
        # purpose with one inexpensive database lookup instead of loading
        # the complete agent document every time.
        purpose = frappe.db.get_value(
            "ClefinCode AI Agent Profile", self.transcription_agent, "agent_purpose"
        )
        if purpose != "Audio Transcription":
            frappe.throw("Select an Audio Transcription profile for this channel.")

    def _build_channel_info(self):
        """Keep deleted identity IDs out of denormalized channel search text."""
        if not self.members:
            self.channel_info = ""
            return

        pieces = []
        for row in self.members:
            if row.profile_id and frappe.db.get_value(
                PROFILE, row.profile_id, "is_deleted"
            ):
                pieces.append(DELETED_LABEL)
                continue

            values = [row.profile_id, row.user]
            piece = " ".join(str(value) for value in values if value)
            if piece:
                pieces.append(piece)

        if self.channel_name:
            pieces.append(self.channel_name)
        self.channel_info = " ".join(pieces)
