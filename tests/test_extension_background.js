const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const state = new Map();
const tabs = new Map();
let listener, removed, nextId = 8;
const chrome = {
  runtime: {onMessage:{addListener(fn){listener=fn}}},
  tabs: {
    onRemoved:{addListener(fn){removed=fn}},
    async create(options){assert.equal(options.url,'about:blank');const id=nextId++;tabs.set(id,options);return {id}},
    async update(id,options){tabs.set(id,options)},
    async remove(id){tabs.delete(id)},
    async sendMessage(id,msg){assert(tabs.has(id));assert.equal(msg.type,'RETRY_FILL')}
  },
  webNavigation: {async getAllFrames({tabId}) {
    assert.equal(tabId, 8);
    return [
      {frameId:0,url:'https://www.portronics.com/pages/warranty-registration'},
      {frameId:4,url:'https://portronics.net/warranty/index.php'}
    ];
  }},
  storage:{session:{
    async set(entries){for(const [k,v] of Object.entries(entries))state.set(k,v)},
    async get(k){return {[k]:state.get(k)}},
    async remove(k){state.delete(k)}
  }}
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../claimora-autofill/background.js'),'utf8'),
 {chrome,URL,Date,Set,Error,String,Array,Object});
function send(msg,sender){return new Promise(resolve=>listener(msg,sender,resolve))}
const dashboard={url:'http://127.0.0.1:5000/dashboard',tab:{id:3},frameId:0};
(async()=>{
 const data={product_name:'Sample Camera', customer_email:'example@example.test'};
 assert.equal((await send({type:'OPEN_BRAND_PAGE',url:'https://brand.example/register',data},dashboard)).ok,true);
 const tab={id:8};
 const home={url:'https://brand.example/register',tab,frameId:0};
 assert.equal((await send({type:'GET_PENDING_DATA'},home)).data.product_name,'Sample Camera');
 assert.equal((await send({type:'GET_PENDING_DATA'},{url:'https://www.brand.example/warranty',tab,frameId:0})).data.product_name,'Sample Camera');
 assert.equal((await send({type:'GET_PENDING_DATA'},{url:'https://brand.example/form',tab,frameId:1})).data.product_name,'Sample Camera');
 const redirect={url:'https://register.other.example/form',tab,frameId:0};
 const gated=await send({type:'GET_PENDING_DATA'},redirect);
 assert.equal(gated.needsApproval,true);
 assert.equal(gated.data,undefined);
 assert.equal(await send({type:'GET_PENDING_DATA'},{...redirect,frameId:1}),null);
 assert.equal((await send({type:'AUTHORIZE_SITE'},{...redirect,frameId:1})).ok,false);
 assert.equal((await send({type:'AUTHORIZE_SITE'},redirect)).ok,true);
 assert.equal((await send({type:'GET_PENDING_DATA'},redirect)).data.product_name,'Sample Camera');
 assert.equal((await send({type:'FILL_FRAMES'},redirect)).ok,true);
 // On Portronics, the registration form belongs to a different-origin iframe.
 const embedded={url:'https://portronics.net/warranty/index.php',tab:{id:8},frameId:4};
 assert.equal((await send({type:'GET_PENDING_DATA'},embedded)),null);
 // Only the top-level site can approve an iframe after a user click.
 const frameGrant=await send({type:'AUTHORIZE_EMBEDDED_ORIGINS',origins:['https://portronics.net']},home);
 assert.equal(frameGrant.ok,true);
 assert.equal((await send({type:'GET_PENDING_DATA'},embedded)).data.product_name,'Sample Camera');
 const badGrant=await send({type:'AUTHORIZE_EMBEDDED_ORIGINS',origins:['https://unknown.example']},home);
 assert.equal(badGrant.ok,false);
 assert.equal(await send({type:'GET_PENDING_DATA'},{url:'https://brand.example',tab:{id:99},frameId:0}),null);
 assert.equal((await send({type:'CLEAR_PENDING_DATA'},redirect)).ok,true);
 assert.equal(await send({type:'GET_PENDING_DATA'},home),null);
 assert.equal((await send({type:'OPEN_BRAND_PAGE',url:'http://unsafe.example',data},dashboard)).ok,false);
 assert.equal((await send({type:'OPEN_BRAND_PAGE',url:'https://brand.example',data},
   {url:'https://untrusted.example/dashboard',tab:{id:4},frameId:0})).ok,false);
 removed(8);
 console.log('PASS: dashboard handoff, www redirects, approved iframe, domain consent, isolation and cleanup');
})().catch(err=>{console.error(err);process.exit(1)});
