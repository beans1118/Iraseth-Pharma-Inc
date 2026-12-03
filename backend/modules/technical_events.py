"""Small, bounded telemetry queue. Only enumerated summaries ever reach storage."""
from datetime import datetime, timedelta, timezone
from queue import Queue, Full
from threading import Thread
from uuid import uuid4

SUMMARIES = {
    'http.5xx': 'An application request returned a server error.',
    'http.404': 'An API route was repeatedly unavailable.',
    'database.unavailable': 'The application could not reach its database.',
    'api.unavailable': 'An application could not reach its configured API.',
    'catalog.unavailable': 'The public catalog could not be loaded.',
    'ui.error': 'An application reported a browser runtime failure.',
    'invitation.failed': 'An account invitation could not be delivered.',
    'background.failed': 'A background operation could not be completed.',
}
SERVICES = frozenset(('portal','developer_api','inventory','company_api','storefront','mongodb','email'))

def event(service, code, correlation=None):
    if service not in SERVICES or code not in SUMMARIES:
        raise ValueError('Only enumerated technical events are accepted')
    at = datetime.now(timezone.utc)
    return {'_id': uuid4().hex, 'service': service, 'code': code, 'summary': SUMMARIES[code],
            'severity': 'warning' if code == 'http.404' else 'error', 'at': at.isoformat(),
            'correlation': correlation if isinstance(correlation, str) and len(correlation) == 32 and all(c in '0123456789abcdef' for c in correlation) else uuid4().hex,
            'expires_at': at + timedelta(days=30)}

class TechnicalReporter:
    def __init__(self, db):
        self.db = db
        self.queue = Queue(maxsize=256)
        self.thread = Thread(target=self._run, name='sanitized-technical-events', daemon=True)
        self.thread.start()

    def report(self, service, code):
        try:
            self.queue.put_nowait(event(service, code))
        except (ValueError, Full):
            pass

    def _run(self):
        while True:
            item = self.queue.get()
            try:
                self.db.technical_events.insert_one(item)
            except Exception:
                pass  # Monitoring failures must never break business requests.
            finally:
                self.queue.task_done()
