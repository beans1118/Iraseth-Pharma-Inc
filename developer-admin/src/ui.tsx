import {useEffect,useRef,cloneElement,isValidElement,type ReactNode,type ReactElement} from 'react';
import {Plus,X,ShieldCheck,ChevronLeft,ChevronRight} from 'lucide-react';
export const date=(value?:string|number)=>value?new Date(typeof value==='number'?value*1000:value).toLocaleString():'Not recorded';
export function eventLabel(action:string){
 const labels:Record<string,string>={login:'Signed in',logout:'Signed out',stepup:'Identity verified','password-totp-enrolled':'Password and authenticator configured','change-password':'Password changed','password-reset':'Password reset','password-reset-requested':'Password recovery requested','regenerate-codes':'Recovery codes regenerated','replace-totp-complete':'Authenticator replaced','replace-totp-begin':'Authenticator replacement started','authenticator-replacement-started':'Authenticator replacement started','key-enrolled':'Passkey registered','revoke-key':'Passkey revoked','revoke-session':'Session revoked','login-rejected':'Sign-in rejected','mfa-rejected':'Authenticator verification rejected','recovery-delivered':'Recovery instructions delivered','recovery-delivery-failed':'Recovery delivery failed'};
 const [source,...parts]=action.split('.'),detail=parts.join(' ');
 const words=detail.replace(/[-_]/g,' ');
 return (source==='developer'?'Developer: ':'')+(labels[detail]||(words?words.charAt(0).toUpperCase()+words.slice(1):action));
}
export const environmentLabel=(profile:string,environment:string)=>(profile==='local'?'Local review':profile==='production'?'Production':profile)+' · '+environment.replace(/_/g,' ');
export function Brand(){return <div className="brand"><div className="brand-mark"><Plus size={28} strokeWidth={3}/></div><div>IRASETH<span>PHARMA INCORPORATED</span></div></div>}
export function Badge({children,health=false}:{children:ReactNode;health?:boolean}){return <span className={'pill '+(health?'health ':'')+String(children).toLowerCase().replace(/[^a-z]/g,'')}>{String(children).replace(/_/g,' ')}</span>}
export function Field({label,children}:{label:string;children:ReactNode}){const control=isValidElement(children)&&['input','textarea','select'].includes(String(children.type))?cloneElement(children as ReactElement<{'aria-label'?:string}>,{'aria-label':label}):children;return <label className="field"><span>{label}</span>{control}</label>}
export function Panel({title,action,children}:{title:string;action?:ReactNode;children:ReactNode}){return <section className="panel"><header><h2>{title}</h2>{action}</header>{children}</section>}
export function Empty({text,detail='Records will appear here when available.'}:{text:string;detail?:string}){return <div className="empty"><ShieldCheck size={27}/><h3>{text}</h3><p>{detail}</p></div>}
export function Pagination({page,pages,total,onChange}:{page:number;pages:number;total:number;onChange:(page:number)=>void}){return <div className="pagination"><span>{total} {total===1?'record':'records'} · Page {page} of {pages}</span><div><button className="button small" aria-label="Previous page" disabled={page<=1} onClick={()=>onChange(page-1)}><ChevronLeft size={15}/>Previous</button><button className="button small" aria-label="Next page" disabled={page>=pages} onClick={()=>onChange(page+1)}>Next<ChevronRight size={15}/></button></div></div>}
export function Dialog({title,children,busy,onClose}:{title:string;children:ReactNode;busy?:boolean;onClose:()=>void}){
 const node=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const previous=document.activeElement as HTMLElement|null;node.current?.showModal();const dialog=node.current;return()=>{dialog?.close();if(previous?.isConnected)previous.focus()}},[]);
 return <dialog ref={node} className="dialog" aria-labelledby="dialog-title" onKeyDown={event=>{
  if(event.key!=='Tab')return;
  const items=Array.from(event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex="0"]')).filter(x=>x.getClientRects().length>0);
  const first=items[0],last=items[items.length-1];if(!first){event.preventDefault();event.currentTarget.focus();return}
  if(event.shiftKey&&(document.activeElement===first||!event.currentTarget.contains(document.activeElement))){event.preventDefault();last.focus()}
  else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}
 }} onCancel={event=>{event.preventDefault();if(!busy)onClose()}}><header><div><span className="eyebrow">IRASETH ADMINISTRATION</span><h2 id="dialog-title">{title}</h2></div><button className="icon" aria-label="Close dialog" onClick={onClose} disabled={busy}><X size={20}/></button></header>{children}</dialog>
}
