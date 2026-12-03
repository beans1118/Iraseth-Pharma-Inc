"""Explicit loopback-only ports reserved for disposable local verification."""
from urllib.parse import urlsplit

DISPOSABLE_PORTS = frozenset((27028, *range(27030, 27040)))

def disposable_endpoint(uri):
    parsed = urlsplit(uri)
    if (parsed.scheme != 'mongodb' or parsed.hostname != '127.0.0.1'
            or parsed.port not in DISPOSABLE_PORTS or parsed.username or parsed.password
            or parsed.path not in ('', '/') or parsed.query != 'replicaSet=rs0'):
        raise ValueError('An explicit disposable loopback rs0 endpoint is required')
    return ('127.0.0.1', parsed.port)
