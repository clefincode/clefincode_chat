const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const portal = fs.readFileSync(path.join(__dirname, "../clefincode_chat/public/js/components/chat_portal_space.js"),"utf8")
  .replace(/^import\s*\{[\s\S]*?\}\s*from\s*["'][^"']+["'];\s*/,"")
  .replace("export default class ChatPortalSpace","class ChatPortalSpace");

function fixture() {
  const calls=[];
  const events=new Map();
  const context=vm.createContext({frappe:{
    call:async req=>{calls.push(req);return {message:[{message_name:"verified-message"}]};},
    realtime:{on:(room,handler)=>events.set(room,handler)}
  },scroll_to_bottom:()=>{}});
  vm.runInContext(portal+"\nthis.Portal=ChatPortalSpace;",context);
  const obj=Object.create(context.Portal.prototype);
  Object.assign(obj,{profile:{room:"room",token:"credential"},messageCache:new Map(),pendingReplies:[],
    $chatbot_container:{},setup_messages:async rows=>{obj.rows=rows;}});
  return {obj,calls,events,context};
}

test("portal GET-like calls, send and reaction carry room proof",async()=>{
  const {obj,calls,context}=fixture();
  await vm.runInContext('get_messages("room","credential")',context);
  await vm.runInContext('get_respondent_user("room","credential")',context);
  await vm.runInContext('send_message({room:"room",token:"credential",content:"hello"})',context);
  await obj.saveReaction("message","👍");
  for(const call of calls) assert.equal(call.args.token,"credential");
});
test("shared socket payload is ignored; hint triggers authorized state reload",async()=>{
  const {obj,calls,events}=fixture();
  obj.setup_socket();
  assert.equal(events.size,1);
  events.get("room")({realtime_type:"send_message",content:"untrusted"});
  assert.equal(calls.length,0);
  events.get("room")({realtime_type:"portal_refresh"});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls.length,1);
  assert.equal(calls[0].args.token,"credential");
  assert.equal(calls[0].args.room,"room");
  assert.equal(obj.rows[0].message_name,"verified-message");
});
