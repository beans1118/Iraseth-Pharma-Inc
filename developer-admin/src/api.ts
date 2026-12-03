export type Context={authenticated:boolean;csrf_token:string;environment:string;profile:string;subject?:string;name?:string;username?:string;authentication_method?:string};
export type CompanyUser={email:string;name:string;role:string;status:string;is_active:boolean;created_at?:string;invitation_status?:string;actions?:string[]};
export type AccountRequest={_id:string;name:string;email:string;kind:string;requester:string;authorization_reference:string;company_contact_id?:string;status:string;version:number;created_at:string;decision_reason?:string;invitation_id?:string};
export type Invitation={id:string;email:string;purpose:string;used:boolean;revoked:boolean;reissuable?:boolean;expires_at:string};
export type Activity={sequence:number;actor:string;action:string;target:string;at:string;details:Record<string,unknown>;source?:string};
export type Status={database_connected:boolean;developer_service:string;backend:string;release:string;environment:string;pending_requests:number;warnings:string[]};
export type Security={subject:string;temporary_until:number;authentication_method:string;totp_enabled:boolean;recovery_codes_remaining:number;credentials:Array<{credential_id:string;label:string;created_at:string;last_used_at?:string}>;sessions:Array<{id:string;created_at:string;expires_epoch:number;current:boolean}>};
export type Directory={records:CompanyUser[];total:number;page:number;page_size:number;pages:number;totals:Record<string,number>};
export type AuditPage={records:Activity[];total:number;page:number;pages:number;chain_valid:boolean;chains:Record<string,boolean>};
export type ServiceHealth={service:string;label:string;state:string;summary:string;checked_at?:string;last_success?:string;last_failure?:string;response_ms?:number;release?:string;historical_availability?:{successful_checks_percent:number;samples:number;from:string;to:string}|null};
export type Incident={service:string;code:string;summary:string;status:string;first_seen:string;last_seen:string;resolved_at?:string};
export type Monitoring={services:ServiceHealth[];incidents:Incident[];errors:Array<{service:string;code:string;summary:string;at:string;severity:string;correlation:string}>;open_incidents:number;availability_note:string;backup:{state:string;summary:string}};
export type Profile={name:string;username:string;recovery_email:string;email_verified:boolean;authentication_method:string};
export class APIError extends Error{constructor(message:string,public status:number){super(message);}}
let csrf='';
export async function api<T>(path:string,method='GET',data?:unknown):Promise<T>{
  const r=await fetch('/developer-api'+path,{method,credentials:'include',cache:'no-store',headers:{Accept:'application/json',...(data!==undefined?{'Content-Type':'application/json'}:{}),...(method!=='GET'?{'X-CSRF-Token':csrf}:{})},body:data===undefined?undefined:JSON.stringify(data)});
  const body=await r.json().catch(()=>({error:'Invalid service response.'}));
  if(!r.ok)throw new APIError(body.error||'Administrative service unavailable.',r.status);
  if(body.csrf_token)csrf=body.csrf_token;
  return body as T;
}
function bytes(value:string):ArrayBuffer{const raw=atob(value.replace(/-/g,'+').replace(/_/g,'/'));return Uint8Array.from(raw,c=>c.charCodeAt(0)).buffer;}
function encoded(value:ArrayBuffer|null){if(!value)return null;let raw='';new Uint8Array(value).forEach(b=>raw+=String.fromCharCode(b));return btoa(raw).replace(/\+/g,'-').replace(/\//g,'_').replace(/=/g,'');}
type JSONOptions={challenge:string;user?:{id:string;name:string;displayName:string};excludeCredentials?:Array<{id:string;type:PublicKeyCredentialType}>;allowCredentials?:Array<{id:string;type:PublicKeyCredentialType}>}&Record<string,unknown>;
export async function passkey(purpose:'login'|'stepup'|'enroll'|'key-add',capability?:string,label?:string){
  const ceremony=await api<{challenge_id:string;options:JSONOptions}>('/auth/options','POST',{purpose,capability,label});
  const options=ceremony.options;
  let credential:PublicKeyCredential|null;
  if(purpose==='enroll'||purpose==='key-add'){
    const publicKey={...options,challenge:bytes(options.challenge),user:{...options.user!,id:bytes(options.user!.id)},excludeCredentials:options.excludeCredentials?.map(c=>({...c,id:bytes(c.id)}))} as unknown as PublicKeyCredentialCreationOptions;
    credential=await navigator.credentials.create({publicKey}) as PublicKeyCredential|null;
  }else{
    const publicKey={...options,challenge:bytes(options.challenge),allowCredentials:options.allowCredentials?.map(c=>({...c,id:bytes(c.id)}))} as PublicKeyCredentialRequestOptions;
    credential=await navigator.credentials.get({publicKey}) as PublicKeyCredential|null;
  }
  if(!credential)throw new Error('Passkey operation was cancelled.');
  const response=credential.response;
  const payload={id:credential.id,rawId:encoded(credential.rawId),type:credential.type,authenticatorAttachment:credential.authenticatorAttachment,clientExtensionResults:credential.getClientExtensionResults(),response:response instanceof AuthenticatorAttestationResponse?{clientDataJSON:encoded(response.clientDataJSON),attestationObject:encoded(response.attestationObject),transports:response.getTransports()}:{clientDataJSON:encoded(response.clientDataJSON),authenticatorData:encoded((response as AuthenticatorAssertionResponse).authenticatorData),signature:encoded((response as AuthenticatorAssertionResponse).signature),userHandle:encoded((response as AuthenticatorAssertionResponse).userHandle)}};
  return api<{enrolled_keys?:number;ready?:boolean;authenticated?:boolean;reauthenticate?:boolean}>('/auth/verify','POST',{challenge_id:ceremony.challenge_id,credential:payload,capability});
}
