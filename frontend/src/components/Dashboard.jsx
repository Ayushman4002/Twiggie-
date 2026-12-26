import { useEffect, useRef, useState } from 'react';
import { ArrowUp, Check, CircleAlert, LoaderCircle, LogOut, MapPin, MessageCircle, Plus, Settings2, ShoppingBag, Sparkles, X, UtensilsCrossed } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Brand, GenieMark } from './Brand.jsx';
import Cart from './Cart.jsx';
import ToolTrace from './ToolTrace.jsx';
import ProfileSettings from './ProfileSettings.jsx';
import { api, streamChat } from '../lib/api.js';
import { emptyCart, makeId, dietName } from '../lib/format.js';

const suggestions = [
  { emoji:'🍛', title:'Spicy & satisfying', text:'Recommend spicy vegetarian food under ₹300.' },
  { emoji:'🥗', title:'Light & fresh', text:'Find a light meal that fits my dietary preferences.' },
  { emoji:'🍨', title:'Something sweet', text:'Show me delicious desserts under ₹200.' },
  { emoji:'🥘', title:'Ready in 30 minutes', text:'Find a meal that can arrive in 30 minutes.' },
];

function MessageText({ text }) {
  return <div className="markdown-response"><ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml
    components={{table:({children})=><div className="markdown-table-wrapper"><table>{children}</table></div>,
      img:()=>null,a:({children})=><span>{children}</span>}}>{String(text||'')}</ReactMarkdown></div>;
}

