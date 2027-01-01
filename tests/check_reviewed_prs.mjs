import assert from 'node:assert/strict';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
const root = process.argv[2] || fileURLToPath(new URL('..', import.meta.url));
const source = fs.readFileSync(root+'/clefincode_chat/public/js/components/erpnext_chat_space.js','utf8');
const attach = source.slice(source.indexOf('me.$chat_space.off("click.chat_attach"'), source.indexOf('if (!me.chat_topic_space) {',source.indexOf('me.$chat_space.off("click.chat_attach"')));
const handlers = []; let clicks=0, uploads=0, sent=[];
const me={
 $chat_space:{off(name,selector) { for(let i=handlers.length-1;i>=0;i--) if(handlers[i].name===name && handlers[i].selector===selector) handlers.splice(i,1)},on(name,selector,fn){handlers.push({name,selector,fn})}},
 closePlusMenu(){}, is_disk:false, $chat_actions:{find(){return {click(){clicks++;}}}},
 handle_send_message(...args){sent.push(args)}
};
const frappe={ui:{FileUploader:class {constructor(opts){uploads++; opts.on_success({file_url:'/files/file',file_name:'file',name:'file-id'})}}}};
const register = new Function('me','frappe',attach);
register(me,frappe);register(me,frappe);
assert.equal(handlers.length,1);
handlers[0].fn({preventDefault(){},stopPropagation(){}}); assert.equal(clicks,1);
me.is_disk=true; handlers[0].fn({preventDefault(){},stopPropagation(){}}); assert.equal(uploads,1);assert.deepEqual(sent,[['/files/file','file','file-id']]);
console.log('PASS #111 repeat registration preserves one click and one desk uploader');
const method=source.slice(source.indexOf('  upload_file(file) {'),source.indexOf('  setup_voice_clip_event()',source.indexOf('  upload_file(file) {')));
let requests=[];
class FakeXHR {
 static DONE=4;
 upload={addEventListener(){}};
 addEventListener() {}
 open(...args){this.route=args}
 setRequestHeader(){}
 send(data){requests.push({data,xhr:this})}
}
class FakeFormData { entries={}; append(key,val){this.entries[key]=val} }
const uploadFactory=new Function('frappe','XMLHttpRequest','FormData','show_overlay','hide_overlay','__','return class {'+method+'}');
const Upload=uploadFactory({csrf_token:'test',throw(m){throw Error(m)}},FakeXHR,FakeFormData,()=>{},()=>{},x=>x);
const chat=new Upload(); chat.profile={room:'channel-not-message'};let dispatched=[];
chat.handle_send_message=(...args)=>dispatched.push(args);
chat.upload_file({file_obj:{},name:'sample'});
assert.equal(requests.length,1);
const {data,xhr}=requests[0];
assert.ok(!('doctype' in data.entries)&&!('docname' in data.entries));
assert.deepEqual(dispatched,[]);
xhr.readyState=4;xhr.status=200;xhr.responseText=JSON.stringify({message:{doctype:'File',file_url:'/files/sample',file_name:'sample',name:'F-1'}});xhr.onreadystatechange();
assert.deepEqual(dispatched,[['/files/sample','sample','F-1']]);
console.log('PASS #112 no invalid File link before upload, sends file ID only after successful response; actual message-link persistence requires server fixture');
