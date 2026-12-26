import { useState } from 'react';
import { MapPin, X } from 'lucide-react';
import { api } from '../lib/api.js';
import { cities, diets, allergens } from '../lib/format.js';

export default function ProfileSettings({token,profile,mode='preferences',onClose,onSave}){
  const [form,setForm]=useState({city:profile.city||'',address:profile.address||'',diet:profile.diet||'veg',allergens:profile.allergens||[],lat:profile.lat??null,lng:profile.lng??null});
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[locating,setLocating]=useState(false);
  const checkout=mode==='checkout',preferences=mode==='preferences';
  function edit(key,value){setForm(p=>({...p,[key]:value,...(key==='city'?{address:'',lat:null,lng:null}:key==='address'?{lat:null,lng:null}:{})}));}
  function locate(){
    if(!navigator.geolocation){setError('GPS is not available. You can enter the address manually.');return;}
    setLocating(true);navigator.geolocation.getCurrentPosition(pos=>{setForm(p=>({...p,lat:pos.coords.latitude,lng:pos.coords.longitude}));setLocating(false);setError('');},()=>{setLocating(false);setError('GPS unavailable. You can still enter your address.');},{timeout:10000});
  }
  async function submit(e){e.preventDefault();setBusy(true);setError('');try{const updated=await api.updateProfile(token,{...form,address:form.address.trim()});onSave(updated);}catch(e){setError(e.message);}finally{setBusy(false);}}
  return <div className="settings-backdrop"><section className="settings-modal" role="dialog" aria-modal="true" aria-label="Delivery settings">
    <div className="settings-header"><h2>{checkout?'Where should we deliver?':preferences?'Your preferences':'Choose your city'}</h2><button className="icon-button" disabled={busy} onClick={onClose} aria-label="Close"><X size={22}/></button></div>
    {error&&<div className="alert">{error}</div>}
    <form className="auth-form" onSubmit={submit}>
      <label>City<select required value={form.city} onChange={e=>edit('city',e.target.value)}><option value="">Choose city</option>{cities.map(c=><option key={c}>{c}</option>)}</select></label>
      {mode==='city'&&<p className="muted">We only need your city to find nearby restaurants. Your street address is requested at checkout.</p>}
      {(checkout||preferences)&&<>
        <label>Delivery address{!checkout&&' (optional)'}<input required={checkout} value={form.address} onChange={e=>edit('address',e.target.value)} placeholder="House, street, area, PIN code" maxLength={500} minLength={checkout?5:undefined}/></label>
        <button type="button" className="secondary-button" disabled={locating||busy} onClick={locate}><MapPin size={16}/>{locating?'Locating…':'Use current GPS (optional)'}</button>
        <small className="muted">{form.lat!==null?'GPS coordinates captured.':'Without GPS, delivery ETA is estimated from the city centre.'}</small>
      </>}
      {preferences&&<>
        <label>Diet<select value={form.diet} onChange={e=>edit('diet',e.target.value)}>{diets.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
        <fieldset><legend>Allergens to avoid</legend><div className="allergen-picker">{allergens.map(([id,label])=><label key={id} className="allergen-option"><input type="checkbox" checked={form.allergens.includes(id)} onChange={e=>edit('allergens',e.target.checked?[...form.allergens,id]:form.allergens.filter(x=>x!==id))}/>{label}</label>)}</div></fieldset>
      </>}
      <button className="primary-button" disabled={busy||locating} type="submit">{busy?'Saving…':checkout?'Save address & review order':mode==='city'?'Continue':'Save preferences'}</button>
    </form>
    {checkout&&<p className="checkout-note">Nothing is ordered until you confirm the final summary.</p>}
  </section></div>;
}
