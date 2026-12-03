"""Fixed-target, bounded observational monitoring; never reads business data."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
import time
from urllib.request import build_opener, HTTPRedirectHandler, Request
from uuid import uuid4
from .service import now
from modules.technical_events import SUMMARIES

LABELS = {'portal':'Developer Portal','developer_api':'Developer API','inventory':'Inventory Dashboard',
          'company_api':'Company Flask API','storefront':'Public Storefront','mongodb':'MongoDB','email':'Email delivery'}
PATHS = {'portal':'/','developer_api':'/health/live','inventory':'/','company_api':'/api/ready','storefront':'/products'}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

class SystemMonitor:
    def __init__(self, service):
        self.service = service

    def probe(self, name):
        settings = self.service.settings
        origin = settings.monitoring_origins.get(name)
        if not origin:
            return {'state':'not configured','summary':'No approved monitoring target is configured.'}
        start = time.monotonic()
        try:
            request = Request(origin.rstrip('/')+PATHS[name], headers={'User-Agent':'Iraseth-Service-Monitor/1'})
            with build_opener(NoRedirect).open(request, timeout=1.5) as reply:
                code = reply.status
                reply.read(1024)
            return {'state':'operational' if code == 200 else 'degraded','response_ms':round((time.monotonic()-start)*1000,1),
                    'summary':'Service responded successfully.' if code == 200 else 'Service returned an unexpected status.'}
        except Exception:
            return {'state':'unavailable','response_ms':round((time.monotonic()-start)*1000,1),'summary':'The fixed service health check failed.'}

    def check_once(self):
        observations = {}
        with ThreadPoolExecutor(max_workers=5) as executor:
            observations.update(zip(PATHS, executor.map(self.probe, PATHS)))
        start = time.monotonic()
        try:
            self.service.client.admin.command('ping', maxTimeMS=1000)
            observations['mongodb'] = {'state':'operational','response_ms':round((time.monotonic()-start)*1000,1),'summary':'Database ping succeeded.'}
        except Exception:
            observations['mongodb'] = {'state':'unavailable','summary':'Database ping failed.'}
        settings = self.service.settings
        email = self.service.control.admin_audit.find_one({'action':{'$in':['developer.recovery-delivery-failed','developer.recovery-delivered']}},sort=[('sequence',-1)])
        if email:
            observations['email'] = {'state':'unavailable' if email['action'].endswith('failed') else 'operational',
                'summary':'Last observed developer recovery delivery failed.' if email['action'].endswith('failed') else 'Last observed developer recovery delivery succeeded.'}
        elif settings.invitation_transport == 'local-mailbox' and Path(settings.mailbox).is_dir():
            observations['email'] = {'state':'unknown','summary':'Local synthetic mailbox configured; no observed developer delivery yet.'}
        else:
            observations['email'] = {'state':'unknown' if settings.invitation_transport == 'smtp' else 'not configured',
                                    'summary':'External SMTP availability requires an independently configured monitor.'}
        for name, observed in observations.items():
            self.observe(name, observed)
        self.ingest_events()
        return observations

    def observe(self, name, observed):
        at = now()
        row = {'service':name,'label':LABELS[name], **observed, 'checked_at':at.isoformat(),
               'release':self.service.settings.monitoring_releases.get(name) or (self.service.settings.release if name in ('portal','developer_api') else None)}
        success = observed['state'] == 'operational'
        if success:
            row['last_success'] = at.isoformat()
        elif observed['state'] in ('unavailable','degraded'):
            row['last_failure'] = at.isoformat()
        self.service.control.monitoring_state.update_one({'_id':name},{'$set':row},upsert=True)
        self.service.control.monitoring_checks.insert_one({**row,'expires_at':at+timedelta(days=30)})
        if observed['state'] in ('unavailable','degraded'):
            self.incident(name,'health.failed','A fixed service health check failed.')
        elif success:
            self.service.control.technical_incidents.update_many({'service':name,'status':'open'},
                {'$set':{'status':'resolved','resolved_at':at.isoformat(),'expires_at':at+timedelta(days=30)}})

    def incident(self, name, code, summary):
        self.service.control.technical_incidents.update_one({'_id':name+':'+code},{'$set':{
            'service':name,'code':code,'summary':summary,'status':'open','last_seen':now().isoformat()},
            '$setOnInsert':{'first_seen':now().isoformat()},'$unset':{'expires_at':'','resolved_at':''}},upsert=True)

    def ingest_events(self):
        cutoff = (now()-timedelta(minutes=2)).isoformat()
        for db in (self.service.control,self.service.company):
            for row in db.technical_events.find({'at':{'$gte':cutoff}}, {'_id':0}).limit(200):
                if row.get('code') not in SUMMARIES or row.get('service') not in LABELS:
                    continue
                if row['code']=='http.404' and db.technical_events.count_documents({'at':{'$gte':cutoff},'service':row['service'],'code':'http.404'})<3:
                    continue
                self.incident(row['service'],row['code'],SUMMARIES[row['code']])

    def snapshot(self):
        services = []
        for name,label in LABELS.items():
            row = self.service.control.monitoring_state.find_one({'_id':name},{'_id':0})
            if not row:
                row = {'service':name,'label':label,'state':'unknown' if name in self.service.settings.monitoring_origins or name in ('mongodb','email') else 'not configured',
                       'summary':'No monitoring observation has been recorded.','checked_at':None,'release':None}
            elif row.get('checked_at') and (now()-__import__('datetime').datetime.fromisoformat(row['checked_at'])).total_seconds()>self.service.settings.monitoring_interval*3:
                row['state']='unknown';row['summary']='The last monitoring observation is stale.'
            row['historical_availability']=None
            history=list(self.service.control.monitoring_checks.aggregate([{'$match':{'service':name,
                'checked_at':{'$gte':(now()-timedelta(days=30)).isoformat()},'state':{'$in':['operational','degraded','unavailable']}}},
                {'$group':{'_id':None,'samples':{'$sum':1},'successful':{'$sum':{'$cond':[{'$eq':['$state','operational']},1,0]}},
                           'first':{'$min':'$checked_at'},'last':{'$max':'$checked_at'}}}]))
            if history:
                sample=history[0]
                span=(__import__('datetime').datetime.fromisoformat(sample['last'])-__import__('datetime').datetime.fromisoformat(sample['first'])).total_seconds()
                if sample['samples']>=20 and span>=3600:
                    row['historical_availability']={'successful_checks_percent':round(100*sample['successful']/sample['samples'],2),
                        'samples':sample['samples'],'from':sample['first'],'to':sample['last']}
            services.append(row)
        incidents=list(self.service.control.technical_incidents.find({}, {'_id':0,'expires_at':0}).sort('last_seen',-1).limit(100))
        events=[]
        for db in (self.service.control,self.service.company):
            for row in db.technical_events.find({}, {'_id':0,'expires_at':0}).sort('at',-1).limit(50):
                if row.get('code') in SUMMARIES and row.get('service') in LABELS:
                    events.append({k:row.get(k) for k in ('service','code','severity','at','correlation')} | {'summary':SUMMARIES[row['code']]})
        events.sort(key=lambda x:x.get('at',''),reverse=True)
        return {'services':services,'incidents':incidents,'errors':events[:100],
                'open_incidents':sum(i['status']=='open' for i in incidents),'retention_days':30,
                'availability_note':'Observed-check availability needs at least 20 checks spanning one hour. It measures recorded checks; an external monitor is required for production uptime reporting.',
                'backup':{'state':'unknown','summary':'No independently verified backup record is configured.'}}
