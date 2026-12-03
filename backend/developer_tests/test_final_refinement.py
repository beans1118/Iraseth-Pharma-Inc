"""New MFA, shared account policy and sanitized monitoring regression coverage."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import time
from uuid import uuid4
from cryptography.fernet import Fernet
import pyotp
import pytest
from webauthn.helpers import bytes_to_base64url

from test_developer_admin import instance, envelope, enroll, browser_client, gateway, approved_request
from modules.accounts.audit import canonical, verify_audit
from modules.accounts.service import AccountProblem
from modules.developer_admin.bootstrap import bootstrap
from modules.developer_admin.service import DeveloperProblem, token_digest
from modules.technical_events import event

PASSWORD='Synthetic developer password only!42'

@pytest.fixture
def password_instance(instance):
    app,service,settings,keys=instance
    service.settings=replace(settings,mfa_encryption_keys=(Fernet.generate_key().decode(),))
    approval=envelope(service.settings,keys)
    approval['payload'].update(authentication_method='password_totp',name='Synthetic Developer',
        username='synthetic.developer',recovery_email='developer@example.invalid',recovery_email_verified=True)
    approval['signatures']=[{'signer':name,'signature':bytes_to_base64url(key.sign(canonical(approval['payload']).encode()))} for name,key in list(keys.items())[:1]]
    cap=bootstrap(service,approval,apply=True)['enrollment_url'].split('#setup=')[1]
    anonymous=service.new_session()
    setup=service.password_auth.setup_begin(anonymous,cap)
    result=service.password_auth.setup_complete(anonymous,cap,PASSWORD,pyotp.TOTP(setup['totp_secret']).now())
    yield instance,cap,setup,result['recovery_codes']

def login(fixture,code=None):
    instance,cap,setup,codes=fixture
    service=instance[1]
    raw=service.new_session()
    service.password_auth.begin(raw,'synthetic.developer',PASSWORD)
    authenticated=service.password_auth.complete(raw,code or codes.pop())
    return authenticated

def test_password_setup_no_session_until_both_factors(password_instance):
    instance,cap,setup,codes=password_instance;service=instance[1]
    assert service.control.developer_sessions.count_documents({'authenticated':True})==0
    p=service.principal()
    assert p['email_verified'] and p['password_hash'].startswith('$argon2id$')
    assert setup['totp_secret'] not in p['totp_encrypted']
    assert all(code_digest not in codes for code_digest in p['recovery_hashes'])
    raw=service.new_session();service.password_auth.begin(raw,'synthetic.developer',PASSWORD)
    with pytest.raises(DeveloperProblem):service.session(raw,authenticated=True)
    full=service.password_auth.complete(raw,codes.pop())
    assert service.session(full,authenticated=True,fresh=True)
    with pytest.raises(DeveloperProblem):service.capability(cap)
    assert verify_audit(service.control)

@pytest.mark.parametrize('identity,password',[('unknown','wrong'),('synthetic.developer','wrong'),('unknown',PASSWORD)])
def test_generic_credentials_and_no_full_session(password_instance,identity,password):
    service=password_instance[0][1];raw=service.new_session()
    with pytest.raises(DeveloperProblem,match='Developer authentication failed') as problem:service.password_auth.begin(raw,identity,password)
    assert problem.value.status==401
    assert service.control.developer_sessions.count_documents({'authenticated':True})==0

def test_totp_replay_is_denied(password_instance):
    service=password_instance[0][1];totp=pyotp.TOTP(password_instance[2]['totp_secret'])
    # Enrollment consumes its TOTP time step too.
    raw=service.new_session();service.password_auth.begin(raw,'synthetic.developer',PASSWORD)
    with pytest.raises(DeveloperProblem):service.password_auth.complete(raw,totp.now())
    counter=int(time.time())//30+1
    full=service.password_auth.complete(raw,totp.at(counter*30))
    assert service.session(full,authenticated=True)
    raw2=service.new_session();service.password_auth.begin(raw2,'synthetic.developer',PASSWORD)
    with pytest.raises(DeveloperProblem):service.password_auth.complete(raw2,totp.at(counter*30))

def test_recovery_code_concurrent_reuse_one_winner(password_instance):
    service=password_instance[0][1];code=password_instance[3].pop()
    raws=[service.new_session(),service.new_session()]
    for raw in raws:service.password_auth.begin(raw,'synthetic.developer',PASSWORD)
    def finish(raw):
        try:return bool(service.password_auth.complete(raw,code))
        except DeveloperProblem:return False
    with ThreadPoolExecutor(max_workers=2) as pool:assert sorted(pool.map(finish,raws))==[False,True]

def test_forgot_response_same_and_asynchronous(password_instance):
    service=password_instance[0][1]
    a=service.password_auth.queue_reset('synthetic.developer')
    b=service.password_auth.queue_reset('missing@example.invalid')
    assert a==b
    assert service.control.developer_password_resets.count_documents({})==0
    assert service.control.developer_mail_jobs.count_documents({'state':'pending'})==2
    jobs=list(service.control.developer_mail_jobs.find())
    assert all('synthetic.developer' not in row['identifier'] for row in jobs)
    assert service.password_auth.process_mail_job()
    assert service.password_auth.process_mail_job()
    assert service.control.developer_password_resets.count_documents({'used':False})==1

def reset_token(service):
    service.password_auth.queue_reset('synthetic.developer');assert service.password_auth.process_mail_job()
    files=sorted(Path(service.settings.mailbox).glob('developer-reset-*.json'),key=lambda p:p.stat().st_mtime_ns)
    return json.loads(files[-1].read_text())['reset_url'].split('#reset=')[1]

def test_reset_one_use_revokes_sessions_retains_mfa(password_instance):
    service=password_instance[0][1];raw=login(password_instance);before=service.principal()
    token=reset_token(service)
    assert service.password_auth.reset_password(token,'Replacement synthetic password!42')['ok']
    after=service.principal()
    assert before['totp_encrypted']==after['totp_encrypted'] and before['recovery_hashes']==after['recovery_hashes']
    with pytest.raises(DeveloperProblem):service.session(raw,authenticated=True)
    with pytest.raises(DeveloperProblem):service.password_auth.reset_password(token,'Another synthetic password!42')
    anonymous=service.new_session();service.password_auth.begin(anonymous,'synthetic.developer','Replacement synthetic password!42')
    with pytest.raises(DeveloperProblem):service.session(anonymous,authenticated=True)
    assert service.password_auth.complete(anonymous,password_instance[3].pop())

def test_password_reset_invalidates_pending_factor(password_instance):
    service=password_instance[0][1];raw=service.new_session();service.password_auth.begin(raw,'synthetic.developer',PASSWORD)
    token=reset_token(service);service.password_auth.reset_password(token,'Replacement synthetic password!42')
    with pytest.raises(DeveloperProblem):service.password_auth.complete(raw,password_instance[3].pop())

def test_expired_reset_refused(password_instance):
    service=password_instance[0][1];token=reset_token(service)
    from datetime import timedelta
    from modules.developer_admin.service import now
    service.control.developer_password_resets.update_one({'_id':token_digest(token)},{'$set':{'expires_at':now()-timedelta(seconds=1)}})
    with pytest.raises(DeveloperProblem):service.password_auth.reset_password(token,'Replacement synthetic password!42')

def test_stepup_requires_factors_and_rotates_session(password_instance):
    service=password_instance[0][1];raw=login(password_instance)
    old_deadline=service.session(raw,authenticated=True)['expires_epoch']
    service.control.developer_sessions.update_one({'_id':token_digest(raw)},{'$set':{'fresh_at':0}})
    service.password_auth.begin(raw,'synthetic.developer',PASSWORD,'stepup')
    with pytest.raises(DeveloperProblem):service.session(raw,authenticated=True,fresh=True)
    full=service.password_auth.complete(raw,password_instance[3].pop())
    assert full!=raw and service.session(full,authenticated=True,fresh=True)
    assert service.session(full,authenticated=True)['expires_epoch']<=old_deadline

def test_totp_concurrent_reuse_one_winner(password_instance):
    service=password_instance[0][1]
    code=pyotp.TOTP(password_instance[2]['totp_secret']).at((int(time.time())//30+1)*30)
    raws=[service.new_session(),service.new_session()]
    for raw in raws:service.password_auth.begin(raw,'synthetic.developer',PASSWORD)
    def finish(raw):
        try:return bool(service.password_auth.complete(raw,code))
        except DeveloperProblem:return False
    with ThreadPoolExecutor(max_workers=2) as pool:assert sorted(pool.map(finish,raws))==[False,True]

def test_emergency_recovery_requires_two_approvals_and_explicit_mfa_scope(password_instance):
    instance=password_instance[0];service=instance[1];settings=service.settings;keys=instance[3]
    old=login(password_instance)
    approval=envelope(settings,keys,recovery=True,count=1)
    approval['payload'].update(authentication_method='password_totp',name='Synthetic replacement',username='replacement.developer',
        recovery_email='replacement@example.invalid',recovery_email_verified=True)
    def sign(count):
        approval['signatures']=[{'signer':name,'signature':bytes_to_base64url(key.sign(canonical(approval['payload']).encode()))} for name,key in list(keys.items())[:count]]
    sign(1)
    with pytest.raises(DeveloperProblem):bootstrap(service,approval,recovery=True,apply=True)
    assert service.session(old,authenticated=True)
    sign(2);result=bootstrap(service,approval,recovery=True,apply=True)
    assert '#setup=' in result['enrollment_url'] and service.principal(active=False)['status']=='pending'
    with pytest.raises(DeveloperProblem):service.session(old,authenticated=True)

def test_no_implicit_identity_migration_on_service_start(password_instance):
    service=password_instance[0][1];before=service.principal()
    service.initialize_indexes()
    assert service.principal()==before

def test_directory_status_search_and_pagination_match_shared_policy(password_instance):
    from modules.developer_admin.directory import account_directory
    service=password_instance[0][1]
    for index in range(25):service.company.users.insert_one({'email':f'account-{index:02}@example.invalid','name':'Synthetic directory',
        'role':'admin' if index%2 else 'subadmin','status':'active' if index<20 else 'inactive','is_active':index<20})
    result=account_directory(service,{'page':'2','page_size':'5','role':'admin','status':'active','search':'account'})
    assert result['total']==10 and len(result['records'])==5 and result['totals']['active']==20
    assert all(row['role']=='admin' and row['status']=='active' for row in result['records'])

def test_recovery_outbox_reclaims_crashed_lease(password_instance):
    service=password_instance[0][1];service.password_auth.queue_reset('synthetic.developer')
    service.control.developer_mail_jobs.update_one({}, {'$set':{'state':'processing','lease_epoch':time.time()-1}})
    assert service.password_auth.process_mail_job()
    assert service.control.developer_mail_jobs.find_one()['state']=='completed'

def test_audit_result_filter_has_correct_pagination(password_instance):
    from modules.developer_admin.directory import activity_directory
    service=password_instance[0][1]
    for _ in range(5):service.audit('synthetic','developer.fixture-denied','sole_operator',{'result':'denied'})
    result=activity_directory(service,{'result':'denied','page':'2','page_size':'2'})
    assert result['total']==5 and len(result['records'])==2 and result['pages']==3

def test_recovery_regeneration_revokes_old_codes_and_sessions(password_instance):
    service=password_instance[0][1];raw=login(password_instance);old=list(password_instance[3])
    result=service.password_auth.security_change(raw,'regenerate-codes',{'current_password':PASSWORD,'code':password_instance[3].pop()})
    assert len(result['recovery_codes'])==10
    with pytest.raises(DeveloperProblem):service.session(raw,authenticated=True)
    anonymous=service.new_session();service.password_auth.begin(anonymous,'synthetic.developer',PASSWORD)
    with pytest.raises(DeveloperProblem):service.password_auth.complete(anonymous,old[0])
    assert service.password_auth.complete(anonymous,result['recovery_codes'][0])

def test_mfa_replacement_requires_old_and_new_factor(password_instance):
    service=password_instance[0][1];raw=login(password_instance)
    with pytest.raises(DeveloperProblem):service.password_auth.security_change(raw,'replace-totp-begin',{'current_password':PASSWORD,'code':'000000'})
    setup=service.password_auth.security_change(raw,'replace-totp-begin',{'current_password':PASSWORD,'code':password_instance[3].pop()})
    result=service.password_auth.security_change(raw,'replace-totp-complete',{'current_password':PASSWORD,'code':pyotp.TOTP(setup['totp_secret']).now()})
    assert len(result['recovery_codes'])==10
    assert service.password_auth.decrypt(service.principal()['totp_encrypted'])==setup['totp_secret']
    with pytest.raises(DeveloperProblem):service.session(raw,authenticated=True)

def test_password_change_rechecks_revocation(password_instance):
    service=password_instance[0][1];raw=login(password_instance)
    service.control.developer_sessions.update_one({'_id':token_digest(raw)},{'$set':{'revoked':True}})
    with pytest.raises(DeveloperProblem):service.password_auth.security_change(raw,'change-password',{
        'current_password':PASSWORD,'new_password':'Replacement synthetic password!42','code':password_instance[3].pop()})

def test_successful_password_change_retains_second_factor(password_instance):
    service=password_instance[0][1];raw=login(password_instance)
    result=service.password_auth.security_change(raw,'change-password',{'current_password':PASSWORD,
        'new_password':'Replacement synthetic password!42','code':password_instance[3].pop()})
    assert result['reauthenticate'] and service.principal()['totp_encrypted']
    new=service.new_session();service.password_auth.begin(new,'synthetic.developer','Replacement synthetic password!42')
    with pytest.raises(DeveloperProblem):service.session(new,authenticated=True)
    assert service.password_auth.complete(new,password_instance[3].pop())

def test_password_verification_cannot_commit_after_reset(password_instance,monkeypatch):
    from modules.developer_admin import password_auth
    service=password_instance[0][1];token=reset_token(service);raw=service.new_session()
    original=password_auth.matches
    def raced(hashed,password):
        result=original(hashed,password)
        service.password_auth.reset_password(token,'Replacement synthetic password!42')
        return result
    monkeypatch.setattr(password_auth,'matches',raced)
    with pytest.raises(DeveloperProblem):service.password_auth.begin(raw,'synthetic.developer',PASSWORD)
    assert service.control.developer_sessions.count_documents({'authenticated':True,'revoked':False})==0

def test_history_metrics_require_observed_sample_span(instance):
    from datetime import timedelta
    from modules.developer_admin.service import now
    service=instance[1]
    for index in range(20):service.control.monitoring_checks.insert_one({'service':'storefront',
        'state':'operational' if index<19 else 'unavailable','checked_at':(now()-timedelta(minutes=60+index)).isoformat()})
    assert next(s for s in service.monitor.snapshot()['services'] if s['service']=='storefront')['historical_availability'] is None
    service.control.monitoring_checks.insert_one({'service':'storefront','state':'operational','checked_at':now().isoformat()})
    history=next(s for s in service.monitor.snapshot()['services'] if s['service']=='storefront')['historical_availability']
    assert history['samples']==21 and history['successful_checks_percent']==95.24

def test_ordinary_management_uses_shared_collection_and_revokes(password_instance):
    service=password_instance[0][1];raw=login(password_instance);actor=service.principal()['subject']
    with service.authorized(raw,True):
        row=service.employee_accounts.create_employee(actor,{'email':'board@example.invalid','name':'Synthetic Board','role':'admin'})
        assert row['status']=='pending'
    assert service.company.users.find_one({'email':row['email']})['role']=='admin'
    invitation=json.loads(next(Path(service.settings.mailbox).glob(row['invitation']['id']+'.json')).read_text())
    service.accounts.activate(invitation['activation_url'].split('#token=')[1],'Synthetic employee password!42')
    with service.authorized(raw,True):
        assert service.employee_accounts.edit(actor,row['email'],{'is_active':False})['status']=='inactive'
        assert service.employee_accounts.edit(actor,row['email'],{'is_active':True,'name':'Renamed Board'})['status']=='active'
        with pytest.raises(AccountProblem):service.employee_accounts.edit(actor,row['email'],{'role':'superadmin'})
    assert verify_audit(service.company)

def test_developer_cannot_mutate_superadmin_or_delete(password_instance):
    service=password_instance[0][1];raw=login(password_instance);actor=service.principal()['subject']
    service.company.users.insert_one({'email':'super@example.invalid','name':'Synthetic Super','role':'superadmin','status':'active','is_active':True})
    with service.authorized(raw,True):
        with pytest.raises(AccountProblem):service.employee_accounts.edit(actor,'super@example.invalid',{'is_active':False})
        with pytest.raises(AccountProblem):service.employee_accounts.request_recovery(actor,'super@example.invalid')
        with pytest.raises(AccountProblem):service.employee_accounts.create_employee(actor,{'name':'Bad','email':'bad@example.invalid','role':'superadmin'})

def test_developer_account_change_rechecks_session_inside_transaction(password_instance):
    service=password_instance[0][1];raw=login(password_instance);actor=service.principal()['subject']
    with service.authorized(raw,True):
        service.control.developer_sessions.update_one({'_id':token_digest(raw)},{'$set':{'revoked':True}})
        with pytest.raises(DeveloperProblem):service.employee_accounts.create_employee(actor,{'name':'Denied','email':'denied@example.invalid','role':'subadmin'})
    assert service.company.users.count_documents({})==0

def test_monitoring_real_states_no_fabricated_metrics(instance):
    service=instance[1]
    service.monitor.check_once()
    result=service.monitor.snapshot()
    assert len(result['services'])==7
    assert next(s for s in result['services'] if s['service']=='mongodb')['state']=='operational'
    assert next(s for s in result['services'] if s['service']=='storefront')['state']=='not configured'
    assert all(s['historical_availability'] is None for s in result['services'])
    assert result['backup']['state']=='unknown'

def test_monitoring_failure_recovery_and_redaction(instance):
    service=instance[1]
    service.monitor.observe('company_api',{'state':'unavailable','summary':'Fixed health failed.'})
    assert service.control.technical_incidents.count_documents({'status':'open'})==1
    service.monitor.observe('company_api',{'state':'operational','summary':'Fixed health succeeded.','response_ms':2})
    assert service.control.technical_incidents.count_documents({'status':'open'})==0
    row=event('inventory','ui.error');row['summary']='secret customer password token'
    service.company.technical_events.insert_one(row)
    output=json.dumps(service.monitor.snapshot(),default=str)
    assert 'secret customer password token' not in output and 'browser runtime failure' in output

def test_monitor_targets_fixed_no_arbitrary_urls(instance):
    settings=instance[2]
    with pytest.raises(ValueError):replace(settings,monitoring_origins={'arbitrary':'http://localhost:9999'}).validate()
    with pytest.raises(ValueError):replace(settings,monitoring_origins={'storefront':'http://example.com'}).validate()
    with pytest.raises(ValueError):replace(settings,monitoring_origins={'storefront':'http://localhost:9999/private?url=anything'}).validate()

def test_secret_fields_absent_from_portal_endpoints(password_instance):
    instance=password_instance[0];raw=login(password_instance)
    _,call=browser_client(instance,raw)
    for route in ('/profile','/security','/accounts','/monitoring','/activity'):
        response=call(route);assert response.status_code==200
        text=response.get_data(as_text=True)
        for value in ('password_hash','totp_encrypted','recovery_hashes',password_instance[2]['totp_secret'],PASSWORD):assert value not in text

def test_password_rate_limit_generic_and_employee_separation(password_instance):
    instance=password_instance[0];service=instance[1];raw=service.new_session();_,call=browser_client(instance,raw)
    results=[call('/auth/password','POST',{'identifier':'missing','password':'wrong'}) for _ in range(6)]
    assert [r.status_code for r in results]==[401]*5+[429]
    assert call('/accounts',Authorization='Bearer company-token').status_code==401
