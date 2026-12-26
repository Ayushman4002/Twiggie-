const { chromium }=require('playwright');
(async()=>{
const browser=await chromium.launch({headless:true});
const page=await browser.newPage({viewport:{width:1440,height:900}});
const errors=[];page.on('pageerror',e=>errors.push(e.message));
let profile={id:'test-user',city:'Delhi',address:'',budget:500,diet:'veg',allergens:[]};
let cart={cart_id:'test-cart',version:1,items:[],total_amount:0};
let history=[],orders=[],id='42ae3457-cd26-42f6-a587-db6c13f09a1b';
const dish={dish_id:'D1',name:'Gulab Jamun',restaurant_id:'R1',quantity:1,unit_price:100,subtotal:100};
await page.route('**/api/**',async route=>{
 const req=route.request(),p=new URL(req.url()).pathname,method=req.method();
 const respond=v=>route.fulfill({json:v});
 if(p==='/api/auth/login')return respond({token:'test'});
 if(p==='/api/auth/profile'){if(method==='PATCH')profile={...profile,...req.postDataJSON()};return respond(profile);}
 if(p==='/api/cart')return respond(cart);
 if(p==='/api/orders')return respond(orders);
 if(p.startsWith('/api/orders/'))return respond(orders[0]||{});
 if(p==='/api/chat/history')return respond(history.map(c=>({id:c.id,title:c.title})));
 if(p.startsWith('/api/chat/history/'))return respond(history.find(c=>c.id===p.split('/').pop()));
 if(p==='/api/chat/stream'){
   let {message,conversation_id}=req.postDataJSON();const cid=conversation_id||id;
   let reply='',finish={},events=[{type:'conversation',conversation_id:cid}];
   if(message==='yes'){orders=[{order_id:'o1',status:'PLACED',total_amount:100}];events.push({type:'tool_result',tool:'place_order',result:orders[0]});cart={...cart,items:[],total_amount:0};reply='**Order placed successfully!**\n\nThis is a simulated order. No payment has been processed.';}
   else if(message.includes('Preview')){reply='**Review order**\n\nTotal ₹100';finish.awaiting_confirmation=true;}
   else{cart={...cart,items:[dish],total_amount:100};events.push({type:'tool_call',tool:'add_to_cart',arguments:{dish_id:'D1'}},{type:'tool_result',tool:'add_to_cart',result:cart});reply='| Dish | Price |\n|---|---:|\n| Gulab Jamun | ₹100 |';}
   const item=history.find(c=>c.id===cid)||{id:cid,title:message,messages:[]};
   item.messages.push({role:'user',content:message},{role:'assistant',content:reply});if(!history.includes(item))history.push(item);
   events.push({type:'final',conversation_id:cid,reply,awaiting_confirmation:false,history_saved:true,...finish});
   return route.fulfill({status:200,contentType:'text/event-stream',body:events.map(e=>'data: '+JSON.stringify(e)+'\n\n').join('')});
 }
 return respond({});
});
await page.goto(process.env.WEB_URL || 'http://127.0.0.1:5173/');
await page.getByLabel('Email',{exact:true}).fill('test@example.com');
await page.getByLabel('Password',{exact:true}).fill('password123');
await page.getByRole('button',{name:'Sign in',exact:true}).click();
await page.getByText("What's cooking?").waitFor();

await page.getByRole('textbox',{name:'Message Genie'}).fill('Add Gulab Jamun');
await page.getByRole('button',{name:'Send message'}).click();
await page.locator('.markdown-response table').waitFor();
if(await page.locator('.trace').getAttribute('open')!==null)throw Error('Trace auto-open');
await page.getByRole('button',{name:'Checkout'}).click();
await page.getByLabel('Delivery address',{exact:true}).fill('Test house, Delhi');
await page.getByRole('button',{name:'Save address & review order'}).click();
await page.getByRole('button',{name:'Confirm order'}).click();
await page.getByText('Order placed successfully!').waitFor();
await page.getByRole('button',{name:'New chat',exact:true}).click();
await page.getByText("What's cooking?").waitFor();
await page.getByRole('button',{name:'Add Gulab Jamun',exact:true}).click();
await page.getByText('Order placed successfully!').waitFor();
if(errors.length)throw Error(errors.join(';'));
console.log('Browser mock workflow passed: login, markdown, cart, address, confirmation, simulated success, saved chat.');
await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
