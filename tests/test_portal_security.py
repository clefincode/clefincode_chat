"""Framework-free regression checks for guest authorization and SQL boundary."""
import ast
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
API = ROOT / "clefincode_chat" / "api"


class Forbidden(Exception):
    pass


class Record(types.SimpleNamespace):
    def get(self, key, default=None):
        return getattr(self, key, default)


class PortalSecurityTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.frappe = Record(
            db=self.db, session=Record(user="Guest"), PermissionError=Forbidden,
            __version__="16.0.0", local=Record(site="test.local"),
            throw=Mock(side_effect=lambda msg, exc=Forbidden: (_ for _ in ()).throw(exc(msg))),
            get_doc=Mock(), publish_realtime=Mock(),
        )
        self.channel = Record(name="guest-room", chat_profile="Guest 001", members=[Record(user="agent@example.test")])
        self.profile = Record(name="Guest 001", token="room-proof")
        self.guest_msg = Record(chat_channel="guest-room", sender_email="Guest")
        self.agent_msg = Record(chat_channel="guest-room", sender_email="agent@example.test")
        self.db.get_value.side_effect = self.lookup
        self.frappe.get_doc.side_effect = lambda dt, name: self.channel if dt.endswith("Channel") else (
            self.guest_msg if name == "guest-message" else self.agent_msg)
        with patch.dict(sys.modules, {"frappe": self.frappe}):
            spec = importlib.util.spec_from_file_location("portal_security", API/"portal_security.py")
            self.guard = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.guard)

    def lookup(self, dt, filters, fields, **kw):
        if dt.endswith("Channel"):
            if isinstance(filters, dict) and filters.get("type") == "Guest" and filters.get("is_parent") == 1:
                if filters.get("name") == "guest-room":
                    return self.channel
                if filters.get("chat_profile") == self.profile.name:
                    return "guest-room"
            return None
        if dt.endswith("Profile") and filters.get("is_deleted") == 0 and filters.get("is_guest") == 1:
            if filters.get("name") == self.profile.name or filters.get("token") == self.profile.token:
                return self.profile
            return None
        if dt.endswith("Message"):
            return "guest-room" if filters in {"guest-message","agent-message"} else "private-room"

    def test_room_requires_matching_guest_token(self):
        for room, token in (("guest-room", None), ("guest-room","wrong"), ("private-room","room-proof")):
            with self.subTest(room=room, token=token), self.assertRaises(Forbidden):
                self.guard.require_guest_room(room, token)
        self.assertIs(self.guard.require_guest_room("guest-room","room-proof"), self.channel)
        self.assertEqual(self.guard.guest_channel_for_token("room-proof"), {"channel":"guest-room"})
        self.assertIsNone(self.guard.guest_channel_for_token("wrong"))

    def test_message_ownership(self):
        self.assertIs(self.guard.require_guest_message("guest-message","room-proof",own=True),self.guest_msg)
        with self.assertRaises(Forbidden):
            self.guard.require_guest_message("agent-message","room-proof",own=True)
        with self.assertRaises(Forbidden):
            self.guard.require_guest_message("private-message","room-proof")

    def test_sensitive_realtime_payload_never_sent_to_shared_guest_room(self):
        self.guard.publish_guest_change("guest-room", {"content":"test-only"})
        calls = self.frappe.publish_realtime.call_args_list
        self.assertEqual(calls[0].kwargs, dict(event="guest-room",message={"realtime_type":"portal_refresh"},room="user:Guest",after_commit=True))
        self.assertEqual(calls[1].kwargs["message"], {"content":"test-only"})
        self.frappe.__version__="14.0.0"
        self.guard.publish_guest_hint("guest-room")
        self.assertEqual(self.frappe.publish_realtime.call_args.kwargs["room"],"test.local:user:Guest")

    def test_all_versioned_portal_reads_use_parameter_and_room_guard(self):
        for path in API.glob("*/chat_portal.py"):
            with self.subTest(api=path.parent.name):
                module = ast.parse(path.read_text())
                fn = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "get_messages")
                fn.decorator_list=[]
                env=dict(frappe=self.frappe, require_guest_room=self.guard.require_guest_room, respondent=self.guard.respondent)
                exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),env)
                self.db.sql.reset_mock()
                self.db.sql.return_value = []
                with self.assertRaises(Forbidden):
                    env["get_messages"]("private-room","room-proof")
                self.db.sql.assert_not_called()
                self.assertEqual(env["get_messages"]("guest-room","room-proof"),[])
                args,kw = self.db.sql.call_args
                self.assertIn("WHERE chat_channel = %s",args[0])
                self.assertEqual(args[1],("guest-room",))
                self.assertTrue(kw["as_dict"])

    def test_website_identity_from_session(self):
        self.frappe.session.user="user@example.test"
        self.guard.require_website_identity("user@example.test")
        with self.assertRaises(Forbidden):
            self.guard.require_website_identity("other@example.test")


if __name__ == "__main__":
    unittest.main()
