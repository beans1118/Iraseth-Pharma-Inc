"""Idempotent local presentation launcher. Never initializes or resets a DB."""
from pathlib import Path
import argparse,json,os,socket,subprocess,sys,time,urllib.request,ctypes
from ctypes import wintypes
from pymongo import MongoClient
WORK=Path(__file__).resolve().parents[1];private=WORK/'.iraseth-review/private';HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('action',choices=['start','status','stop-review']);args=parser.parse_args()
runtime=json.loads((private/'runtime.json').read_text());ROOT=WORK;assert Path(runtime['source_root']).resolve()==ROOT;ports=runtime['ports'];env={**os.environ,**runtime['environment']}
env['IRASETH_REVIEW_TEST_MAIL']='0'
assert ports=={'original':3117,'finorio':3108,'growthpilot':3109,'company_api':5025,'dashboard':5178}
assert runtime['database'].startswith('iraseth_local_design_') and env['MONGO_DB_NAME']==runtime['database'] and env['MONGO_URI']=='mongodb://127.0.0.1:27031/?replicaSet=rs0'
state_file=private/'services.json';state=json.loads(state_file.read_text()) if state_file.exists() else {}
def save():state_file.write_text(json.dumps(state,indent=2))
def listening(port):
    with socket.socket() as s:s.settimeout(.25);return s.connect_ex(('127.0.0.1',port))==0
def owner(port):
    text=subprocess.check_output(['netstat.exe','-ano','-p','tcp'],creationflags=subprocess.CREATE_NO_WINDOW).decode(errors='replace')
    for line in text.splitlines():
        parts=line.split()
        if len(parts)>=5 and parts[0]=='TCP' and parts[1].endswith(':'+str(port)) and parts[-2]=='LISTENING':return {'ProcessId':int(parts[-1])}
    return None
def process_identity(pid):
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)]
    kernel.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    handle=kernel.OpenProcess(0x1000,False,pid);assert handle,'Cannot inspect task process identity.'
    try:
        created,exited,system,user=[wintypes.FILETIME() for _ in range(4)]
        assert kernel.GetProcessTimes(handle,ctypes.byref(created),ctypes.byref(exited),ctypes.byref(system),ctypes.byref(user))
        buffer=ctypes.create_unicode_buffer(32768);length=wintypes.DWORD(len(buffer))
        assert kernel.QueryFullProcessImageNameW(handle,0,buffer,ctypes.byref(length))
        return {'created':(created.dwHighDateTime<<32)|created.dwLowDateTime,'executable':buffer.value.lower()}
    finally:kernel.CloseHandle(handle)
def managed(name,port):
    actual=owner(port);expected=state.get(name)
    assert actual and expected,'Occupied unrecorded task port; no process will be stopped.'
    actual_pid=actual['ProcessId'];identity=process_identity(actual_pid)
    if expected.get('listener_pid')==actual_pid and expected.get('listener_identity')==identity:return actual
    assert process_identity(expected['pid'])==expected['identity'],'Recorded launcher process identity changed.'
    if actual_pid!=expected['pid']:
        class Entry(ctypes.Structure):
            _fields_=[('dwSize',wintypes.DWORD),('cntUsage',wintypes.DWORD),('th32ProcessID',wintypes.DWORD),('th32DefaultHeapID',ctypes.c_size_t),('th32ModuleID',wintypes.DWORD),('cntThreads',wintypes.DWORD),('th32ParentProcessID',wintypes.DWORD),('pcPriClassBase',wintypes.LONG),('dwFlags',wintypes.DWORD),('szExeFile',wintypes.WCHAR*260)]
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD];kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
        kernel.Process32FirstW.argtypes=[wintypes.HANDLE,ctypes.POINTER(Entry)];kernel.Process32NextW.argtypes=[wintypes.HANDLE,ctypes.POINTER(Entry)]
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        snapshot=kernel.CreateToolhelp32Snapshot(2,0);parents={};entry=Entry();entry.dwSize=ctypes.sizeof(entry)
        try:
            found=kernel.Process32FirstW(snapshot,ctypes.byref(entry))
            while found:
                parents[entry.th32ProcessID]=entry.th32ParentProcessID;found=kernel.Process32NextW(snapshot,ctypes.byref(entry))
        finally:kernel.CloseHandle(snapshot)
        ancestor=actual_pid
        for _ in range(6):
            ancestor=parents.get(ancestor)
            if ancestor==expected['pid']:break
        assert ancestor==expected['pid'],'Listener is not a verified child of the task launcher; no process will be stopped.'
    expected['listener_pid']=actual_pid;expected['listener_identity']=identity;save()
    return actual
