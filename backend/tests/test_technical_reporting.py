"""Telemetry accepts only fixed codes and isolates sink failure from requests."""
from uuid import uuid4
from queue import Queue
import time
from modules.technical_events import TechnicalReporter,event

def test_browser_signal_rejects_payloads_and_unknown_services(client,test_db):
    from config import Config
    client.environ_base['REMOTE_ADDR']='telemetry-'+uuid4().hex
    origin=Config.CORS_ORIGINS[0]
    for data in ({'service':{},'code':'ui.error'}, {'service':'inventory','code':{}},
                 {'service':'inventory','code':'ui.error','password':'private-token'},
                 {'service':'arbitrary','code':'ui.error'}):
        response=client.post('/api/technical-events',json=data,headers={'Origin':origin})
        assert response.status_code==400
    assert client.post('/api/technical-events',json={'service':'inventory','code':'ui.error'},headers={'Origin':'https://untrusted.invalid'}).status_code==403

def test_sink_errors_do_not_change_business_response(client,test_db,monkeypatch):
    from app import app
    reporter=app.extensions['technical_reporter']
    class BrokenCollection:
        def insert_one(self,_):raise RuntimeError('sensitive storage exception')
    class BrokenDatabase:
        technical_events=BrokenCollection()
    broken=TechnicalReporter(BrokenDatabase())
    started=time.monotonic();broken.report('company_api','http.5xx')
    assert time.monotonic()-started<.2
    broken.queue.join()
    monkeypatch.setattr(reporter,'report',broken.report)
    assert client.get('/api/health').status_code==200

def test_static_event_schema_never_accepts_exception_payloads():
    record=event('storefront','catalog.unavailable')
    assert set(record)=={'_id','service','code','summary','severity','at','correlation','expires_at'}
    assert record['summary']=='The public catalog could not be loaded.'
