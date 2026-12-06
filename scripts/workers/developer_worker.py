"""Explicit fixed-target monitor / encrypted developer recovery outbox worker."""
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))
from developer_config import DeveloperSettings
from api.developer.app import create_developer_app

def tick(service, check_monitor=True):
    service.control.monitoring_state.update_one({'_id':'recovery-worker'}, {'$set':{'last_epoch':time.time()}},upsert=True)
    for _ in range(10):
        if not service.password_auth.process_mail_job():break
    if check_monitor:service.monitor.check_once()

def main():
    app=create_developer_app(DeveloperSettings.from_environment())
    service=app.extensions['developer_service']
    last=0
    while True:
        try:
            tick(service,time.monotonic()-last>=service.settings.monitoring_interval)
            if time.monotonic()-last>=service.settings.monitoring_interval:last=time.monotonic()
        except Exception:
            app.extensions['technical_reporter'].report('developer_api','background.failed')
        time.sleep(1)

if __name__=='__main__':main()
