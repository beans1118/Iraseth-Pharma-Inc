"""Explicit invitation transport. Local mailbox is restricted to disposable DBs."""
from email.message import EmailMessage
import json
import os
from pathlib import Path
import smtplib
import ssl
import subprocess
from urllib.parse import urlsplit


def private_output(path, content):
    """Create exclusively; establish owner-only access BEFORE writing secrets."""
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        if os.name == 'nt':
            script = '''$ErrorActionPreference='Stop'; $sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User;
$acl=New-Object System.Security.AccessControl.FileSecurity; $acl.SetOwner($sid); $acl.SetAccessRuleProtection($true,$false);
$rule=New-Object System.Security.AccessControl.FileSystemAccessRule($sid,'FullControl','Allow'); $acl.AddAccessRule($rule);
Set-Acl -LiteralPath $env:IRASETH_PRIVATE_OUTPUT_PATH -AclObject $acl'''
            result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                env={**os.environ, 'IRASETH_PRIVATE_OUTPUT_PATH': str(path)}, capture_output=True, timeout=20)
            if result.returncode:
                raise RuntimeError('Cannot protect capability output; no secret written')
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            descriptor = None
            stream.write(content)
    finally:
        if descriptor is not None:
            os.close(descriptor)


class InvitationTransport:
    def __init__(self, db, environment, activation_origin, mode='', mailbox='', smtp=None):
        self.db, self.environment, self.origin = db, environment, activation_origin.rstrip('/')
        self.mode, self.mailbox, self.smtp = mode, mailbox, smtp or {}

    def validate(self):
        url = urlsplit(self.origin)
        if url.path not in ('', '/') or url.username or url.password or url.query or url.fragment:
            raise ValueError('Activation origin must be an exact origin')
        if self.mode == 'local-mailbox':
            from utils.disposable_mongo import DISPOSABLE_PORTS
            if (self.db.client.address[0] != '127.0.0.1' or self.db.client.address[1] not in DISPOSABLE_PORTS
                    or not (self.db.name.startswith('iraseth_local_') or self.db.name == 'iraseth_test')
                    or url.hostname not in ('localhost', '127.0.0.1') or url.scheme not in ('http', 'https')
                    or not self.mailbox):
                raise ValueError('Local invitation mailbox requires an explicit disposable 27028 target')
        elif self.mode == 'smtp':
            if url.scheme != 'https' or not all(self.smtp.get(k) for k in ('host', 'sender', 'username', 'password')):
                raise ValueError('Verified HTTPS activation origin and authenticated SMTP/TLS settings required')
        else:
            raise ValueError('Invitation transport must be explicitly configured')

    def send(self, recipient, invitation_id, token, purpose):
        self.validate()
        url = self.origin + '/activate#token=' + token
        if self.mode == 'local-mailbox':
            private_output(Path(self.mailbox) / (invitation_id + '.json'), json.dumps({
                'recipient': recipient, 'invitation_id': invitation_id, 'purpose': purpose,
                'activation_url': url, 'environment': self.environment}))
            return
        message = EmailMessage()
        message['From'], message['To'], message['Subject'] = self.smtp['sender'], recipient, 'Iraseth account access'
        message.set_content('Use this one-use account setup link before it expires:\n' + url +
                            '\nIf you did not expect this invitation, contact your authorized administrator.')
        with smtplib.SMTP(self.smtp['host'], int(self.smtp.get('port', 587)), timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(self.smtp['username'], self.smtp['password'])
            smtp.send_message(message)
