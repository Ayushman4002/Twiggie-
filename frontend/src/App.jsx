import { useEffect, useState } from 'react';
import { LoaderCircle } from 'lucide-react';
import Auth from './components/Auth.jsx';
import Dashboard from './components/Dashboard.jsx';
import { Brand } from './components/Brand.jsx';
import { api } from './lib/api.js';

const SESSION_KEY='twiggy.access_token';
function readToken(){try{return sessionStorage.getItem(SESSION_KEY)||'';}catch{return '';}}
function storeToken(token){try{token?sessionStorage.setItem(SESSION_KEY,token):sessionStorage.removeItem(SESSION_KEY);}catch{/* session storage unavailable */}}

export default function App(){
  const [token,setToken]=useState(readToken);
  const [profile,setProfile]=useState(null);
  const [loading,setLoading]=useState(Boolean(readToken()));
  const [notice,setNotice]=useState('');

  async function logout(message = "") {
    storeToken("");
    setProfile(null);
    setToken("");
    setLoading(true);

    try {
        await api.logout();
        setNotice(message);

    } catch {
        setNotice(
            "Signed out locally. Server logout could not be verified."
        );

    } finally {
        setLoading(false);
    }
}

  useEffect(()=>{
    if(!token||profile)return;
    let active=true;
    api.profile(token).then(p=>{if(active){setProfile(p);setLoading(false);}}).catch(e=>{if(active)logout(e.status===401?'Your session expired. Please sign in again.':'Could not restore your session. Check that FastAPI is running.');});
    return()=>{active=false;};
  },[token]);

  async function onAuth(accessToken){
    const p=await api.profile(accessToken);
    storeToken(accessToken);setProfile(p);setToken(accessToken);setNotice('');setLoading(false);
  }

  if(loading)return <div className="loading-page"><Brand/><LoaderCircle size={30} className="spin"/><span>Loading your session…</span></div>;
  if(!profile||!token)return <Auth notice={notice} onAuth={onAuth}/>;
  return (
    <Dashboard
        key={profile.id}
        token={token}
        profile={profile}
        onLogout={logout}
        onProfileUpdate={setProfile}
    />
);
}
