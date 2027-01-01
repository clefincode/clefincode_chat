"""Prevent server-only helpers from becoming remotely callable."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class InternalHelperTests(unittest.TestCase):
    def test_server_only_methods_are_not_whitelisted(self):
        files = {
            'clefincode_chat/utils/fcm_notifications.py': (
                'send_notification_via_firebase', 'send_notification_log_via_firebase'),
            'clefincode_chat/clefincode_chat/doctype/clefincode_notification/clefincode_notification.py': ('pdf',),
        }
        for path, names in files.items():
            functions = {n.name: n for n in ast.parse((ROOT / path).read_text()).body if isinstance(n, ast.FunctionDef)}
            for name in names:
                with self.subTest(name=name):
                    self.assertIn(name, functions)
                    self.assertFalse(any('whitelist' in ast.unparse(d) for d in functions[name].decorator_list))
