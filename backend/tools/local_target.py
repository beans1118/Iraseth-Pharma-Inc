"""Pure validation for local setup targets; no application or brochure imports."""
import re
from urllib.parse import parse_qs, urlsplit

DEFAULT_DATABASE = "iraseth"
DEFAULT_URI = "mongodb://127.0.0.1:27017/?replicaSet=rs0"


def validate_target(database, uri):
    if (database not in (DEFAULT_DATABASE, 'iraseth_dev')
            and not re.fullmatch(r'iraseth_local_[a-z][a-z0-9_]{0,39}', database or '')) or re.search(r'prod|staging', database or '', re.I):
        raise ValueError('Use iraseth, or an explicit iraseth_local_<purpose> override. iraseth_dev is read-only; test/production/staging targets are refused.')
    try:
        parsed = urlsplit(uri)
        options = parse_qs(parsed.query, keep_blank_values=True)
        valid = (parsed.scheme == 'mongodb' and parsed.hostname in ('127.0.0.1', 'localhost', '::1')
                 and parsed.username is None and parsed.password is None and ',' not in parsed.netloc
                 and parsed.path in ('', '/') and 0 < (parsed.port or 27017) < 65536
                 and options.get('replicaSet') == ['rs0']
                 and set(options) <= {'replicaSet'})
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise ValueError('Use one credential-free loopback MongoDB endpoint with /?replicaSet=rs0; no remote discovery, credentials, URI database or other options.')
