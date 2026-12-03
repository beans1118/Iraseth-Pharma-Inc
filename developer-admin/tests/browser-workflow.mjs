// Local integrated workflow: real WebAuthn verifier + Chromium virtual keys.
// No original database, real identity, email delivery or production gateway.
import {chromium,expect} from '../../storefront-next/node_modules/@playwright/test/index.mjs';
import {readFileSync,writeFileSync,existsSync,readdirSync,statSync,openSync,mkdirSync} from 'node:fs';
import {spawn,spawnSync} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const output=path.resolve(process.env.IRASETH_DEVELOPER_QA_OUTPUT||path.join(root,'test-results/developer-admin-implementation'));
assert.ok(output.startsWith(path.join(root,'test-results')+path.sep));
const runtime=JSON.parse(readFileSync(path.join(output,'browser-runtime.json'),'utf8'));
assert.equal(runtime.environment.DEVELOPER_PROFILE,'local');
assert.match(runtime.environment.DEVELOPER_MONGO_URI,/^mongodb:\/\/127\.0\.0\.1:(27028|2703[0-9])\/\?replicaSet=rs0$/);
assert.ok(runtime.environment.MONGO_DB_NAME.startsWith('iraseth_local_developer_browser_'));
const env={...process.env,...runtime.environment,PYTHONDONTWRITEBYTECODE:'1'};
const python=path.join(root,'backend/.venv/Scripts/python.exe');
const children=[],checks=[],errors=[];
let browser,developer,company;
const password='Browser-fixture-'+runtime.marker+'-Only!';
const redact=s=>String(s).replace(/#(?:enroll|token|setup|reset)=[\w-]+/g,'#[capability redacted]').replace(/Bearer\s+[A-Za-z0-9_.-]+/gi,'Bearer [redacted]');
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function launch(name,executable,args,cwd,extra={}){const fd=openSync(path.join(output,name+'.log'),'a');const child=spawn(executable,args,{cwd,env:{...env,...extra},stdio:['ignore',fd,fd],windowsHide:true});children.push(child);return child;}
async function ready(url){for(let i=0;i<80;i++){try{if((await fetch(url)).ok)return}catch{}await wait(250)}throw new Error('Local service did not become ready: '+url)}
async function check(name,fn){await fn();checks.push(name);writeFileSync(path.join(output,'browser-progress.json'),JSON.stringify({checks,errors},null,2));console.log('Passed: '+name);}
function invitation(email){const messages=readdirSync(runtime.mailbox).filter(f=>f.endsWith('.json')).map(f=>({f,p:JSON.parse(readFileSync(path.join(runtime.mailbox,f),'utf8')),time:statSync(path.join(runtime.mailbox,f)).mtimeMs})).filter(x=>x.p.recipient===email).sort((a,b)=>b.time-a.time);assert.ok(messages.length,'Synthetic invitation must exist');return messages[0].p.activation_url;}
async function activate(email,newPassword=password){const context=await browser.newContext();const page=await context.newPage();page.on('pageerror',e=>errors.push(redact(e.message)));await page.goto(invitation(email));await expect(page.getByLabel('New password',{exact:true})).toBeVisible();await page.getByLabel('New password',{exact:true}).fill(newPassword);await page.getByLabel('Confirm new password',{exact:true}).fill(newPassword);await page.getByRole('button',{name:'Set password and activate',exact:true}).click();await expect(page.getByRole('heading',{name:'Your account is ready',exact:true})).toBeVisible();await page.getByRole('link',{name:'Go to staff sign in',exact:true}).click();await login(page,email,newPassword);return {context,page};}
async function login(page,email,pw=password){await page.goto((env.DEVELOPER_ACTIVATION_ORIGIN));await page.getByLabel('Email address',{exact:true}).fill(email);await page.getByLabel('Password',{exact:true}).fill(pw);await page.getByRole('button',{name:/^Sign in$/}).click();await expect(page.getByRole('heading',{name:'Inventory overview',exact:true})).toBeVisible();}
async function employeeHeaders(page){return {Authorization:'Bearer '+await page.evaluate(()=>sessionStorage.getItem('iraseth.accessToken'))};}
async function enroll(page,cdp,url){await page.goto(url);let auth=await cdp.send('WebAuthn.addVirtualAuthenticator',{options:{protocol:'ctap2',transport:'usb',hasResidentKey:true,hasUserVerification:true,isUserVerified:true,automaticPresenceSimulation:true}});await page.getByRole('button',{name:'Register first key',exact:true}).click();await expect(page.getByText('1 of 2 credentials registered',{exact:true})).toBeVisible();await cdp.send('WebAuthn.removeVirtualAuthenticator',{authenticatorId:auth.authenticatorId});auth=await cdp.send('WebAuthn.addVirtualAuthenticator',{options:{protocol:'ctap2',transport:'usb',hasResidentKey:true,hasUserVerification:true,isUserVerified:true,automaticPresenceSimulation:true}});await page.getByRole('button',{name:'Register second key',exact:true}).click();await expect(page.getByRole('button',{name:'Sign in with passkey',exact:true})).toBeVisible();await page.getByRole('button',{name:'Sign in with passkey',exact:true}).click();await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();return auth.authenticatorId;}
async function recordRequest(page,email,kind='initial_superadmin',name='Synthetic Company Superadmin'){
 await page.getByRole('navigation',{name:'Developer administration'}).getByRole('button',{name:'Account Management'}).click();await page.getByRole('tab',{name:'Authorization Requests',exact:true}).click();await page.getByRole('button',{name:'Record request',exact:true}).click();let dialog=page.getByRole('dialog');await expect(dialog).toBeVisible();await page.keyboard.press('Shift+Tab');assert.ok(await dialog.evaluate(node=>node.contains(document.activeElement)));await page.keyboard.press('Escape');await expect(dialog).not.toBeVisible();await expect(page.getByRole('button',{name:'Record request',exact:true})).toBeFocused();await page.getByRole('button',{name:'Record request',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByLabel('Recipient name',{exact:true}).fill(name);await dialog.getByLabel('Recipient email',{exact:true}).fill(email);await dialog.getByLabel('Request type',{exact:true}).selectOption(kind);await dialog.getByLabel('Company requester',{exact:true}).fill('Synthetic company representative');await dialog.getByLabel('Authorization evidence reference',{exact:true}).fill('SYNTHETIC-TEST-ONLY-'+runtime.marker);await dialog.getByRole('button',{name:'Record request',exact:true}).click();await expect(dialog).not.toBeVisible();await page.getByRole('button',{name:name,exact:true}).click();
 await page.getByRole('button',{name:'Verify request',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByLabel('Verified company contact ID',{exact:true}).fill('synthetic-management-contact');await dialog.getByLabel('Decision reason',{exact:true}).fill('Synthetic independently verified management contact');await dialog.getByRole('button',{name:'Confirm verify',exact:true}).click();await expect(dialog).not.toBeVisible();
 await page.getByRole('button',{name:'Approve request',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByLabel('Decision reason',{exact:true}).fill('Synthetic company approval for isolated browser test');await dialog.getByRole('button',{name:'Confirm approve',exact:true}).click();await expect(dialog).not.toBeVisible();
 await page.getByRole('button',{name:'Provision account',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByRole('button',{name:'Confirm provision',exact:true}).click();await expect(dialog).not.toBeVisible();await expect(page.getByRole('status')).toContainText('Invitation issued');
}
async function inviteEmployee(page,email,name,role){await page.getByRole('button',{name:'Team & Access',exact:true}).click();await page.getByRole('button',{name:'Invite employee',exact:true}).click();const dialog=page.getByRole('dialog');await dialog.getByLabel('Full name',{exact:true}).fill(name);await dialog.getByLabel('Email address',{exact:true}).fill(email);await dialog.getByLabel('Company role',{exact:true}).selectOption(role);await expect(dialog.locator('input[type=password]')).toHaveCount(0);await dialog.getByRole('button',{name:'Send invitation',exact:true}).click();await expect(dialog).not.toBeVisible();await expect(page.getByRole('status')).toContainText('recipient sets their own password');}
try{
 launch('company-server',python,['-B','-u','-c',"from app import app; app.run(host='127.0.0.1',port=int(__import__('os').environ['FLASK_PORT']),debug=False,use_reloader=False,threaded=True)"],path.join(root,'backend'));
 launch('developer-server',python,['-B','-u','developer_app.py'],path.join(root,'backend'));
 launch('developer-ui',process.execPath,[path.join(root,'developer-admin/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port',new URL(env.DEVELOPER_ORIGIN).port,'--strictPort'],path.join(root,'developer-admin'));
 launch('company-ui',process.execPath,[path.join(root,'frontend/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port',new URL(env.DEVELOPER_ACTIVATION_ORIGIN).port,'--strictPort'],path.join(root,'frontend'));
 await Promise.all([ready((env.DEVELOPER_BACKEND_ORIGIN+'/api/health')),ready((env.DEVELOPER_ORIGIN)),ready((env.DEVELOPER_ACTIVATION_ORIGIN))]);
 launch('storefront-server',process.execPath,[path.join(root,'storefront-next/node_modules/next/dist/bin/next'),'start','--hostname','127.0.0.1','--port',env.DEVELOPER_ORIGIN.includes(':5182')?'3107':'3105'],path.join(root,'storefront-next'));
 await ready(((env.DEVELOPER_ORIGIN.includes(':5182')?'http://127.0.0.1:3107':'http://127.0.0.1:3105')+'/products'));
 const executablePath=['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
 browser=await chromium.launch({headless:true,chromiumSandbox:true,...(executablePath?{executablePath}:{})});
 const devContext=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
 developer=await devContext.newPage();developer.on('pageerror',e=>errors.push(redact(e.message)));
 const cdp=await devContext.newCDPSession(developer);await cdp.send('WebAuthn.enable');
 let activeAuthenticator;
 await check('Direct developer API rejects missing gateway and unsigned company access',async()=>{
  const direct=await developer.request.get(('http://127.0.0.1:'+env.DEVELOPER_PORT+'/developer-api/status'));assert.equal(direct.status(),403);
  const anonymous=await developer.request.get((env.DEVELOPER_ORIGIN+'/developer-api/status'),{headers:{Origin:(env.DEVELOPER_ORIGIN),Authorization:'Bearer not-a-developer-session'}});assert.equal(anonymous.status(),401);
 });
 await check('Signed Python bootstrap, two virtual passkeys, developer sign-in and protected overview',async()=>{
  const enrollment=JSON.parse(readFileSync(runtime.enrollment_file,'utf8'));activeAuthenticator=await enroll(developer,cdp,enrollment.enrollment_url);
  await expect(developer.getByText('Connected',{exact:true})).toBeVisible();await expect(developer.getByText('available',{exact:true}).first()).toBeVisible();
  await developer.screenshot({path:path.join(output,'developer-overview-desktop.png'),fullPage:true});
 });
 await check('Verified company request, fresh approval and first Superadmin invitation',async()=>{await recordRequest(developer,runtime.company_super_email);});
 await check('Revoked Superadmin invitation can be reissued through the portal without another account',async()=>{
  const old=invitation(runtime.company_super_email);
  await developer.getByRole('navigation',{name:'Developer administration'}).getByRole('button',{name:'Account Management',exact:true}).click();await developer.getByRole('tab',{name:'Invitations',exact:true}).click();
  let row=developer.locator('tr').filter({hasText:runtime.company_super_email}).filter({has:developer.getByRole('button',{name:'Revoke',exact:true})});
  await row.getByRole('button',{name:'Revoke',exact:true}).click();await developer.getByRole('dialog').getByRole('button',{name:'Confirm revoke',exact:true}).click();
  await expect(developer.getByRole('dialog')).not.toBeVisible();
  row=developer.locator('tr').filter({hasText:runtime.company_super_email});
  await row.getByRole('button',{name:'Resend',exact:true}).click();await developer.getByRole('dialog').getByRole('button',{name:'Confirm resend',exact:true}).click();
  await expect(developer.getByRole('dialog')).not.toBeVisible();
  const token=new URL(old).hash.split('token=')[1];
  const rejected=await developer.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/account-activation/inspect'),{headers:{Origin:(env.DEVELOPER_ACTIVATION_ORIGIN)},data:{token}});assert.equal(rejected.status(),400);
 });
 let superAccount,boardAccount,subAccount;
 await check('Recipient-controlled first Superadmin activation and existing Inventory login',async()=>{
  superAccount=await activate(runtime.company_super_email);company=superAccount.page;
  await company.getByRole('button',{name:'All Products',exact:true}).click();await expect(company.getByRole('heading',{name:'All Products',exact:true})).toBeVisible();
  await company.getByRole('button',{name:'Team & Access',exact:true}).click();await expect(company.getByRole('heading',{name:'Staff accounts',exact:true})).toBeVisible();
 });
 await check('Company Superadmin invites Board and Sub-Admin without choosing employee passwords',async()=>{
  await inviteEmployee(company,runtime.board_email,'Synthetic Board Admin','admin');await inviteEmployee(company,runtime.sub_email,'Synthetic Sub-Admin','subadmin');
  boardAccount=await activate(runtime.board_email);subAccount=await activate(runtime.sub_email);
 });
 await check('Board read-only and cross-authentication boundaries enforced by direct API',async()=>{
  const headers=await employeeHeaders(boardAccount.page);
  let result=await boardAccount.page.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/products'),{headers,data:{}});assert.equal(result.status(),403);
  result=await boardAccount.page.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/v2/orders/unknown/approve'),{headers,data:{}});assert.equal(result.status(),403);
  result=await boardAccount.page.request.get((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/users'),{headers});assert.equal(result.status(),403);
  result=await boardAccount.page.request.get((env.DEVELOPER_ORIGIN+'/developer-api/status'),{headers:{...headers,Origin:(env.DEVELOPER_ORIGIN)}});assert.equal(result.status(),401);
  result=await developer.request.get((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/auth/me'));assert.equal(result.status(),401);
  await expect(boardAccount.page.getByRole('button',{name:'Team & Access',exact:true})).toHaveCount(0);
 });
 const productId='PORTAL-BROWSER-'+runtime.marker, productName='Manual portal workflow product '+runtime.marker;
 await check('Sub-Admin manual product entry/edit, stock receipt/release and order fulfillment',async()=>{
  const page=subAccount.page;await page.getByRole('button',{name:'All Products',exact:true}).click();await page.getByRole('button',{name:'Add product',exact:true}).click();
  await page.getByLabel('Product name *',{exact:true}).fill(productName);await page.getByLabel('Product ID / SKU *',{exact:true}).fill(productId);await page.getByLabel('Category *',{exact:true}).fill('Synthetic browser verification');await page.getByLabel('Unit *',{exact:true}).fill('pcs');await page.getByRole('button',{name:'Save Product',exact:true}).click();await expect(page.getByRole('heading',{name:'All Products',exact:true})).toBeVisible();
  const row=page.locator(`tr[data-product-id="${productId}"]`);await row.getByRole('button',{name:'Edit metadata for '+productName,exact:true}).click();await page.getByLabel('Description (optional)',{exact:true}).fill('Synthetic approved manual metadata, no historical import.');await page.getByRole('button',{name:'Save changes',exact:true}).click();
  await page.getByRole('button',{name:'Batch Inventory',exact:true}).click();await page.getByRole('button',{name:'Receive stock',exact:true}).click();let dialog=page.getByRole('dialog');await dialog.getByRole('combobox').first().selectOption(productId);await dialog.getByLabel('Lot number',{exact:true}).fill('SYNTHETIC-LOT');await dialog.getByLabel('Expiry date',{exact:true}).fill('2030-12-31');await dialog.getByLabel('Quantity',{exact:true}).fill('12');await dialog.getByRole('button',{name:'Save changes',exact:true}).click();await expect(dialog).not.toBeVisible();
  const headers=await employeeHeaders(page);
  let result=await page.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/v2/inventory/release'),{headers:{...headers,'Idempotency-Key':crypto.randomUUID()},data:{product_id:productId,qty:1,reason:'Synthetic isolated release'}});assert.equal(result.status(),200);
  result=await page.request.delete((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/products/')+productId,{headers});assert.ok([403,409].includes(result.status()));
  result=await page.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/orders'),{data:{client:'Synthetic customer',email:'synthetic-customer@example.invalid',facility:'Synthetic test facility',lines:[{id:productId,qty:1}]}});assert.equal(result.status(),201);const order=await result.json();
  for(const action of ['approve','fulfill']){result=await page.request.post(`${env.DEVELOPER_ACTIVATION_ORIGIN}/api/v2/orders/${order.id}/${action}`,{headers:{...headers,'Idempotency-Key':crypto.randomUUID()},data:{}});assert.equal(result.status(),200)}
 });
 await check('Manual product publication reaches unchanged Next.js storefront',async()=>{
  const context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage();await page.goto(((env.DEVELOPER_ORIGIN.includes(':5182')?'http://127.0.0.1:3107':'http://127.0.0.1:3105')+'/products'));await expect(page.getByRole('heading',{name:productName,exact:true})).toBeVisible();await page.screenshot({path:path.join(output,'manual-product-storefront.png'),fullPage:true});await context.close();
 });
 await check('Deactivation rejects existing sessions and login; controlled reactivation/recovery works',async()=>{
  await company.getByRole('button',{name:'Team & Access',exact:true}).click();await company.getByRole('button',{name:'Refresh staff accounts',exact:true}).click();let row=company.locator('tr').filter({hasText:runtime.sub_email}).first();await row.getByRole('button',{name:'Deactivate',exact:true}).click();let dialog=company.getByRole('dialog');await dialog.getByLabel('Authorization reason',{exact:true}).fill('Synthetic authorized deactivation');await dialog.getByRole('button',{name:'Confirm action',exact:true}).click();await expect(dialog).not.toBeVisible();
  let result=await subAccount.page.request.get((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/auth/me'),{headers:await employeeHeaders(subAccount.page)});assert.equal(result.status(),401);
  result=await subAccount.page.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/auth/login'),{data:{email:runtime.sub_email,password}});assert.equal(result.status(),401);
  row=company.locator('tr').filter({hasText:runtime.sub_email}).first();await row.getByRole('button',{name:'Reactivate',exact:true}).click();dialog=company.getByRole('dialog');await dialog.getByLabel('Authorization reason',{exact:true}).fill('Synthetic authorized reactivation');await dialog.getByRole('button',{name:'Confirm action',exact:true}).click();await expect(dialog).not.toBeVisible();
  await row.getByRole('button',{name:'Password recovery',exact:true}).click();dialog=company.getByRole('dialog');await dialog.getByRole('button',{name:'Confirm action',exact:true}).click();await expect(dialog).not.toBeVisible();
  const recovered=await activate(runtime.sub_email,password+'-renewed');result=await recovered.page.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/auth/login'),{data:{email:runtime.sub_email,password}});assert.equal(result.status(),401);await recovered.context.close();
  await company.screenshot({path:path.join(output,'team-access-lifecycle.png'),fullPage:true});
 });
 await check('Employee forgotten-password UI delivers one-use recovery and preserves Superadmin approval requirements',async()=>{
  const context=await browser.newContext();const page=await context.newPage();
  await page.goto((env.DEVELOPER_ACTIVATION_ORIGIN));await page.getByRole('link',{name:'Forgot your password?',exact:true}).click();
  await page.getByLabel('Email address',{exact:true}).fill(runtime.board_email);await page.getByRole('button',{name:'Send recovery instructions',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('If this account is eligible');
  const recovered=await activate(runtime.board_email,'Browser-forgotten-'+runtime.marker+'-Only!');await recovered.context.close();
  const before=readdirSync(runtime.mailbox).length;
  await page.getByLabel('Email address',{exact:true}).fill(runtime.company_super_email);await page.getByRole('button',{name:'Send recovery instructions',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('Superadmin recovery requires company authorization');
  assert.equal(readdirSync(runtime.mailbox).length,before);await context.close();
 });
 await check('Developer activity/maintenance/security pages use live state and mobile navigation',async()=>{
  const nav=developer.getByRole('navigation',{name:'Developer administration'});for(const name of ['Account Management','System Activity','System Monitoring','Maintenance','Developer Security','My Profile']){await nav.getByRole('button',{name}).click();await expect(developer.getByRole('heading',{name,exact:true})).toBeVisible();}
  await nav.getByRole('button',{name:'System Activity'}).click();await expect(developer.getByText('Audit chains verified',{exact:true})).toBeVisible();
  await developer.setViewportSize({width:390,height:844});await developer.getByRole('button',{name:'Open navigation',exact:true}).click();await nav.getByRole('button',{name:'Overview'}).click();await expect(developer.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();assert.ok(await developer.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await developer.screenshot({path:path.join(output,'developer-overview-mobile.png'),fullPage:true});await developer.setViewportSize({width:1440,height:1000});
 });
 await check('Gateway-origin/CSRF and company privileged-grant restrictions reject direct attacks',async()=>{
  let result=await developer.request.post((env.DEVELOPER_ORIGIN+'/developer-api/requests'),{headers:{Origin:(env.DEVELOPER_ORIGIN)},data:{}});assert.equal(result.status(),403);
  result=await developer.request.post((env.DEVELOPER_ORIGIN+'/developer-api/requests'),{headers:{Origin:'https://untrusted.invalid'},data:{}});assert.equal(result.status(),403);
  result=await company.request.post((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/users'),{headers:await employeeHeaders(company),data:{name:'Must be refused',email:'unapproved@example.invalid',role:'superadmin'}});assert.equal(result.status(),403);
  result=await company.request.patch((env.DEVELOPER_ACTIVATION_ORIGIN+'/api/users/')+runtime.company_super_email,{headers:await employeeHeaders(company),data:{is_active:false}});assert.equal(result.status(),409);
 });
 await check('Fresh passkey verification, replacement credential and protected key revocation',async()=>{
  const nav=developer.getByRole('navigation',{name:'Developer administration'});await nav.getByRole('button',{name:'Developer Security'}).click();
  await developer.getByRole('button',{name:'Verify identity',exact:true}).click();await expect(developer.getByRole('status')).toContainText('Fresh identity verification complete');
  await cdp.send('WebAuthn.removeVirtualAuthenticator',{authenticatorId:activeAuthenticator});const replacement=await cdp.send('WebAuthn.addVirtualAuthenticator',{options:{protocol:'ctap2',transport:'usb',hasResidentKey:true,hasUserVerification:true,isUserVerified:true,automaticPresenceSimulation:true}});activeAuthenticator=replacement.authenticatorId;
  await developer.getByRole('button',{name:'Register replacement key',exact:true}).click();let dialog=developer.getByRole('dialog');await dialog.getByLabel('Security key label',{exact:true}).fill('Replacement browser key');await dialog.getByRole('button',{name:'Confirm key add',exact:true}).click();
  await expect(developer.getByRole('button',{name:'Sign in with passkey',exact:true})).toBeVisible();await developer.getByRole('button',{name:'Sign in with passkey',exact:true}).click();await expect(developer.getByRole('heading',{name:'Developer Security',exact:true})).toBeVisible();
  const primary=developer.locator('.record-list>div').filter({hasText:'Primary security key'});await primary.getByRole('button',{name:'Revoke key',exact:true}).click();dialog=developer.getByRole('dialog');await dialog.getByRole('button',{name:'Confirm revoke key',exact:true}).click();
  await expect(developer.getByRole('button',{name:'Sign in with passkey',exact:true})).toBeVisible();await developer.getByRole('button',{name:'Sign in with passkey',exact:true}).click();await expect(developer.getByText('Primary security key',{exact:true})).toHaveCount(0);await nav.getByRole('button',{name:'Overview'}).click();
 });
 await check('One-signature emergency recovery refused; two-signature CLI revokes prior developer access',async()=>{
  let result=spawnSync(python,['-B',path.join(root,'backend/tools/bootstrap_developer_access.py'),'--recover','--apply','--confirm-environment',env.DEVELOPER_ENVIRONMENT,'--approval-file',runtime.refused_recovery_file,'--output',runtime.recovery_output+'.refused'],{cwd:path.join(root,'backend'),env,encoding:'utf8',windowsHide:true});assert.equal(result.status,2);
  result=spawnSync(python,['-B',path.join(root,'backend/tools/bootstrap_developer_access.py'),'--recover','--apply','--confirm-environment',env.DEVELOPER_ENVIRONMENT,'--approval-file',runtime.recovery_file,'--output',runtime.recovery_output],{cwd:path.join(root,'backend'),env,encoding:'utf8',windowsHide:true});assert.equal(result.status,0,'Synthetic recovery CLI must complete');
  const denied=await developer.request.get((env.DEVELOPER_ORIGIN+'/developer-api/status'),{headers:{Origin:(env.DEVELOPER_ORIGIN)}});assert.equal(denied.status(),401);
  await cdp.send('WebAuthn.removeVirtualAuthenticator',{authenticatorId:activeAuthenticator});const recovery=JSON.parse(readFileSync(runtime.recovery_output,'utf8'));activeAuthenticator=await enroll(developer,cdp,recovery.enrollment_url);
 });
 await check('Unchanged Storefront public pages and Ask Iraseth across four screen sizes',async()=>{
  const context=await browser.newContext();const page=await context.newPage();
  for(const route of ['/','/about','/contact','/products','/track-order']){const response=await page.goto(((env.DEVELOPER_ORIGIN.includes(':5182')?'http://127.0.0.1:3107':'http://127.0.0.1:3105'))+route);assert.equal(response.status(),200);await expect(page.locator('main')).toBeVisible()}
  await context.close();
  const result=spawnSync(process.execPath,[path.join(root,'storefront-next/tests/chat-browser.mjs')],{cwd:path.join(root,'storefront-next'),env:{...env,CHAT_TEST_ORIGIN:((env.DEVELOPER_ORIGIN.includes(':5182')?'http://127.0.0.1:3107':'http://127.0.0.1:3105')),CHAT_TEST_OUTPUT:path.join(output,'chat-ui')},encoding:'utf8',windowsHide:true,timeout:120000});
  assert.equal(result.status,0,'Existing Ask Iraseth browser regression must pass: '+redact(result.stderr));
 });
 assert.equal(errors.length,0,'No browser runtime errors');
 writeFileSync(path.join(output,'browser-report.json'),JSON.stringify({status:'passed',checks,browser_runtime_errors:errors,authenticator:'Chromium virtual CTAP2 authenticators; real library verification',gateway:'Explicit local signed proxy, not production',database:'Verified disposable instance: '+new URL(env.DEVELOPER_MONGO_URI).port,original_database_writes:0},null,2));
 console.log('All '+checks.length+' integrated browser check groups passed.');
}catch(error){
 writeFileSync(path.join(output,'browser-report.json'),JSON.stringify({status:'failed',checks,error:redact(error.message),browser_runtime_errors:errors},null,2));
 if(developer)await developer.screenshot({path:path.join(output,'browser-failure-developer.png'),fullPage:true}).catch(()=>{});
 if(company)await company.screenshot({path:path.join(output,'browser-failure-company.png'),fullPage:true}).catch(()=>{});
 throw new Error(redact(error.message));
}finally{
 if(browser)await browser.close();for(const child of children.reverse())if(child.exitCode===null)child.kill();
}