def launch(name,port,exe,cmd,cwd,signature,extra=None):
    if listening(port):managed(name,port);return
    logs=private/'logs';logs.mkdir(exist_ok=True)
    with (logs/(name+'.log')).open('ab') as output:
        p=subprocess.Popen([str(exe),*map(str,cmd)],cwd=cwd,env={**env,**(extra or {})},stdout=output,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP)
    state[name]={'pid':p.pid,'port':port,'signature':signature,'identity':process_identity(p.pid)};save()
    for _ in range(160):
        if listening(port):managed(name,port);return
        if p.poll() is not None:raise RuntimeError(name+' stopped; see private task logs.')
        time.sleep(.25)
    raise RuntimeError(name+' did not start; no unrelated process was changed.')
def verify_database():
    assert runtime['instance']['port']==27031
    storage=Path(runtime['instance']['path']).resolve();assert storage.is_relative_to(private.resolve()) and (storage/'WiredTiger').exists()
    if not listening(27031):
        binary=Path('C:/Program Files/MongoDB/Server/9.0/bin/mongod.exe')
        # The first setup process may have a different PID, but restarting only
        # this exact retained task storage is authorized.
        launch('mongo',27031,binary,['--dbpath',storage,'--port','27031','--bind_ip','127.0.0.1','--replSet','rs0','--logpath',storage/'mongod.log','--logappend'],WORK,str(storage))
    with MongoClient('mongodb://127.0.0.1:27031',directConnection=True,serverSelectionTimeoutMS=3000) as client:
        assert Path(client.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve()==storage
        for _ in range(100):
            if client.admin.command('hello').get('isWritablePrimary'):break
            time.sleep(.3)
        assert client.admin.command('hello')['hosts']==['127.0.0.1:27031'] and client.admin.command('hello').get('isWritablePrimary')
        assert client[runtime['database']].system_metadata.find_one({'_id':'batch_mode_ready','approved':True})
        assert client[runtime['database']].products.count_documents({'id':{'$in':runtime['product_ids']}})==32
def request(url):
    for _ in range(100):
        try:
            with urllib.request.urlopen(url,timeout=3) as r:
                if r.status==200:return
        except Exception:time.sleep(.3)
    raise RuntimeError('Service readiness check failed: '+url)
if args.action=='stop-review':
    import signal
    for name in ['finorio','growthpilot','original','dashboard','company-api']:
        key='company_api' if name=='company-api' else name
        if listening(ports[key]):
            actual=managed(name,ports[key]);os.kill(actual['ProcessId'],signal.SIGTERM)
    print('Stopped only the five verified task-owned review application services; databases and earlier review environment retained.');raise SystemExit(0)
verify_database()
if args.action=='start':
    python=ROOT/'backend/.venv/Scripts/python.exe';node='node.exe'
    launch('company-api',ports['company_api'],python,['-B','-u',HERE/'company_runtime.py'],ROOT/'backend','company_runtime.py')
    launch('dashboard',ports['dashboard'],node,[ROOT/'frontend/node_modules/vite/bin/vite.js','preview','--host','127.0.0.1','--port',ports['dashboard'],'--strictPort'],ROOT/'frontend',str(ROOT/'frontend/node_modules/vite/bin/vite.js'))
    for name,folder in [('original','storefront-next'),('finorio','Storefront 1.0'),('growthpilot','Storefront 2.0')]:
        project=WORK/folder
        cli=project/'node_modules/next/dist/bin/next'
        assert (project/'.next/BUILD_ID').is_file(),folder+' needs its production build first.'
        launch(name,ports[name],node,[cli,'start','--hostname','127.0.0.1','--port',ports[name]],project,str(cli),{'NEXT_PUBLIC_REVIEW_ORIGIN':'http://localhost:'+str(ports[name])})
for name in ['company_api','dashboard','original','finorio','growthpilot']:
    suffix='/api/ready' if name=='company_api' else '/products' if name in ['original','finorio','growthpilot'] else '/'
    request('http://127.0.0.1:'+str(ports[name])+suffix)
summary={'status':'ready','mongo_port':27031,'storage_verified':True,'same_company_api':env['CATALOG_API_BASE_URL'],'urls':{{'original':'Original Storefront','finorio':'Storefront 1.0','growthpilot':'Storefront 2.0'}[n]:'http://localhost:'+str(ports[n]) for n in ['original','finorio','growthpilot']},'real_accounts':0,'actual_emails':0,'checked_at':time.time(),'processes':state}
from datetime import datetime,timezone
run=WORK/'.iraseth-review/reports/launcher-runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');run.mkdir(parents=True)
(run/'status.json').write_text(json.dumps(summary,indent=2))
print('All three Storefront versions are ready. Open these URLs in separate tabs:')
for name,url in summary['urls'].items():print(name+': '+url)
print('Services stay available after closing this launcher. Reopen it to check/restart only recorded task-owned services.')
