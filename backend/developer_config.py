"""Explicit developer settings. Never loads company dotenv or defaults to 27017."""
from dataclasses import dataclass, field
import json
import os
import re
from urllib.parse import urlsplit, parse_qs


@dataclass(frozen=True)
class DeveloperSettings:
    profile: str
    mongo_uri: str = field(repr=False)
    control_db: str
    company_db: str
    environment: str
    origin: str
    rp_id: str
    operator_subject: str
    gateway_subject: str
    gateway_issuer: str
    gateway_key: str = field(repr=False)
    csrf_key: str = field(repr=False)
    activation_origin: str
    mailbox: str
    invitation_transport: str
    management_contacts: tuple
    approval_keys: dict
    gateway_algorithm: str = 'HS256'
    gateway_audience: str = 'iraseth-developer-api'
    session_seconds: int = 14400
    idle_seconds: int = 900
    fresh_seconds: int = 300
    challenge_seconds: int = 120
    rate_limit: int = 30
    backend_origin: str = ''
    release: str = 'local-unreleased'
    mfa_encryption_keys: tuple = field(default=(), repr=False)
    developer_mailbox: str = ''
    monitoring_origins: dict = field(default_factory=dict)
    monitoring_releases: dict = field(default_factory=dict)
    monitoring_interval: int = 60
    telemetry_key: str = field(default='', repr=False)
    mongo_max_pool_size: int = 100
    mongo_min_pool_size: int = 0

    @classmethod
    def from_environment(cls, values=None):
        e = os.environ if values is None else values
        required = ('PROFILE', 'MONGO_URI', 'CONTROL_DB', 'COMPANY_DB', 'ENVIRONMENT', 'ORIGIN', 'RP_ID',
                    'OPERATOR_SUBJECT', 'GATEWAY_SUBJECT', 'GATEWAY_ISSUER', 'GATEWAY_KEY', 'CSRF_KEY', 'ACTIVATION_ORIGIN')
        for key in required:
            if not e.get('DEVELOPER_' + key):
                raise ValueError('Explicit DEVELOPER_' + key + ' is required')
        obj = cls(**{key.lower(): e['DEVELOPER_' + key] for key in required},
            mailbox=e.get('DEVELOPER_LOCAL_MAILBOX', ''),
            invitation_transport=e.get('DEVELOPER_INVITATION_TRANSPORT', ''),
            management_contacts=tuple(json.loads(e.get('DEVELOPER_MANAGEMENT_CONTACTS', '[]'))),
            approval_keys=json.loads(e.get('DEVELOPER_APPROVAL_PUBLIC_KEYS', '{}')),
            gateway_algorithm=e.get('DEVELOPER_GATEWAY_ALGORITHM', 'HS256'),
            backend_origin=e.get('DEVELOPER_BACKEND_ORIGIN', ''), release=e.get('DEVELOPER_RELEASE', 'local-unreleased'),
            mfa_encryption_keys=tuple(json.loads(e.get('DEVELOPER_MFA_ENCRYPTION_KEYS', '[]'))),
            developer_mailbox=e.get('DEVELOPER_LOCAL_MAILBOX', ''),
            monitoring_origins=json.loads(e.get('DEVELOPER_MONITORING_ORIGINS', '{}')),
            monitoring_releases=json.loads(e.get('DEVELOPER_MONITORING_RELEASES', '{}')),
            telemetry_key=e.get('DEVELOPER_TELEMETRY_KEY', ''),
            mongo_max_pool_size=int(e.get('DEVELOPER_MONGO_MAX_POOL_SIZE', '100')),
            mongo_min_pool_size=int(e.get('DEVELOPER_MONGO_MIN_POOL_SIZE', '0')))
        obj.validate()
        return obj

    def validate(self):
        if self.mongo_max_pool_size < 1 or not 0 <= self.mongo_min_pool_size <= self.mongo_max_pool_size:
            raise ValueError('Developer MongoDB pools require max >= 1 and 0 <= min <= max')
        if self.profile not in ('local', 'production'):
            raise ValueError('Developer profile must be explicit local or production')
        origin, activation, mongo = urlsplit(self.origin), urlsplit(self.activation_origin), urlsplit(self.mongo_uri)
        for value in (origin, activation):
            if value.path not in ('', '/') or value.query or value.fragment or value.username or value.password:
                raise ValueError('Exact frontend origins required')
        if (self.rp_id != origin.hostname or not self.operator_subject.strip() or len(self.csrf_key) < 32
                or self.csrf_key == self.gateway_key or not self.gateway_subject.strip() or not self.gateway_issuer.strip()):
            raise ValueError('Exact RP ID, operator identity and strong independent CSRF key required')
        if self.control_db == self.company_db or self.control_db in ('iraseth', 'iraseth_dev', 'admin', 'local', 'config'):
            raise ValueError('Separate developer control database required')
        if any(not re.fullmatch(r'[A-Za-z0-9_]+', name) for name in (self.control_db, self.company_db)):
            raise ValueError('Explicit simple company and control database names required')
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        try:
            approval_keys = {bytes.fromhex(value) for value in self.approval_keys.values()}
            for key in approval_keys:
                Ed25519PublicKey.from_public_bytes(key)
        except (ValueError, TypeError, AttributeError):
            raise ValueError('Valid configured Ed25519 approval public keys required') from None
        if not re.fullmatch(r'[a-zA-Z0-9_]+', self.environment):
            raise ValueError('Explicit simple environment identifier required')
        if self.profile == 'local':
            from utils.disposable_mongo import DISPOSABLE_PORTS
            if (mongo.scheme != 'mongodb' or mongo.hostname != '127.0.0.1' or mongo.port not in DISPOSABLE_PORTS
                    or mongo.username or mongo.path not in ('', '/') or mongo.query != 'replicaSet=rs0'
                    or not self.control_db.startswith('iraseth_control_local_')
                    or not self.company_db.startswith('iraseth_local_')
                    or origin.hostname != 'localhost' or activation.hostname not in ('localhost', '127.0.0.1')
                    or origin.scheme not in ('http', 'https') or activation.scheme not in ('http', 'https')
                    or self.gateway_algorithm != 'HS256' or len(self.gateway_key) < 32):
                raise ValueError('Local developer service requires isolated 27028 databases, localhost origin and signed test gateway')
        else:
            options = {key.lower(): [value.lower() for value in values] for key, values in parse_qs(mongo.query).items()}
            tls = mongo.scheme == 'mongodb+srv' and options.get('tls', ['true']) == ['true'] or (
                mongo.scheme == 'mongodb' and options.get('tls') == ['true'] and bool(options.get('replicaset')))
            insecure = any(any(value != 'false' for value in options.get(key, []))
                           for key in ('tlsinsecure', 'tlsallowinvalidcertificates', 'tlsallowinvalidhostnames'))
            if (origin.scheme != 'https' or activation.scheme != 'https' or origin.hostname in ('localhost', '127.0.0.1')
                    or not origin.hostname or not activation.hostname or activation.hostname in ('localhost', '127.0.0.1', '::1')
                    or self.gateway_algorithm != 'RS256' or 'BEGIN PUBLIC KEY' not in self.gateway_key
                    or not tls or not mongo.username or insecure or options.get('ssl') == ['false']
                    or self.invitation_transport != 'smtp' or not self.management_contacts
                    or len(approval_keys) < 2):
                raise ValueError('Production requires approved HTTPS/private gateway, authenticated TLS replica-set database, SMTP and distinct recovery approvers')
            from cryptography.hazmat.primitives.serialization import load_pem_public_key
            from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
            key = load_pem_public_key(self.gateway_key.encode())
            if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
                raise ValueError('Approved RSA gateway public key must have at least 2048 bits')
        if self.mfa_encryption_keys:
            from cryptography.fernet import Fernet
            try:
                for value in self.mfa_encryption_keys:
                    Fernet(value.encode())
                    if value in (self.csrf_key, self.gateway_key):
                        raise ValueError()
            except Exception:
                raise ValueError('Independent valid Fernet encryption keys are required for developer MFA') from None
        services = {'portal', 'developer_api', 'inventory', 'company_api', 'storefront'}
        if set(self.monitoring_origins) - services or set(self.monitoring_releases) - services:
            raise ValueError('Only fixed known services can be monitored')
        for name, value in self.monitoring_origins.items():
            target = urlsplit(value)
            if (target.username or target.password or target.path not in ('', '/') or target.query or target.fragment
                    or not target.hostname or target.scheme not in ('http', 'https')
                    or self.profile == 'local' and target.hostname not in ('localhost', '127.0.0.1')
                    or self.profile == 'production' and (target.scheme != 'https' or target.hostname in ('localhost', '127.0.0.1', '::1'))):
                raise ValueError('Monitoring targets must be operator-configured exact service origins')
        if not 30 <= self.monitoring_interval <= 3600:
            raise ValueError('Monitoring interval must be bounded between 30 and 3600 seconds')
        if self.telemetry_key and (len(self.telemetry_key) < 32 or self.telemetry_key in (self.gateway_key, self.csrf_key)):
            raise ValueError('Telemetry requires a strong independent service key')
