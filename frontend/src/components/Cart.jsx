import { ShoppingBag, Minus, Plus, Trash2, PackageCheck, LoaderCircle, RefreshCw, MapPin, CheckCircle2, Truck, XCircle, Utensils } from 'lucide-react';
import { orderStages, rupees, titleCase } from '../lib/format.js';

export default function Cart({ profile, cart, syncing, locked, error, onChange, onRemove, onClear, onRefresh, onReview, orders, selectedOrder, setSelectedOrder, onCancelOrder }) {
  const items=cart.items || [];
  const quantity=items.reduce((sum,item)=>sum+item.quantity,0);
  const order=orders.find(o=>o.order_id===selectedOrder) || orders[0];
  const stage=orderStages.indexOf(order?.status);
  return <aside className="cart-panel">
    <div className="cart-header"><div className="section-title"><ShoppingBag size={20}/><h2>Your cart</h2><span className="count-pill">{quantity}</span></div><button className="icon-button" type="button" onClick={onRefresh} disabled={syncing||locked} title="Refresh cart" aria-label="Refresh cart">{syncing?<LoaderCircle size={17} className="spin"/>:<RefreshCw size={17}/>}</button></div>
    {error && <p className="cart-error" role="alert">{error}</p>}
    <div className="cart-address"><MapPin size={17}/><div><strong>{profile.city || 'City not selected'}</strong><small>{profile.address || 'Address at checkout'}</small></div></div>
    {!items.length ? <div className="cart-empty"><span className="empty-icon"><ShoppingBag size={29}/></span><h3>Nothing in your cart yet</h3><p>Ask Genie to find a dish and add it to your cart.</p></div> :
      <div className="cart-items">{items.map(item=><article className="cart-item" key={item.dish_id}>
        <div className="item-glyph"><Utensils size={15} aria-hidden="true"/></div>
        <div className="item-main"><strong>{item.name}</strong><small>{rupees(item.unit_price)} each</small>
          <div className="item-controls">
            <div className="stepper"><button type="button" disabled={locked||syncing||item.quantity<=1} onClick={()=>onChange(item.dish_id,item.quantity-1)} aria-label={'Decrease '+item.name}><Minus size={14}/></button><span>{item.quantity}</span><button type="button" disabled={locked||syncing||item.quantity>=100} onClick={()=>onChange(item.dish_id,item.quantity+1)} aria-label={'Increase '+item.name}><Plus size={14}/></button></div>
            <button type="button" className="delete-button" disabled={locked||syncing} onClick={()=>onRemove(item.dish_id)} aria-label={'Remove '+item.name}><Trash2 size={15}/></button>
          </div>
        </div>
        <strong className="item-price">{rupees(item.subtotal)}</strong>
      </article>)}</div>}
    <div className="cart-summary">
      <div className="total-row"><span>Item total</span><strong>{rupees(cart.total_amount)}</strong></div>
      <button className="primary-button cart-review" type="button" disabled={!items.length||locked||syncing} onClick={onReview}>Checkout <PackageCheck size={18}/></button>
      {!!items.length&&<button className="clear-button" type="button" disabled={locked||syncing} onClick={onClear}>Clear cart</button>}
    </div>
    <div className="tracking">
      <div className="section-title"><Truck size={20}/><h2>Order tracking</h2></div>
      {!order?<div className="tracking-empty">Confirmed orders will appear here.</div>:<>
        {orders.length>1&&<label className="order-select">Order<select value={order.order_id} onChange={e=>setSelectedOrder(e.target.value)}>{orders.map(o=><option key={o.order_id} value={o.order_id}>{o.order_id.slice(0,8)} · {titleCase(o.status)}</option>)}</select></label>}
        <div className="order-id"><span>#{order.order_id.slice(0,8)}</span><strong>{rupees(order.total_amount)}</strong></div>
        {order.status==='CANCELLED'?<div className="cancelled"><XCircle size={17}/> Order cancelled</div>:<ol className="timeline">{orderStages.map((status,i)=><li key={status} className={i<=stage?'done':''}><span className="timeline-dot">{i<=stage?<CheckCircle2 size={15}/>:null}</span><span>{titleCase(status)}</span>{i===stage&&<small>Current</small>}</li>)}</ol>}
        {['PLACED','ACCEPTED'].includes(order.status)&&<button className="clear-button" type="button" disabled={locked||syncing} onClick={()=>onCancelOrder(order.order_id)}>Cancel order</button>}
      </>}
    </div>
  </aside>;
}
