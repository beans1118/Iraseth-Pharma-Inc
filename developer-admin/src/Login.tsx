import {useEffect,useState,type FormEvent} from 'react';
import {Eye,EyeOff,ShieldCheck,KeyRound,ArrowRight} from 'lucide-react';
import {api,passkey,type Context} from './api';
import {Brand,Field,Badge,environmentLabel} from './ui';

export function PasswordField({label,value,onChange,autoComplete='current-password'}:{label:string;value:string;onChange:(value:string)=>void;autoComplete?:string}){
 const [show,setShow]=useState(false);
 return <Field label={label}><span className="password-control"><input required aria-label={label} type={show?'text':'password'} value={value} onChange={e=>onChange(e.target.value)} autoComplete={autoComplete} maxLength={128}/><button type="button" aria-label={show?'Hide password':'Show password'} onClick={()=>setShow(!show)}>{show?<EyeOff size={18}/>:<Eye size={18}/>}</button></span></Field>
}
type Setup={name:string;username:string;recovery_email:string;totp_secret:string;totp_uri:string;qr_svg:string};
export default function Login({context,onAuthenticated,onCodes}:{context:Context|null;onAuthenticated:()=>Promise<void>;onCodes:(codes:string[])=>void}){
 const initial=new URLSearchParams(location.hash.slice(1));
 const [capability,setCapability]=useState(initial.get('enroll')||''),[setupCap,setSetupCap]=useState(initial.get('setup')||''),[resetCap]=useState(initial.get('reset')||'');
 const [mode,setMode]=useState(initial.has('setup')?'setup':initial.has('reset')?'reset':'login');
 const [identifier,setIdentifier]=useState(''),[password,setPassword]=useState(''),[confirm,setConfirm]=useState(''),[code,setCode]=useState(''),[mfa,setMfa]=useState(false),[setup,setSetup]=useState<Setup|null>(null);
 const [error,setError]=useState(''),[success,setSuccess]=useState(''),[busy,setBusy]=useState(false),[enrolled,setEnrolled]=useState(0),[label,setLabel]=useState('Primary security key');
 useEffect(()=>{if(location.hash)history.replaceState(null,'',location.pathname)},[]);
 async function run(task:()=>Promise<void>){setBusy(true);setError('');try{await task()}catch(e){setError(e instanceof Error?e.message:'The request could not be completed.')}finally{setBusy(false)}}
 async function submit(event:FormEvent){event.preventDefault();await run(async()=>{
  if(mode==='forgot'){const r=await api<{message:string}>('/auth/forgot-password','POST',{identifier});setSuccess(r.message);return}
  if(mode==='reset'){if(password!==confirm)throw new Error('The passwords must match.');await api('/auth/reset-password','POST',{token:resetCap,password});history.replaceState(null,'','/login');setMode('login');setPassword('');setConfirm('');setSuccess('Password changed. Your authenticator is still required.');await onAuthenticated();return}
  if(mode==='setup'){
   if(!setup){const value=await api<Setup>('/auth/setup/begin','POST',{capability:setupCap});setSetup(value);history.replaceState(null,'','/login');return}
   if(password!==confirm)throw new Error('The passwords must match.');
   const result=await api<{recovery_codes:string[]}>('/auth/setup/complete','POST',{capability:setupCap,password,code});
   setPassword('');setConfirm('');setCode('');setSetup(null);setMode('login');onCodes(result.recovery_codes);await onAuthenticated();return;
  }
  if(mfa){await api('/auth/mfa','POST',{code});setPassword('');setCode('');setMfa(false);await onAuthenticated();return}
  const result=await api<{setup_required?:boolean;capability?:string}>('/auth/password','POST',{identifier,password});setPassword('');
  if(result.setup_required&&result.capability){setSetupCap(result.capability);setMode('setup');return}setMfa(true);
 })}
 const title=capability?'Enroll your security keys':mode==='setup'?'Set up your developer account':mode==='reset'?'Create a new password':mode==='forgot'?'Recover your account':mfa?'Verify your authenticator':'Welcome back';
 return <div className="auth-layout"><aside className="auth-brand"><Brand/><div><span className="eyebrow light">DEVELOPER WORKSPACE</span><h1>Clarity. Control.<br/>Accountability.</h1><p>A secure workspace for company access, service health and technical administration.</p><div className="auth-feature"><ShieldCheck size={20}/><span>Independent developer identity<br/><small>Protected by multiple authentication factors</small></span></div></div><small>Iraseth Pharma Incorporated · Authorized access only</small></aside><main className="auth-main"><div className="auth-card"><div className="auth-icon"><KeyRound size={28}/></div><span className="eyebrow">DEVELOPER ADMINISTRATION</span><h1>{title}</h1><p className="muted">{capability?'Register two distinct credentials to complete this authorized passkey enrollment.':mode==='forgot'?'Enter your username or verified recovery email. Your authenticator remains required after a password reset.':mode==='setup'?'Your company-authorized invitation establishes your named developer identity.':mfa?'Enter the six-digit code from your authenticator app, or one unused recovery code.':'Sign in to your private administration workspace.'}</p>{context&&<Badge>{environmentLabel(context.profile,context.environment)}</Badge>}
 {error&&<p role="alert" className="alert error">{error}</p>}{success&&<p role="status" className="alert success">{success}</p>}
 {capability?<><Field label="Security key label"><input value={label} onChange={e=>setLabel(e.target.value)}/></Field><p>{enrolled} of 2 credentials registered</p><button className="button primary wide" disabled={busy||!context} onClick={()=>void run(async()=>{const r=await passkey('enroll',capability,label);setEnrolled(r.enrolled_keys||0);setLabel('Backup security key');history.replaceState(null,'','/login');if(r.ready){setCapability('');setSuccess('Two credentials enrolled. Sign in with a registered passkey.')}})}>{enrolled?'Register second key':'Register first key'}</button></>:<form onSubmit={submit}>
 {mode==='setup'&&setup?<><div className="setup-identity"><strong>{setup.name}</strong><span>{setup.username} · {setup.recovery_email}</span></div><img className="totp-qr" alt="Scan with your authenticator app" src={'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(setup.qr_svg)}/><details className="secret-details"><summary>Enter the authenticator key manually</summary><code>{setup.totp_secret}</code></details></>:null}
 {(mode==='login'&&!mfa||mode==='forgot')&&<Field label={mode==='forgot'?'Username or recovery email':'Username'}><input required autoComplete="username" value={identifier} onChange={e=>setIdentifier(e.target.value)} maxLength={254}/></Field>}
 {(mode==='login'&&!mfa||mode==='reset'||mode==='setup'&&setup)&&<PasswordField label={mode==='login'?'Password':'New password'} value={password} onChange={setPassword} autoComplete={mode==='login'?'current-password':'new-password'}/>}
 {(mode==='reset'||mode==='setup'&&setup)&&<><PasswordField label="Confirm new password" value={confirm} onChange={setConfirm} autoComplete="new-password"/><p className="muted">Use a unique password of 14 to 128 characters.</p></>}
 {(mfa||mode==='setup'&&setup)&&<Field label={mfa?'Authenticator or recovery code':'Authenticator code'}><input required autoComplete="one-time-code" value={code} onChange={e=>setCode(e.target.value)} maxLength={80}/></Field>}
 <button className="button primary wide" disabled={busy||!context}>{busy?'Please wait…':mode==='forgot'?'Send recovery instructions':mode==='reset'?'Change password':mode==='setup'?setup?'Complete secure setup':'Begin secure setup':mfa?'Verify and sign in':'Sign In'}<ArrowRight size={17}/></button>
 {mode==='login'&&!mfa&&<a className="auth-link" href="/login" onClick={e=>{e.preventDefault();setMode('forgot');setError('');setSuccess('')}}>Forgot password?</a>}
 {(mode==='forgot'||mfa)&&<button type="button" className="text-button auth-link" onClick={()=>{setMode('login');setMfa(false);setCode('');setError('');setSuccess('')}}>Back to sign in</button>}
 </form>}
 {!capability&&mode==='login'&&!mfa&&<><div className="auth-divider"><span>or use an enrolled passkey</span></div><button className="button wide" disabled={busy||!context} onClick={()=>void run(async()=>{await passkey('login');await onAuthenticated()})}><KeyRound size={17}/>Sign in with passkey</button></>}
 <div className="auth-note"><ShieldCheck size={16}/><span>Private gateway · Secure sessions · Audited access</span></div></div></main></div>
}
