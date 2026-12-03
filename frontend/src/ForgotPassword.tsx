import {useState, type FormEvent} from 'react';
import {KeyRound} from 'lucide-react';
import {api} from './api';

export default function ForgotPassword() {
 const [email,setEmail]=useState(''),[busy,setBusy]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState('');
 async function submit(event:FormEvent) {
  event.preventDefault();setBusy(true);setError('');setMessage('');
  try {const result=await api<{message:string}>('/api/account-activation/forgot-password',{method:'POST',data:{email},authenticated:false});setMessage(result.message);}
  catch(error) {setError(error instanceof Error?error.message:'Recovery request failed.');}
  finally {setBusy(false);}
 }
 return <div className="login-screen"><div className="login-area"><div className="login-card"><div className="login-badge"><KeyRound size={22}/></div><h2>Recover your staff account</h2><p className="muted">Enter your company account email to request a one-use recovery link. Company Superadmin recovery requires an authorized company request.</p><form onSubmit={submit}><label className="field">Email address<input required type="email" maxLength={254} autoComplete="username" value={email} onChange={event=>setEmail(event.target.value)}/></label><button className="btn primary submit" disabled={busy}>{busy?'Requesting…':'Send recovery instructions'}</button></form>{message&&<p role="status">{message}</p>}{error&&<p className="form-error" role="alert">{error}</p>}<a href="/">Return to staff sign in</a></div></div></div>;
}
