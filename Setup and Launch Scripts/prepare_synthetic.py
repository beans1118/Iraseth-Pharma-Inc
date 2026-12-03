"""Prepare a NEW, isolated synthetic review fixture; never resets an existing DB."""
from pathlib import Path
import argparse,base64,hashlib,json,os,secrets,socket,subprocess,sys,time
from datetime import datetime,timedelta,timezone
from io import BytesIO
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont
from pymongo import MongoClient
WORK=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--source-root',required=True);parser.add_argument('--initialize-new-synthetic',action='store_true');args=parser.parse_args()
assert args.initialize_new_synthetic,'Explicit new-fixture setup required.'
ROOT=Path(args.source_root).resolve();assert ROOT==WORK and (ROOT/'backend/app.py').is_file()
assert not (ROOT/'backend/.env').exists() and not (ROOT/'.env').exists(),'Use a fresh clone without backend/.env for presentation setup.'
sys.path.insert(0,str(ROOT/'backend'));os.environ['PYTHONDONTWRITEBYTECODE']='1'
private=WORK/'.iraseth-review/private';private.mkdir(parents=True,exist_ok=True)
(WORK/'.iraseth-review/reports').mkdir(parents=True,exist_ok=True)
assert not (private/'runtime.json').exists(),'Existing fixture preserved; use the launcher to reopen.'
acl_script="$ErrorActionPreference='Stop'; $taskPath=$args[0]; $sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User; $acl=New-Object System.Security.AccessControl.DirectorySecurity; $acl.SetOwner($sid); $acl.SetAccessRuleProtection($true,$false); $rule=New-Object System.Security.AccessControl.FileSystemAccessRule($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow'); $acl.AddAccessRule($rule); Set-Acl -LiteralPath $taskPath -AclObject $acl"
# PowerShell -Command does not expose the following argument as $args reliably;
# pass the literal task-owned path through a dedicated environment variable.
acl_script=acl_script.replace('$taskPath=$args[0]','$taskPath=$env:IRASETH_REVIEW_PRIVATE_PATH')
if not (private/'instance.json').exists():subprocess.run(['powershell.exe','-NoProfile','-Command',acl_script],env={**os.environ,'IRASETH_REVIEW_PRIVATE_PATH':str(private)},check=True,creationflags=subprocess.CREATE_NO_WINDOW)
def free(port):
    with socket.socket() as s:s.settimeout(.2);return s.connect_ex(('127.0.0.1',port))!=0
assert all(free(p) for p in [3117,3108,3109,5025,5178]),'A review application port is occupied; preserve that process and resolve the conflict before first-time setup.'
retained=json.loads((private/'instance.json').read_text()) if (private/'instance.json').exists() else None
if retained:
    storage=Path(retained['path']).resolve();assert storage.is_relative_to(private.resolve()) and retained['port']==27031
    marker=storage.name.removeprefix('mongo-');assert not free(27031),'Retained preparation server stopped; inspect it explicitly.'
else:
    assert free(27031),'27031 is occupied; no process will be stopped.'
    marker=uuid4().hex[:10];storage=private/('mongo-'+marker);storage.mkdir()
