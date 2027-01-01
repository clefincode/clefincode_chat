"""Stand-alone tests; no site, credentials or DB access required."""
import ast
import importlib.util
import pathlib
import re
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = pathlib.Path(__file__).resolve().parents[1]


class AccessDenied(Exception):
    pass


def denied(message, exc):
    raise exc(message)


class ReadAccessTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.frappe = types.SimpleNamespace(
            session=types.SimpleNamespace(user="alice@example.invalid"),
            db=self.db, PermissionError=AccessDenied, throw=denied,
            get_doc=Mock(),
        )
        with patch.dict(sys.modules, {"frappe": self.frappe}):
            spec = importlib.util.spec_from_file_location("read_access_test", ROOT / "clefincode_chat/api/read_access.py")
            self.api = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.api)

    def test_actor_cannot_impersonate_or_be_guest(self):
        self.assertEqual(self.api.require_self(self.frappe.session.user), self.frappe.session.user)
        with self.assertRaises(AccessDenied):
            self.api.require_self("bob@example.invalid")
        self.frappe.session.user = "Guest"
        with self.assertRaises(AccessDenied):
            self.api.require_self("Guest")

    def test_removed_user_cutoff_is_server_derived(self):
        self.db.get_value.return_value = types.SimpleNamespace(is_removed=1, remove_date="2026-12-01 10:00:00")
        self.assertEqual(self.api.limit_room_read("group", "Group", cutoff="2026-12-02 10:00:00"), "2026-12-01 10:00:00")
        self.assertEqual(self.api.limit_room_read("group", "Group", cutoff="2026-11-30 10:00:00"), "2026-11-30 10:00:00")
        with self.assertRaises(AccessDenied):
            self.api.require_member("group")

    def test_each_contributor_sub_channel_is_checked(self):
        self.db.get_value.side_effect = [types.SimpleNamespace(is_removed=0, remove_date=None), None]
        with self.assertRaises(AccessDenied):
            self.api.require_sub_channels('["sub-a", "sub-b"]')
        self.assertEqual(self.db.get_value.call_count, 2)

    def test_attachment_must_be_own_unlinked_file_and_message(self):
        self.db.get_value.return_value = types.SimpleNamespace(is_removed=0, remove_date=None)
        message = types.SimpleNamespace(sender_email=self.frappe.session.user, sub_channel=None, chat_channel="room")
        file = types.SimpleNamespace(owner=self.frappe.session.user, attached_to_doctype=None, attached_to_name=None)
        self.frappe.get_doc.side_effect = lambda doc, name: message if doc == "ClefinCode Chat Message" else file
        self.assertIs(self.api.authorize_message_attachment("file", "message"), file)
        file.owner = "bob@example.invalid"
        with self.assertRaises(AccessDenied):
            self.api.authorize_message_attachment("file", "message")
        file.owner = self.frappe.session.user
        file.attached_to_doctype = "Sales Invoice"
        file.attached_to_name = "INV"
        with self.assertRaises(AccessDenied):
            self.api.authorize_message_attachment("file", "message")
        message.sender_email = "bob@example.invalid"
        with self.assertRaises(AccessDenied):
            self.api.authorize_message_attachment("file", "message")

    def test_send_uses_session_and_requires_matching_active_child(self):
        self.db.get_value.side_effect = [
            types.SimpleNamespace(parent_channel="room", chat_status="Open"),
            "Alice",
        ]
        self.db.exists.side_effect = [False, True]
        self.assertEqual(self.api.require_send_access("alice@example.invalid", "room", "sub"), "Alice")
        self.db.get_value.side_effect = [types.SimpleNamespace(parent_channel="other", chat_status="Open")]
        with self.assertRaises(AccessDenied):
            self.api.require_send_access("alice@example.invalid", "room", "sub")
        with self.assertRaises(AccessDenied):
            self.api.require_send_access("bob@example.invalid", "room")

    def test_closed_and_cross_room_topics_rejected(self):
        for row in (types.SimpleNamespace(chat_channel="room", topic_status="Closed"),
                    types.SimpleNamespace(chat_channel="other", topic_status="Open"), None):
            self.db.get_value.side_effect = [
                types.SimpleNamespace(is_removed=0, remove_date=None), row,
            ]
            with self.assertRaises(AccessDenied):
                self.api.require_send_access("alice@example.invalid", "room", topic="topic")

    def test_message_mutations_require_owner_and_membership(self):
        msg = types.SimpleNamespace(sender_email=self.frappe.session.user, only_receive_by=None,
                                    sub_channel=None, chat_channel="room")
        self.frappe.get_doc.return_value = msg
        self.db.get_value.return_value = types.SimpleNamespace(is_removed=0, remove_date=None)
        self.assertIs(self.api.require_message_access("message", own=True), msg)
        msg.sender_email = "bob@example.invalid"
        with self.assertRaises(AccessDenied):
            self.api.require_message_access("message", own=True)
        msg.only_receive_by = "charlie@example.invalid"
        with self.assertRaises(AccessDenied):
            self.api.require_message_access("message")
        msg.only_receive_by = None
        self.db.get_value.return_value = None
        with self.assertRaises(AccessDenied):
            self.api.require_message_access("message")

    def test_forward_wrapper_uses_accessible_source_and_copies_not_relinks(self):
        source = types.SimpleNamespace(sender_email="bob@example.invalid", is_deleted=0,
            content="source file", is_media=1, is_document=0, is_voice_clip=0, is_link=0)
        for version in ("api_1_3_3", "api_1_3_4"):
            p = ROOT / "clefincode_chat/api" / version / "api.py"
            func = next(node for node in ast.parse(p.read_text()).body if isinstance(node, ast.FunctionDef) and node.name == "send")
            func.decorator_list = []
            ns = {"require_send_access": Mock(return_value="Alice"), "require_upload_access": Mock(),
                  "require_message_access": Mock(return_value=source), "_send_internal": Mock(), "cint": int}
            exec(compile(ast.Module(body=[func], type_ignores=[]), str(p), "exec"), ns)
            ns["send"]("client text", "spoofed", "room", "alice@example.invalid", is_forwarded=1,
                       forwarded_from="source", file_id="original-file", attachment="/files/source")
            ns["require_message_access"].assert_called_once_with("source")
            ns["require_upload_access"].assert_called_once_with(None, None)
            kw = ns["_send_internal"].call_args.kwargs
            self.assertEqual(kw["content"], "source file")
            self.assertEqual(kw["user"], "Alice")
            self.assertEqual(kw["is_media"], 1)
            self.assertIsNone(kw["attachment"])
            self.assertIsNone(kw["file_id"])
            source.is_media = 0
            source.content = "source text"
            ns["send"]("client text", "spoofed", "room", "alice@example.invalid",
                       is_forwarded=1, forwarded_from="source")
            self.assertEqual(ns["_send_internal"].call_args.kwargs["content"], "source text")
            source.is_media = 1
            source.content = "source file"


class SQLSourceTests(unittest.TestCase):
    def test_tuple_placeholder_count(self):
        checked = 0
        for path in (ROOT / "clefincode_chat/api").glob("*/api.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if not isinstance(node, ast.Call) or ast.unparse(node.func) != "frappe.db.sql" or len(node.args) < 2:
                    continue
                query, params = node.args[:2]
                if isinstance(query, ast.Constant) and isinstance(query.value, str) and isinstance(params, ast.Tuple):
                    n = len(re.findall(r"(?<!%)%s", query.value))
                    if n:
                        self.assertEqual(n, len(params.elts), (str(path), node.lineno))
                        checked += 1
        self.assertGreater(checked, 100)


if __name__ == "__main__":
    unittest.main()