export default function Dashboard({ token, profile, onLogout, onProfileUpdate }) {
  const [messages,setMessages]=useState([]);
  const [history,setHistory]=useState([]);
  const [input,setInput]=useState('');
  const [busy,setBusy]=useState(false);
  const [awaiting,setAwaiting]=useState(false);
  const [settings,setSettings]=useState(null);
  const [cart,setCart]=useState(emptyCart);
  const [syncing,setSyncing]=useState(false);
  const [cartError,setCartError]=useState('');
  const [orders,setOrders]=useState([]);
  const [selectedOrder,setSelectedOrder]=useState(null);
  const [mobileCart,setMobileCart]=useState(false);
  const [notice,setNotice]=useState('');
  const [activeChat,setActiveChat]=useState('');
  const conversation=useRef(null), running=useRef(false), cartRunning=useRef(false);
  const controller=useRef(null), bottom=useRef(null), activeMounted=useRef(true);

  const quantity=cart.items?.reduce((n,item)=>n+item.quantity,0)||0;
  function handleError(e) {
    if(e?.status===401){onLogout('Your session expired. Sign in again.');return true;}
    return false;
  }
  async function refreshCart(){
    if(cartRunning.current)return;
    cartRunning.current=true;setSyncing(true);setCartError('');
    try{const c=await api.cart(token);if(activeMounted.current)setCart(c||emptyCart());}
    catch(e){if(!handleError(e)&&activeMounted.current)setCartError(e.message);}
    finally{cartRunning.current=false;if(activeMounted.current)setSyncing(false);}
  }
  async function refreshHistory(){
    try{const rows=await api.history(token);if(activeMounted.current)setHistory(rows);}
    catch(e){if(!handleError(e)&&activeMounted.current)setNotice('Could not load saved chats.');}
  }
  async function refreshOrders(){
    try{const rows=await api.orders(token);if(activeMounted.current)setOrders(rows);}
    catch(e){handleError(e);}
  }
  useEffect(()=>{
    activeMounted.current=true;refreshCart();refreshHistory();refreshOrders();
    return()=>{activeMounted.current=false;controller.current?.abort();};
  },[token]);
  useEffect(()=>{bottom.current?.scrollIntoView({behavior:busy?'auto':'smooth',block:'end'});},[messages,busy,awaiting]);
  function updateAssistant(id,patch){setMessages(prev=>prev.map(m=>m.id===id?{...m,...patch}:m));}
  function upsertOrder(result,select=true){
    if(!result?.order_id)return;
    setOrders(prev=>prev.some(o=>o.order_id===result.order_id)?prev.map(o=>o.order_id===result.order_id?{...o,...result}:o):[result,...prev]);
    if(select)setSelectedOrder(result.order_id);
  }
  const chosen=orders.find(o=>o.order_id===selectedOrder)||orders[0];
  useEffect(()=>{
    if(!chosen?.order_id||['DELIVERED','CANCELLED'].includes(chosen.status))return;
    const aborter=new AbortController();let inFlight=false;
    async function poll(){if(inFlight)return;inFlight=true;try{const r=await api.track(token,chosen.order_id,aborter.signal);if(!aborter.signal.aborted)upsertOrder(r,false);}catch(e){if(e.name!=='AbortError')handleError(e);}finally{inFlight=false;}}
    poll();const timer=setInterval(poll,5000);return()=>{clearInterval(timer);aborter.abort();};
  },[token,chosen?.order_id,chosen?.status]);

  async function send(raw){
    const message=String(raw).trim();
    if(!message||running.current||cartRunning.current)return;
    running.current=true;setBusy(true);setAwaiting(false);setInput('');setNotice('');
    const userId=makeId(),assistantId=makeId(),aborter=new AbortController();controller.current=aborter;
    setMessages(prev=>[...prev,{id:userId,role:'user',content:message},{id:assistantId,role:'assistant',content:'',loading:true,trace:[]}]);
    let trace=[],finalReceived=false,nextSettings=null;
    try{
      await streamChat(token,message,conversation.current,event=>{
        if(event.type==='conversation'){conversation.current=event.conversation_id;setActiveChat(event.conversation_id);}
        else if(event.type==='tool_call'||event.type==='tool_result'){
          trace=[...trace,event];
          if(event.type==='tool_result'&&event.result&&!event.result.error){
            if(['view_cart','add_to_cart'].includes(event.tool)&&Array.isArray(event.result.items))setCart(event.result);
            if(['place_order','track_order','cancel_order'].includes(event.tool))upsertOrder(event.result);
          }
        }else if(event.type==='final'){
          finalReceived=true;conversation.current=event.conversation_id||conversation.current;setActiveChat(conversation.current);
          setAwaiting(event.awaiting_confirmation===true);
          updateAssistant(assistantId,{content:event.reply||'Please try again.',loading:false,trace});
          if(event.history_saved===false)setNotice('This reply could not be saved to history.');
          if(event.needs_city)nextSettings={mode:'city',resume:message};
          if(event.needs_address)nextSettings={mode:'checkout'};
        }else if(event.type==='error')throw new Error(event.message||'Request failed.');
      },aborter.signal);
      if(!finalReceived)throw new Error('The response was interrupted.');
    }catch(e){
      if(e.name!=='AbortError'&&!handleError(e)&&activeMounted.current)updateAssistant(assistantId,{loading:false,content:'I could not complete that request. Please check your cart or order status before trying again.',error:true,trace});
    }finally{
      if(controller.current===aborter)controller.current=null;
      if(activeMounted.current){await refreshCart();await refreshHistory();if(nextSettings)setSettings(nextSettings);setBusy(false);}
      running.current=false;
    }
  }
  async function openChat(id){
    if(running.current||cartRunning.current)return;
    running.current=true;setBusy(true);
    try{
      const c=await api.conversation(token,id);
      conversation.current=c.id;setActiveChat(c.id);
      setMessages(c.messages.map(m=>({...m,id:makeId(),loading:false,trace:[]})));
      setAwaiting(false);setInput('');setNotice('');
    }catch(e){if(!handleError(e))setNotice(e.message);}
    finally{running.current=false;setBusy(false);}
  }
  function newChat(){
    if(running.current)return;
    conversation.current=null;setActiveChat('');setMessages([]);setAwaiting(false);setInput('');setNotice('');
  }
  async function editCart(action){
    if(running.current||cartRunning.current)return;
    cartRunning.current=true;setSyncing(true);setCartError('');
    try{setCart(await action()||emptyCart());setAwaiting(false);}
    catch(e){if(!handleError(e))setCartError(e.message);}
    finally{cartRunning.current=false;setSyncing(false);}
  }
  function review(){
    setMobileCart(false);
    if(!profile.address?.trim())setSettings({mode:'checkout'});
    else send('Preview my current cart for ordering.');
  }
  function saved(updated){
    const mode=settings?.mode,resume=settings?.resume;
    onProfileUpdate(updated);setSettings(null);setAwaiting(false);
    if(mode==='checkout')send('Preview my current cart for ordering.');
    else if(mode==='city'&&resume)send(resume);
    else {setNotice('Preferences updated. Review your cart before confirming.');refreshCart();}
  }
  const ready=!busy&&!syncing&&!settings;
  return <div className="dashboard">
    <aside className="sidebar">
      <Brand/>
      <button className="new-chat" disabled={busy} onClick={newChat}><Plus size={19}/> New chat</button>
      <div className="chat-history">
        <div className="nav-label">Recent chats</div>
        {history.length===0&&<small className="muted">Your chats will appear here.</small>}
        {history.map(c=><button key={c.id} disabled={busy} className={'history-item '+(activeChat===c.id?'active':'')} onClick={()=>openChat(c.id)}><MessageCircle size={16}/><span>{c.title}</span></button>)}
      </div>
      <div className="sidebar-bottom">
        <button className="nav-item" disabled={!ready} onClick={()=>setSettings({mode:'preferences'})}><Settings2 size={18}/> Preferences</button>
        <button className="nav-item" disabled={busy} onClick={()=>onLogout()}><LogOut size={18}/> Sign out</button>
      </div>
    </aside>
    <main className="chat-main">
      <header className="chat-header">
        <div className="header-title"><GenieMark size={22}/><div><h1>Genie</h1><small>Your food assistant</small></div></div>
        <div className="header-actions">
          <select className="mobile-history" aria-label="Previous conversations" disabled={busy} value={activeChat} onChange={e=>e.target.value?openChat(e.target.value):newChat()}><option value="">New chat</option>{history.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}</select>
          <button className="location-button" disabled={!ready} onClick={()=>setSettings({mode:'city'})}><MapPin size={17}/>{profile.city||'Choose city'}</button>
          <button className="mobile-settings icon-button" disabled={!ready} onClick={()=>setSettings({mode:'preferences'})} aria-label="Preferences"><Settings2 size={20}/></button>
          <button className="mobile-cart-toggle icon-button" onClick={()=>setMobileCart(true)} aria-label="Open cart"><ShoppingBag size={21}/><b>{quantity}</b></button>
          <button className="mobile-logout icon-button" disabled={busy} onClick={()=>onLogout()} aria-label="Sign out"><LogOut size={19}/></button>
        </div>
      </header>
      <div className="chat-scroll">
        {!messages.length?<section className="welcome">
          <div className="welcome-mark"><UtensilsCrossed size={40} strokeWidth={1.7}/></div>
          <h2>What's cooking?</h2><p>Tell me what you're craving. I'll find the right meal for your taste, budget and dietary needs.</p>
          <div className="suggestions">{suggestions.map(s=><button key={s.title} className="suggestion-card" disabled={!ready} onClick={()=>send(s.text)}><span className="food-emoji">{s.emoji}</span><span><strong>{s.title}</strong><small>{s.text}</small></span></button>)}</div>
          <div className="welcome-pref"><span>{dietName(profile.diet)}</span>{profile.allergens?.length>0&&<span>Avoiding {profile.allergens.join(', ')}</span>}</div>
        </section>:<div className="message-list">{messages.map(m=><div key={m.id} className={'message '+m.role}>
          {m.role==='assistant'&&<GenieMark size={18}/>}
          <div className="message-body"><div className="sender">{m.role==='user'?'You':'Genie'}</div>
          {m.loading?<div className="thinking"><span/><span/><span/><small>Finding the right options…</small></div>:<div className={'bubble '+(m.error?'error-bubble':'')}>{m.role==='assistant'?<MessageText text={m.content}/>:<div className="message-text">{m.content}</div>}</div>}
          {!m.loading&&!!m.trace?.length&&<ToolTrace events={m.trace} active={false}/>}</div>
        </div>)}</div>}
        <div ref={bottom}/>
      </div>
      <div className="composer-container">
        {notice&&<div className="info-notice" role="status"><CircleAlert size={16}/>{notice}<button className="icon-button" onClick={()=>setNotice('')} aria-label="Dismiss"><X size={15}/></button></div>}
        {awaiting&&<div className="approval-bar"><div><strong>Ready to confirm?</strong><small>Review cart, address and total above.</small></div><button className="secondary-button" disabled={!ready} onClick={()=>send('no')}>Decline</button><button className="primary-button approval-yes" disabled={!ready} onClick={()=>send('yes')}><Check size={17}/> Confirm order</button></div>}
        <form className="composer" onSubmit={e=>{e.preventDefault();send(input);}}><textarea rows={2} placeholder="What would you like to eat?" aria-label="Message Genie" value={input} maxLength={3000} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send(input);}}}/><div className="composer-actions"><span><Sparkles size={15}/> Genie</span><button className="send-button" type="submit" disabled={!input.trim()||!ready} aria-label="Send message">{busy?<LoaderCircle size={20} className="spin"/>:<ArrowUp size={22}/>}</button></div></form>
        <div className="composer-note">Simulated food delivery · No payments processed</div>
      </div>
    </main>
    {mobileCart&&<button className="cart-backdrop" aria-label="Close cart" onClick={()=>setMobileCart(false)}/>}
    <div className={'cart-shell '+(mobileCart?'cart-open':'')}>
      <button className="mobile-cart-close icon-button" onClick={()=>setMobileCart(false)} aria-label="Close cart"><X size={22}/></button>
      <Cart profile={profile} cart={cart} syncing={syncing} locked={busy||!!settings} error={cartError} onRefresh={refreshCart} onChange={(id,q)=>editCart(()=>api.update(token,id,q))} onRemove={id=>editCart(()=>api.remove(token,id))} onClear={()=>window.confirm('Clear your cart?')&&editCart(()=>api.clear(token))} onReview={review} orders={orders} selectedOrder={selectedOrder} setSelectedOrder={setSelectedOrder} onCancelOrder={id=>window.confirm('Cancel this order?')&&send('Cancel order '+id)}/>
    </div>
    {settings&&<ProfileSettings token={token} profile={profile} mode={settings.mode} onClose={()=>setSettings(null)} onSave={saved}/>}
  </div>;
}
