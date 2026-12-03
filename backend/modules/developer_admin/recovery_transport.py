"""Developer recovery delivery, independent from employee activation URLs."""
from email.message import EmailMessage
import json
import os
from pathlib import Path
import smtplib
import ssl
from modules.accounts.transport import private_output

class DeveloperRecoveryTransport:
    def __init__(self, service):
        self.service = service

    def validate(self):
        if self.service.settings.profile == 'local':
            self.service.accounts.transport.validate()
            return
        values = {k: os.environ.get('DEVELOPER_SMTP_'+k.upper(), '') for k in ('host','sender','username','password')}
        if not all(values.values()):
            from .service import DeveloperProblem
            raise DeveloperProblem('Dedicated developer recovery delivery is not configured.',503)

    def send(self, recipient, identifier, token):
        self.validate()
        settings = self.service.settings
        url = settings.origin.rstrip('/') + '/login#reset=' + token
        if settings.profile == 'local':
            self.service.accounts.transport.validate()
            folder = settings.developer_mailbox or settings.mailbox
            if not folder or not recipient.endswith('@example.invalid'):
                raise ValueError('Local developer recovery requires a synthetic recipient and private mailbox')
            private_output(Path(folder)/('developer-reset-'+identifier+'.json'), json.dumps({
                'recipient': recipient, 'reset_url': url, 'environment': settings.environment}))
            return
        values = {k: os.environ.get('DEVELOPER_SMTP_'+k.upper(), '') for k in ('host','port','sender','username','password')}
        if not all(values[k] for k in ('host','sender','username','password')):
            raise ValueError('Dedicated developer recovery SMTP is not configured')
        message = EmailMessage()
        message['From'], message['To'], message['Subject'] = values['sender'], recipient, 'Iraseth developer password recovery'
        message.set_content('Use this one-use developer password reset link within 15 minutes:\n'+url+'\nYour authenticator remains required. If unexpected, contact your approved company recovery contacts.')
        with smtplib.SMTP(values['host'], int(values['port'] or 587), timeout=5) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(values['username'], values['password'])
            smtp.send_message(message)
