"""Run the unchanged Company Flask app against the verified review fixture."""
from pathlib import Path
import json,os,sys
from pymongo import MongoClient
WORK=Path(__file__).resolve().parents[1];runtime=json.loads((WORK/'.iraseth-review/private/runtime.json').read_text());ROOT=WORK;assert Path(runtime['source_root']).resolve()==ROOT
env=runtime['environment'];assert not (ROOT/'backend/.env').exists() and not (ROOT/'.env').exists(), 'Use a fresh clone for this demo.'
assert env['MONGO_URI']=='mongodb://127.0.0.1:27031/?replicaSet=rs0' and env['MONGO_DB_NAME'].startswith('iraseth_local_design_')
with MongoClient(env['MONGO_URI'],directConnection=True,serverSelectionTimeoutMS=3000) as client:
    assert Path(client.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve()==Path(runtime['instance']['path']).resolve()
    assert client.admin.command('hello')['hosts']==['127.0.0.1:27031']
assert not any(env.get(k) for k in ('SMTP_HOST','SMTP_USER','SMTP_PASSWORD','ACCOUNT_SMTP_HOST','ACCOUNT_SMTP_USERNAME','ACCOUNT_SMTP_PASSWORD'))
os.environ.update(env);sys.path.insert(0,str(ROOT/'backend'))
from app import app
app.run(host='127.0.0.1',port=runtime['ports']['company_api'],debug=False,use_reloader=False,threaded=True)
