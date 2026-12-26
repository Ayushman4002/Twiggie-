import { useState } from 'react';
import { ArrowRight, Sparkles } from 'lucide-react';
import { Brand } from './Brand.jsx';
import { api } from '../lib/api.js';

export default function Auth({onAuth,notice}) {
  const [signup,setSignup]=useState(false);
  const [email,setEmail]=useState('');
  const [password,setPassword]=useState('');
  const [code,setCode]=useState('');
  const [verifyMode,setVerifyMode]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [message,setMessage]=useState('');
  const [showNotice,setShowNotice]=useState(true);

  async function submit(e) {
    e.preventDefault();
    if(busy)return;
    setBusy(true);setError('');setMessage('');setShowNotice(false);
    try {
      if(verifyMode){
        const result=await api.verifyEmail({email,token:code});
        if(!result.verified)throw new Error('Email verification failed.');
        setVerifyMode(null);setSignup(false);setCode('');setPassword('');
        setMessage('Email verified. Please sign in.');
      }else{
        const result=await (signup?api.signup({email,password}):api.login({email,password}));
        if(result.requires_verification){
          setVerifyMode(result.mode);setCode('');setPassword('');setMessage(result.message);
        }else if(!signup&&result.token){
          await onAuth(result.token);
        }else{throw new Error('Unable to authenticate. Please try again.');}
      }
    }catch(err){setError(err.message);}finally{setBusy(false);}
  }

  async function resend(){
    if(busy)return;
    setBusy(true);setError('');setMessage('');
    try{const result=await api.resendEmail({email,mode:verifyMode});setMessage(result.message);}
    catch(err){setError(err.message);}finally{setBusy(false);}
  }

  function changeMode(){
    setVerifyMode(null);setSignup(verifyMode?false:!signup);setCode('');setPassword('');
    setMessage('');setError('');setShowNotice(false);
  }

  return <div className="auth-layout">
    <aside className="auth-hero">
      <Brand light/>
      <div className="auth-hero-main">
        <div className="auth-emblem"><Sparkles size={44}/></div>
        <h1>Good food.<br/>Less thinking.</h1>
        <p>Your personal AI food ordering assistant.</p>
      </div>
    </aside>
    <main className="auth-main">
      <div className="auth-form-wrap">
        <div className="mobile-brand"><Brand/></div>
        <h2>{verifyMode?'Verify your email':signup?'Create account':'Welcome back'}</h2>
        <p className="muted">{verifyMode?('Enter the code delivered to '+email+'.'):signup?'Create your Twiggy account.':'Sign in to continue.'}</p>
        {(error||(showNotice&&notice))&&<div className="alert" role="alert">{error||notice}</div>}
        {message&&<div className="info-notice" role="status">{message}</div>}
        <form className="auth-form" onSubmit={submit}>
          {verifyMode?<label>Verification code<input type="text" inputMode="numeric" autoComplete="one-time-code" value={code} required pattern="[0-9]{6,10}" maxLength={10} onChange={e=>setCode(e.target.value.replace(/\D/g,''))} placeholder="Enter email code"/></label>:<>
            <label>Email<input type="email" value={email} required autoComplete="email" onChange={e=>setEmail(e.target.value)} placeholder="you@example.com"/></label>
            <label>Password<input type="password" required minLength={8} value={password} autoComplete={signup?'new-password':'current-password'} onChange={e=>setPassword(e.target.value)} placeholder="Enter password"/></label>
          </>}
          <button type="submit" className="primary-button" disabled={busy}>{busy?'Please wait…':verifyMode?'Verify email':signup?'Create account':'Sign in'}<ArrowRight size={18}/></button>
        </form>
        {verifyMode&&<button type="button" className="text-button" disabled={busy} style={{marginTop:18,display:'block'}} onClick={resend}>Resend verification code</button>}
        <button type="button" className="text-button" disabled={busy} style={{marginTop:20}} onClick={changeMode}>{verifyMode?'Back to sign in':signup?'Already have an account? Sign in':'New user? Create an account'}</button>
      </div>
    </main>
  </div>;
}
