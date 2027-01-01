"""Isolated behavioral checks for selected reviewed PRs. No live service calls."""
import ast, contextlib, io, pathlib, sys
from html import escape
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
ROOT=pathlib.Path(sys.argv[1]).resolve() if len(sys.argv)>1 else pathlib.Path(__file__).resolve().parents[1]
def load(path,name,ns):
 tree=ast.parse((ROOT/path).read_text()); node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name); node.decorator_list=[]; exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),ns); return ns[name]
def run():
 ns={"frappe":NS(db=Mock(),get_doc=Mock()),"requests":Mock()}
 fn=load("clefincode_chat/setup/after_migrate.py","after_migrate",ns)
 ns["frappe"].db.get_single_value.return_value=0
 fn(); ns["requests"].get.assert_not_called()
 ns["frappe"].db.get_single_value.return_value=1
 ns["requests"].get.side_effect=TimeoutError(); fn(); assert ns["requests"].get.call_args.kwargs["timeout"]==10
 ns["requests"].get.side_effect=None
 ns["requests"].get.return_value=NS(status_code=200,json=lambda:{"message":{"firebase_server_key":"synthetic-test-key"}})
 fn(); doc=ns["frappe"].get_doc.return_value
 assert doc.firebase_server_key=="synthetic-test-key"; doc.save.assert_called_once_with(ignore_permissions=True); ns["frappe"].db.commit.assert_called_once()
 print("PASS #121 migration disabled, timeout, success")
 ns={"shutil":Mock()}
 fn=load("clefincode_chat/setup/install.py","check_ffmpeg",ns)
 ns["shutil"].which.return_value=None
 with contextlib.redirect_stdout(io.StringIO()) as out: fn()
 assert "FFmpeg is not installed" in out.getvalue()
 ns["shutil"].which.return_value="/usr/bin/ffmpeg"
 with contextlib.redirect_stdout(io.StringIO()) as out: fn()
 assert "not installed" not in out.getvalue()
 calls={name:Mock() for name in ("ensure_contact_custom_fields","create_roles","create_users_profiles","check_ffmpeg","add_default_limited_roles")}
 load("clefincode_chat/setup/install.py","after_install",calls)()
 for mock in calls.values():
  if isinstance(mock,Mock): mock.assert_called_once()
 assert "ffmpeg" in (ROOT/'pyproject.toml').read_text()
 print("PASS #109 FFmpeg detection and install hook, no sudo/apt")
 fn=load("clefincode_chat/utils/utils.py","get_meta_send_error_content",{"escape_html":escape,"META_OUTSIDE_WINDOW_SUBCODES":(2018278,2534022)})
 r=Mock(); r.json.return_value={"error":{"code":10,"error_subcode":2018278}}; assert "24 hours" in fn(r)
 r.json.return_value={"error":{"message":"<script>alert(1)</script>"}}; assert "<script>" not in fn(r) and "&lt;script&gt;" in fn(r)
 r.json.return_value=[]; r.reason="Bad Gateway"; assert "Bad Gateway" in fn(r)
 frappe=Mock(); send=Mock(); docs=[NS(name="first"),NS(name="second")]
 messages=[NS(file_id="file",sender_email="sender",file_type="image",content="photo",is_voice_clip=0,is_screenshot=0),NS(file_id=None,sender_email="sender",file_type="text",content="text",is_voice_clip=0,is_screenshot=0)]
 frappe.get_doc.side_effect=[NS(last_responder_user="agent"),*messages]; frappe.db.get_value.return_value="/files/photo.jpg"
 fn=load("clefincode_chat/webhook.py","resend_pending_messages",{"frappe":frappe,"process_whatsapp_message":send})
 fn("channel",docs,"gateway","customer")
 assert len(send.call_args_list)==2 and send.call_args_list[0].args[7]=="/files/photo.jpg" and send.call_args_list[1].args[7] is None and send.call_args_list[1].args[-1]=={}
 print("PASS #122 provider error and resend")
 ns={ "frappe":Mock(), "log_webhook":Mock(), "extract_messages":Mock(), "get_sender_info":Mock(), "traceback":Mock()}
 ns["frappe"].request.method="POST"; ns["frappe"].local.form_dict={}
 fn=load("clefincode_chat/webhook.py","handle",ns)
 for message in ([],[{"status":"delivered"}]):
  ns["extract_messages"].return_value=message; fn(); ns["get_sender_info"].assert_not_called(); ns["frappe"].log_error.assert_not_called()
 print("PASS #122 no empty or status webhook processed")
 def throw(message): raise RuntimeError(message)
 for name in ("build_recipients_list","build_instagram_recipients_list","build_messenger_recipients_list","build_telegram_recipients_list"):
  ns={"frappe":NS(throw=throw),"choose_user_to_respond":Mock(return_value=None)}
  fn=load("clefincode_chat/webhook.py",name,ns)
  try: fn("profile",NS(name="gateway"),"sender")
  except RuntimeError as e: assert "No responder" in str(e)
  else: raise AssertionError("without responder, must abort")
 print("PASS #122 four support profiles refuse missing responder")
 ns={"frappe":Mock(), "get_decrypted_password":Mock(), "requests":Mock(), "traceback":Mock()}
 ns["frappe"].throw.side_effect=RuntimeError("ambiguous"); ns["frappe"].get_all.return_value=["botA","botB"]
 fn=load("clefincode_chat/api/api_1_3_1/api.py","send_telegram_message",ns)
 try: fn("test","hello")
 except Exception: pass
 ns["get_decrypted_password"].assert_not_called(); ns["requests"].post.assert_not_called(); ns["frappe"].throw.assert_called_once()
 print("PASS #122 legacy multi-bot ambiguity refuses outbound")
 fn=load("clefincode_chat/utils/utils.py","build_meta_body_parameters",{"frappe":NS(throw=throw)})
 assert fn("<p>{{2}} {{1}} {{1}}</p>", '{"2":"Second","1":0}')==[{"type":"text","text":"0"},{"type":"text","text":"Second"}]
 assert fn("No args",None)==[]
 try: fn("{{1}} {{2}}",{"1":"A"})
 except RuntimeError: pass
 else: raise AssertionError("missing parameter accepted")
 assert fn("{{1}} {{2}}",["A","B"])[1]["text"]=="B"
 print("PASS #125 numbered body params")
if __name__=="__main__": run()
