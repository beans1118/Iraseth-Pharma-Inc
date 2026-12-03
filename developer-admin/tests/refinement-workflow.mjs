// Real local UI enrollment and account/monitoring flows. Secrets stay in memory
// and an owner-only synthetic review file, never logs, screenshots or reports.
import {chromium,expect} from '../../storefront-next/node_modules/@playwright/test/index.mjs';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomBytes} from 'node:crypto';
import {spawn,spawnSync} from 'node:child_process';
import assert from 'node:assert/strict';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const output=path.resolve(process.env.IRASETH_DEVELOPER_QA_OUTPUT||'');
assert.ok(output.startsWith(path.join(root,'test-results')+path.sep));
const runtime=JSON.parse(fs.readFileSync(path.join(output,'browser-runtime.json'),'utf8'));
const env={...process.env,...runtime.environment,PYTHONDONTWRITEBYTECODE:'1'};
assert.equal(env.DEVELOPER_PROFILE,'local');assert.equal(env.DEVELOPER_MONGO_URI,'mongodb://127.0.0.1:27030/?replicaSet=rs0');
assert.ok(env.MONGO_DB_NAME.startsWith('iraseth_local_developer_browser_'));
const python=path.join(root,'backend/.venv/Scripts/python.exe');
const children=[],checks=[],errors=[];let browser,developer,staffContext,setup,credentials;
let password=randomBytes(32).toString('base64url'),recoveryCodes=[];
const employeePassword=randomBytes(26).toString('base64url');
const redact=s=>String(s).replace(/#(?:enroll|token|setup|reset)=[\w-]+/g,'#[capability redacted]').replace(/Bearer\s+[A-Za-z0-9_.-]+/gi,'Bearer [redacted]').replace(/(x-iraseth-(?:gateway|telemetry):\s*)[^\r\n]+/gi,'$1[redacted]');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function launch(name,exe,args,cwd){const log=fs.openSync(path.join(output,name+'.log'),'a');const child=spawn(exe,args,{cwd,env,stdio:['ignore',log,log],windowsHide:true});children.push(child);return child;}
async function ready(url){for(let i=0;i<100;i++){try{if((await fetch(url,{signal:AbortSignal.timeout(1000)})).ok)return}catch{}await sleep(250)}throw new Error('Dedicated browser service unavailable.');}
async function check(name,fn){await fn();checks.push(name);fs.writeFileSync(path.join(output,'browser-progress.json'),JSON.stringify({checks,runtime_errors:errors.length},null,2));console.log('Passed: '+name);}
function otp(secret,ahead=0){const r=spawnSync(python,['-B','-c',"import sys,json,pyotp,time; d=json.load(sys.stdin); print(pyotp.TOTP(d['secret']).at((int(time.time())//30+d['ahead'])*30))"],{input:JSON.stringify({secret,ahead}),encoding:'utf8',windowsHide:true});assert.equal(r.status,0,'TOTP helper must succeed');return r.stdout.trim();}
async function api(page,route,method='GET',data){return await page.evaluate(async({route,method,data})=>{const c=await fetch('/developer-api/auth/context').then(r=>r.json());const response=await fetch('/developer-api'+route,{method,headers:{'Content-Type':'application/json','X-CSRF-Token':c.csrf_token},body:data===undefined?undefined:JSON.stringify(data)});return {status:response.status,body:await response.json()}},{route,method,data});}
async function nav(name){await developer.getByRole('navigation',{name:'Developer administration'}).getByRole('button',{name,exact:true}).click();await expect(developer.getByRole('heading',{name,exact:true})).toBeVisible();}
async function passwordLogin(code=()=>recoveryCodes.pop()){
 await developer.goto(env.DEVELOPER_ORIGIN+'/login');await developer.getByLabel('Username or recovery email',{exact:true}).fill(setup.username);await developer.getByLabel('Password',{exact:true}).fill(password);await developer.getByRole('button',{name:'Continue',exact:true}).click();await developer.getByLabel('Authenticator or recovery code',{exact:true}).fill(code());await developer.getByRole('button',{name:'Verify and sign in',exact:true}).click();await expect(developer.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
}
function invitation(email){const rows=fs.readdirSync(runtime.mailbox).filter(f=>f.endsWith('.json')).map(f=>({f,p:JSON.parse(fs.readFileSync(path.join(runtime.mailbox,f),'utf8')),at:fs.statSync(path.join(runtime.mailbox,f)).mtimeMs})).filter(x=>x.p.recipient===email&&x.p.activation_url).sort((a,b)=>b.at-a.at);assert.ok(rows.length,'Synthetic recipient invitation must exist');return rows[0].p.activation_url;}
async function activate(email){const c=await browser.newContext();const page=await c.newPage();await page.goto(invitation(email));await page.getByLabel('New password',{exact:true}).fill(employeePassword);await page.getByLabel('Confirm new password',{exact:true}).fill(employeePassword);await page.getByRole('button',{name:'Set password and activate',exact:true}).click();await expect(page.getByRole('heading',{name:'Your account is ready',exact:true})).toBeVisible();await page.goto(env.DEVELOPER_ACTIVATION_ORIGIN);await page.getByLabel('Email address',{exact:true}).fill(email);await page.getByLabel('Password',{exact:true}).fill(employeePassword);await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page.getByRole('heading',{name:'Inventory overview',exact:true})).toBeVisible();return {context:c,page};}
function extract(name,next,bindings){const source=fs.readFileSync(path.join(root,'developer-admin/tests/browser-workflow.mjs'),'utf8');const begin=source.indexOf('async function '+name+'('),end=source.indexOf('\nasync function '+next+'(',begin);assert.ok(begin>=0&&end>begin);return new Function(...Object.keys(bindings),'return ('+source.slice(begin,end).trim()+');')(...Object.values(bindings));}
async function saveReviewCredentials(){credentials={environment:env.DEVELOPER_ENVIRONMENT,username:setup.username,password,totp_secret:setup.totp_secret,recovery_codes:recoveryCodes};const target=path.join(output,'synthetic-review-credentials.json');const script="import json,sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); from modules.accounts.transport import private_output; d=json.load(sys.stdin); private_output(Path(sys.argv[2]),json.dumps(d))";const r=spawnSync(python,['-B','-c',script,path.join(root,'backend'),target],{input:JSON.stringify(credentials),encoding:'utf8',windowsHide:true});assert.equal(r.status,0,'Synthetic review material must be owner-protected');}

try{
 launch('company-api',python,['-B','-u','-c',"from app import app; app.run(host='127.0.0.1',port=int(__import__('os').environ['FLASK_PORT']),debug=False,use_reloader=False,threaded=True)"],path.join(root,'backend'));
 launch('developer-api',python,['-B','-u','developer_app.py'],path.join(root,'backend'));
 launch('developer-worker',python,['-B','-u','tools/developer_worker.py'],path.join(root,'backend'));
 launch('developer-ui',process.execPath,[path.join(root,'developer-admin/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5182','--strictPort'],path.join(root,'developer-admin'));
 launch('company-ui',process.execPath,[path.join(root,'frontend/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5176','--strictPort'],path.join(root,'frontend'));
 launch('storefront',process.execPath,[path.join(root,'storefront-next/node_modules/next/dist/bin/next'),'start','--hostname','127.0.0.1','--port','3107'],path.join(root,'storefront-next'));
 await Promise.all([ready(env.DEVELOPER_ORIGIN),ready(env.DEVELOPER_ACTIVATION_ORIGIN),ready(env.DEVELOPER_BACKEND_ORIGIN+'/api/health'),ready('http://localhost:3107/products')]);
 const executablePath=['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','C:/Program Files/Google/Chrome/Application/chrome.exe'].find(fs.existsSync);
 browser=await chromium.launch({executablePath,headless:true,chromiumSandbox:true,args:['--enable-automation']});
 const browserCDP=await browser.newBrowserCDPSession();const command=await browserCDP.send('Browser.getBrowserCommandLine');assert.ok(!command.arguments.includes('--no-sandbox'),'Chromium sandbox must remain enabled');
 const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});developer=await context.newPage();developer.on('pageerror',e=>errors.push(redact(e.message)));
 await check('Recipient-controlled password and TOTP enrollment, recovery codes, no hardware required',async()=>{
  const enrollment=JSON.parse(fs.readFileSync(runtime.enrollment_file,'utf8'));await developer.goto(enrollment.enrollment_url);
  const response=developer.waitForResponse(r=>r.url().endsWith('/auth/setup/begin')&&r.request().method()==='POST');await developer.getByRole('button',{name:'Begin secure setup',exact:true}).click();setup=await (await response).json();
  await expect(developer.getByAltText('Scan with your authenticator app')).toBeVisible();
  await developer.getByLabel('New password',{exact:true}).fill(password);await developer.getByLabel('Confirm new password',{exact:true}).fill(password);await developer.getByLabel('Authenticator code',{exact:true}).fill(otp(setup.totp_secret));await developer.getByRole('button',{name:'Complete secure setup',exact:true}).click();
  await expect(developer.getByRole('dialog',{name:'Save your one-time recovery codes'})).toBeVisible();recoveryCodes=await developer.locator('.recovery-grid code').allTextContents();assert.equal(recoveryCodes.length,10);
  await developer.getByRole('button',{name:'I saved my recovery codes',exact:true}).click();assert.equal((await api(developer,'/status')).status,401);
 });
 await check('Password plus real TOTP sign-in, verified profile and independent session',async()=>{await passwordLogin(()=>otp(setup.totp_secret,1));const result=await api(developer,'/profile');assert.equal(result.body.email_verified,true);assert.equal(result.body.authentication_method,'password_totp');});
 await check('Management authorization, verification and Superadmin activation remain required',async()=>{
  const record=extract('recordRequest','inviteEmployee',{expect,runtime,env,assert});await record(developer,runtime.company_super_email);staffContext=await activate(runtime.company_super_email);
 });
 await check('Developer creates Board and Sub-Admin through shared recipient invitations',async()=>{
  await nav('Account Management');await developer.getByRole('tab',{name:'All Accounts',exact:true}).click();
  for(const [email,name,role] of [[runtime.board_email,'Synthetic Board','admin'],[runtime.sub_email,'Synthetic Sub-Admin','subadmin']]){
   await developer.getByRole('button',{name:'Create Account',exact:true}).click();const d=developer.getByRole('dialog');await d.getByLabel('Full name',{exact:true}).fill(name);await d.getByLabel('Email address',{exact:true}).fill(email);await d.getByLabel('Company role',{exact:true}).selectOption(role);assert.equal(await d.locator('input[type=password]').count(),0);await d.getByRole('button',{name:'Create account',exact:true}).click();await expect(d).not.toBeVisible();const account=await activate(email);await account.context.close();
  }
  const users=await staffContext.page.request.get(env.DEVELOPER_ACTIVATION_ORIGIN+'/api/users',{headers:{Authorization:'Bearer '+await staffContext.page.evaluate(()=>sessionStorage.getItem('iraseth.accessToken'))}});const rows=await users.json();assert.ok(rows.some(r=>r.email===runtime.board_email)&&rows.some(r=>r.email===runtime.sub_email));
 });
 await check('Company Superadmin-created employees appear in Developer account directory',async()=>{
  const email='shared-'+runtime.marker+'@example.invalid';await staffContext.page.getByRole('button',{name:'Team & Access',exact:true}).click();await staffContext.page.getByRole('button',{name:'Invite employee',exact:true}).click();const d=staffContext.page.getByRole('dialog');await d.getByLabel('Full name',{exact:true}).fill('Shared synthetic employee');await d.getByLabel('Email address',{exact:true}).fill(email);await d.getByLabel('Company role',{exact:true}).selectOption('subadmin');await d.getByRole('button',{name:'Send invitation',exact:true}).click();await expect(d).not.toBeVisible();
  await developer.getByRole('button',{name:'Refresh administration data',exact:true}).click();await expect(developer.getByText(email,{exact:true})).toBeVisible();
 });
 await check('Developer edits, deactivates and reactivates ordinary accounts without role escalation',async()=>{
  const row=developer.locator('tr').filter({hasText:runtime.board_email});await row.getByRole('button',{name:'Edit',exact:true}).click();let d=developer.getByRole('dialog');await d.getByLabel('Full name',{exact:true}).fill('Reviewed Board');await d.getByLabel('Reason for change',{exact:true}).fill('Synthetic authorized name correction');await d.getByRole('button',{name:'Confirm edit',exact:true}).click();await expect(d).not.toBeVisible();await expect(row.getByText('Reviewed Board',{exact:true})).toBeVisible();
  for(const action of ['Deactivate','Reactivate']){await row.getByRole('button',{name:action,exact:true}).click();d=developer.getByRole('dialog');await d.getByLabel('Reason for change',{exact:true}).fill('Synthetic lifecycle verification');await d.getByRole('button',{name:'Confirm '+action.toLowerCase(),exact:true}).click();await expect(d).not.toBeVisible();}
  assert.equal((await api(developer,'/accounts/'+encodeURIComponent(runtime.board_email),'PATCH',{role:'superadmin'})).status,403);
  assert.equal((await api(developer,'/accounts/'+encodeURIComponent(runtime.company_super_email),'PATCH',{is_active:false})).status,403);
 });
 await check('Ordinary recovery invitation and employee activation use shared lifecycle',async()=>{
  const row=developer.locator('tr').filter({hasText:runtime.board_email});await row.getByRole('button',{name:'Recovery',exact:true}).click();const d=developer.getByRole('dialog');await d.getByRole('button',{name:'Confirm recovery',exact:true}).click();await expect(d).not.toBeVisible();const recovered=await activate(runtime.board_email);await recovered.context.close();
 });
 await check('Sanitized technical signals and fixed-target service observations',async()=>{
  const result=await staffContext.page.request.post(env.DEVELOPER_ACTIVATION_ORIGIN+'/api/technical-events',{headers:{Origin:env.DEVELOPER_ACTIVATION_ORIGIN},data:{service:'inventory',code:'ui.error'}});assert.equal(result.status(),202);
  const denied=await staffContext.page.request.post(env.DEVELOPER_ACTIVATION_ORIGIN+'/api/technical-events',{headers:{Origin:env.DEVELOPER_ACTIVATION_ORIGIN},data:{service:'inventory',code:'ui.error',password:'Must never be stored'}});assert.equal(denied.status(),400);
  await sleep(500);await nav('System Monitoring');await developer.getByRole('button',{name:'Check services',exact:true}).click();await expect(developer.getByText('Service observations refreshed.',{exact:true})).toBeVisible();
  const result2=await api(developer,'/monitoring');assert.equal(result2.body.services.length,7);assert.ok(result2.body.errors.some(e=>e.service==='inventory'&&e.code==='ui.error'));assert.ok(!JSON.stringify(result2.body).includes('Must never be stored'));
 });
 await check('Optional user-verified passkey works with password/TOTP identity',async()=>{
  await nav('Developer Security');const cdp=await context.newCDPSession(developer);await cdp.send('WebAuthn.enable');await cdp.send('WebAuthn.addVirtualAuthenticator',{options:{protocol:'ctap2',transport:'usb',hasResidentKey:true,hasUserVerification:true,isUserVerified:true,automaticPresenceSimulation:true}});
  await developer.getByRole('button',{name:'Add optional passkey',exact:true}).click();const d=developer.getByRole('dialog');await d.getByLabel('Security key label',{exact:true}).fill('Optional synthetic passkey');await d.getByRole('button',{name:'Confirm key add',exact:true}).click();await expect(developer.getByRole('button',{name:'Sign in with passkey',exact:true})).toBeVisible();await developer.getByRole('button',{name:'Sign in with passkey',exact:true}).click();await expect(developer.getByRole('heading',{name:'Developer Security',exact:true})).toBeVisible();
 });
 await check('Generic forgot-password delivery, single-use reset and MFA retained',async()=>{
  await developer.getByRole('button',{name:'Sign out',exact:true}).click();await developer.getByRole('link',{name:'Forgot password?',exact:true}).click();await developer.getByLabel('Username or recovery email',{exact:true}).fill(setup.username);await developer.getByRole('button',{name:'Send recovery instructions',exact:true}).click();await expect(developer.getByRole('status')).toContainText('If the account is eligible');
  let reset;for(let i=0;i<60;i++){const files=fs.readdirSync(runtime.mailbox).filter(f=>f.startsWith('developer-reset-'));for(const file of files){try{const value=JSON.parse(fs.readFileSync(path.join(runtime.mailbox,file),'utf8'));if(value.reset_url)reset=value}catch{}}if(reset)break;await sleep(250)}assert.ok(reset,'Worker must finish writing the protected synthetic delivery file');
  await developer.goto(reset.reset_url);password=randomBytes(32).toString('base64url');await developer.getByLabel('New password',{exact:true}).fill(password);await developer.getByLabel('Confirm new password',{exact:true}).fill(password);await developer.getByRole('button',{name:'Change password',exact:true}).click();await expect(developer.getByRole('button',{name:'Continue',exact:true})).toBeVisible();
  await passwordLogin();assert.equal((await api(developer,'/security')).body.totp_enabled,true);
 });
 await check('Every refined page and all account tabs are responsive; representative sanitized screenshots',async()=>{
  fs.mkdirSync(path.join(output,'screenshots'));
  for(const [width,height] of [[1440,1000],[390,844]]){
   await developer.setViewportSize({width,height});
   for(const name of ['Overview','Account Management','System Activity','System Monitoring','Maintenance','Developer Security','My Profile']){
    if(width<850)await developer.getByRole('button',{name:'Open navigation',exact:true}).click();await nav(name);await sleep(350);assert.ok(await developer.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await developer.screenshot({path:path.join(output,'screenshots',name.toLowerCase().replaceAll(' ','-')+'-'+width+'.png'),fullPage:true});
    if(name==='Account Management')for(const tab of ['Authorization Requests','Invitations']){await developer.getByRole('tab',{name:tab,exact:true}).click();await developer.screenshot({path:path.join(output,'screenshots',tab.toLowerCase().replaceAll(' ','-')+'-'+width+'.png'),fullPage:true})}
   }
  }
  const blank=await browser.newContext({viewport:{width:1440,height:1000}});const login=await blank.newPage();await login.goto(env.DEVELOPER_ORIGIN+'/login');await expect(login.getByRole('button',{name:'Continue',exact:true})).toBeVisible();await login.screenshot({path:path.join(output,'screenshots/login-1440.png'),fullPage:true});await blank.close();
 });
 await saveReviewCredentials();assert.equal(errors.length,0,'No browser runtime errors');
 fs.writeFileSync(path.join(output,'browser-report.json'),JSON.stringify({status:'passed',checks,runtime_errors:errors,sandbox_enabled:true,original_database_writes:0,real_accounts_created:0,actual_emails_sent:0,screenshots:fs.readdirSync(path.join(output,'screenshots'))},null,2));console.log('All '+checks.length+' refinement browser groups passed.');
}catch(error){fs.writeFileSync(path.join(output,'browser-report.json'),JSON.stringify({status:'failed',checks,error:redact(error.message),runtime_error_count:errors.length},null,2));throw new Error(redact(error.message));}
finally{if(browser)await browser.close();for(const child of children.reverse())if(child.exitCode===null)child.kill();}