binary=Path('C:/Program Files/MongoDB/Server/9.0/bin/mongod.exe');assert binary.is_file()
log=storage/'mongod.log'
proc=None if retained else subprocess.Popen([str(binary),'--dbpath',str(storage),'--port','27031','--bind_ip','127.0.0.1','--replSet','rs0','--logpath',str(log)],creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
client=MongoClient('mongodb://127.0.0.1:27031',directConnection=True,serverSelectionTimeoutMS=800)
for _ in range(80):
    try:client.admin.command('ping');break
    except Exception:time.sleep(.25)
assert Path(client.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve()==storage
if not retained:client.admin.command('replSetInitiate',{'_id':'rs0','members':[{'_id':0,'host':'127.0.0.1:27031'}]})
for _ in range(100):
    if client.admin.command('hello').get('isWritablePrimary'):break
    time.sleep(.2)
assert client.admin.command('hello')['hosts']==['127.0.0.1:27031']
uri='mongodb://127.0.0.1:27031/?replicaSet=rs0';database='iraseth_local_design_'+marker
client.close();client=MongoClient(uri,serverSelectionTimeoutMS=5000);client.admin.command('ping')
assert not client[database].list_collection_names()
ports={'original':3117,'finorio':3108,'growthpilot':3109,'company_api':5025,'dashboard':5178}
conflicts={}
assert all(free(p) for p in ports.values()),'An official review port is occupied; no alternate port is selected and no existing process is stopped.'

env={'APP_ENV':'testing','DEPLOYMENT_ENVIRONMENT':'','MONGO_URI':uri,'MONGO_DB_NAME':database,'BATCH_MODE':'true','JWT_SECRET':secrets.token_urlsafe(48),'SOCKET_AUTH_REQUIRED':'true',
 'SMTP_HOST':'','SMTP_USER':'','SMTP_PASSWORD':'','ACCOUNT_SMTP_HOST':'','ACCOUNT_SMTP_USERNAME':'','ACCOUNT_SMTP_PASSWORD':'','EMAIL_ASYNC':'false',
 'CORS_ORIGINS':','.join('http://'+host+':'+str(p) for p in ports.values() for host in ['localhost','127.0.0.1']),
 'ACCOUNT_ENVIRONMENT':'design_'+marker,'ACCOUNT_ACTIVATION_ORIGIN':'http://localhost:'+str(ports['dashboard']),'ACCOUNT_INVITATION_TRANSPORT':'local-mailbox','ACCOUNT_LOCAL_MAILBOX':str(private/'mailbox'),
 'VITE_API_BASE_URL':'','VITE_DEV_API_TARGET':'http://127.0.0.1:'+str(ports['company_api']),'CATALOG_API_BASE_URL':'http://127.0.0.1:'+str(ports['company_api']),
 'NEXT_PUBLIC_STAFF_LOGIN_URL':'http://localhost:'+str(ports['dashboard']),'TECHNICAL_REPORTING_KEY':secrets.token_urlsafe(48),'PYTHONDONTWRITEBYTECODE':'1','NEXT_TELEMETRY_DISABLED':'1','FLASK_DEBUG':'false','BACKUP_DIR':str(private/'backups')}
os.environ.update(env)
from modules.accounts.transport import private_output
info=retained or {'path':str(storage),'pid':proc.pid,'port':27031,'started_for':'storefront-design-alternatives-20261203'}
proof=ROOT/'.iraseth-review/reports/instance.json'
if proof.exists():assert json.loads(proof.read_text())==info,'Existing unrelated task proof preserved.'
else:proof.parent.mkdir(parents=True,exist_ok=True);proof.write_text(json.dumps(info,indent=2))
if not retained:private_output(private/'instance.json',json.dumps(info))
from tools.setup_local_empty import run
assert run(client[database],uri,apply=True)['status']=='empty-initialized'
from app import app
from extensions import db
from utils.security import hash_password
assert db.name==database and db.client.address==('127.0.0.1',27031)
password=secrets.token_urlsafe(28)
accounts=[]
for role in ['superadmin','subadmin','admin']:
    email='review-'+role+'-'+marker+'@example.invalid'
    db.users.insert_one({'name':'Synthetic Review '+role,'email':email,'role':role,'password_hash':hash_password(password),'is_active':True,'account_status':'active'})
    accounts.append({'role':role,'email':email})
names=['Clinical Thermometer','Examination Gloves','Patient Underpad','Specimen Container','Diagnostic Test Kit','Blood Collection Tube','Microfusion Set','Laboratory Pipette','Protective Mask','Gauze Dressing','Specimen Rack','Sterile Syringe']
categories=['Diagnostics','Medical Supplies','Laboratory','Patient Care'];images=[]
try:font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',22)
except OSError:font=ImageFont.load_default()
for kind in range(4):
    image=Image.new('RGB',(720,720),'#f5f8fc');draw=ImageDraw.Draw(image)
    draw.ellipse((130,560,590,625),fill='#dfe7f1')
    if kind==0:
        draw.rounded_rectangle((205,120,515,555),radius=32,fill='white',outline='#a1b2c8',width=3);draw.rounded_rectangle((240,165,480,330),radius=12,fill='#e8f1ff',outline='#1461c3',width=3);draw.line((270,270,310,270,332,230,355,290,380,250,450,250),fill='#1461c3',width=6);draw.ellipse((320,385,400,465),fill='#1461c3');draw.rounded_rectangle((275,495,445,513),radius=5,fill='#d8e5f5')
    elif kind==1:
        draw.rounded_rectangle((165,210,555,565),radius=12,fill='white',outline='#a1b2c8',width=3);draw.rectangle((165,210,555,305),fill='#1461c3');draw.rounded_rectangle((245,165,475,240),radius=28,fill='#d9e8fb',outline='#8ba5c7',width=3);draw.rectangle((335,365,385,465),fill='#cf1e2a');draw.rectangle((310,390,410,440),fill='#cf1e2a')
    elif kind==2:
        for x,y in [(220,180),(320,150),(420,195)]:draw.rounded_rectangle((x,y,x+70,545),radius=30,fill='white',outline='#9fb4cc',width=3);draw.rectangle((x,y,x+70,y+65),fill=['#1461c3','#cf1e2a','#152b69'][(x//100)%3]);draw.rectangle((x+13,370,x+57,480),fill='#e8f1ff')
    else:
        draw.rounded_rectangle((175,190,550,535),radius=18,fill='white',outline='#adc0d7',width=3);draw.rounded_rectangle((205,225,520,505),radius=10,fill='#e8f1ff');draw.line((240,275,485,275),fill='white',width=15);draw.line((240,330,485,330),fill='white',width=15);draw.line((240,385,485,385),fill='white',width=15);draw.line((240,440,485,440),fill='white',width=15)
    draw.text((215,655),'SYNTHETIC REVIEW SAMPLE',fill='#526782',font=font)
    output=BytesIO();image.save(output,'PNG',optimize=True);images.append('data:image/png;base64,'+base64.b64encode(output.getvalue()).decode())
from modules.inventory import service as inventory
now=datetime.now(timezone.utc)
ids=[]
for i in range(32):
    pid='REVIEW-'+marker+'-'+str(i).zfill(3);ids.append(pid)
    name='Review '+names[i%len(names)]+(' '+str(i//len(names)+1) if i>=len(names) else '')
    db.products.insert_one({'id':pid,'name':name,'description':'Synthetic local design-review sample. This record demonstrates the catalog layout and is not an actual product offer.',
        'category':categories[i%4],'brand':'Synthetic Review '+('A' if i%2==0 else 'B'),'manufacturer':'','unit':'Review box','sku':pid,'identity_status':'confirmed',
        'quantity':0,'baseline_qty':0,'price':125.0+i*20,'storefront_price':None if i%3==0 else 125.0+i*20,'storefront_visible':True,'created_at':(now+timedelta(seconds=i)).isoformat(),
        'image':images[i%4],'images':[images[i%4],images[(i+1)%4],images[(i+2)%4]],'key_features':['Synthetic catalog demonstration only'],
        'specifications':[{'label':'Review identifier','value':pid},{'label':'Demonstration use','value':'Local design comparison'}]})
    if i%5!=4:inventory.receive(pid,'REVIEW-LOT-'+str(i),(now.date()+timedelta(days=720)).isoformat(),40,accounts[1]['email'],'review-receipt-'+marker+'-'+str(i))
reference='RFQ-'+secrets.token_hex(6).upper();order_id='PO-REVIEW-'+marker.upper();customer='review-customer-'+marker+'@example.invalid'
db.quotations.insert_one({'id':reference,'idempotency_key':reference,'status':'Accepted','order_id':order_id,'created_at':now.isoformat(),'updated_at':now.isoformat(),'fullName':'Private Synthetic Review Customer','email':customer,'phone':'Synthetic phone','company':'Synthetic Review Organization','notes':'Private synthetic note','items':[{'id':ids[0],'name':'Review Clinical Thermometer','quantity':1,'public_price_at_inquiry':None}]})
db.orders.insert_one({'id':order_id,'source_inquiry_id':reference,'status':'Pending','email':customer,'client':'Private Synthetic Review Customer','facility':'Synthetic Review Organization','created_at':now.isoformat(),'lines':[{'id':ids[0],'name':'Review Clinical Thermometer','quantity':1,'qty':1}]})
runtime={'task':'storefront-design-alternatives-20261203','source_root':str(ROOT),'marker':marker,'environment':env,'instance':info,'ports':ports,'conflicts':conflicts,'database':database,'product_ids':ids,'accounts':accounts,'password':password,'sample_reference':reference,'sample_order_id':order_id,'customer_email':customer,'proof':str(proof)}
private_output(private/'runtime.json',json.dumps(runtime,indent=2))
public={'synthetic_only':True,'real_accounts_created':0,'actual_emails_sent':0,'catalog_records':32,'sample_tracking_reference':reference,'urls':{{'original':'Original Storefront','finorio':'Storefront 1.0','growthpilot':'Storefront 2.0'}[k]:'http://localhost:'+str(ports[k]) for k in ['original','finorio','growthpilot']},'common_api':'http://127.0.0.1:'+str(ports['company_api']),'mongo_port':27031,'port_conflicts':conflicts,'original_3107':'Not used by this launcher'}
(WORK/'.iraseth-review/reports/presentation.json').write_text(json.dumps(public,indent=2));print('New isolated synthetic environment prepared. No original database writes, real accounts or actual emails.');print(json.dumps(public,indent=2))
