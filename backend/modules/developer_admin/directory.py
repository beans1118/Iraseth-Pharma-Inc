"""Bounded account directory and audited-event projections, no business records."""
import math
import re
from datetime import datetime
from .service import DeveloperProblem
from modules.accounts.service import public_user

def paging(args):
    try:
        page, size = int(args.get('page', 1)), int(args.get('page_size', 20))
        if page < 1 or not 1 <= size <= 100 or page > 10000:
            raise ValueError()
        return page, size
    except (ValueError, TypeError):
        raise DeveloperProblem('Use bounded positive page and page_size values.') from None

def account_directory(service, args):
    page, size = paging(args)
    query = {}
    search = args.get('search', '')
    if len(search) > 120:
        raise DeveloperProblem('Search must be at most 120 characters.')
    if search:
        expression = {'$regex': re.escape(search), '$options': 'i'}
        query['$or'] = [{'name': expression}, {'email': expression}]
    role, status = args.get('role', ''), args.get('status', '')
    if role:
        if role not in ('admin', 'subadmin', 'superadmin'):
            raise DeveloperProblem('Unknown company role.')
        query['role'] = role
    # Status is projected by the same shared policy used by Team & Access.
    if status and status not in ('active', 'inactive', 'pending', 'deleted'):
        raise DeveloperProblem('Unknown account status.')
    # Project before pagination/filtering: authentication fields never leave MongoDB.
    projection = {k: 1 for k in ('email','name','role','status','is_active','created_at','updated_at','disabled','deleted','deleted_at','activation_pending')}
    effective = {'$switch':{'branches':[
        {'case':{'$in':['$status',['pending','inactive','deleted']]},'then':'$status'},
        {'case':{'$or':[{'$ifNull':['$deleted',False]},{'$ifNull':['$deleted_at',False]}]},'then':'deleted'},
        {'case':{'$ifNull':['$activation_pending',False]},'then':'pending'},
        {'case':{'$and':[{'$ne':[{'$ifNull':['$is_active',True]},False]},
                        {'$not':[{'$ifNull':['$disabled',False]}]},
                        {'$eq':[{'$ifNull':['$status','active']},'active']}]},'then':'active'}], 'default':'inactive'}}
    base = [{'$project':projection},{'$addFields':{'directory_status':effective}}]
    filtered = base+[{'$match':query}]+([{'$match':{'directory_status':status}}] if status else [])
    counts = list(service.company.users.aggregate(filtered+[{'$count':'total'}]))
    total = counts[0]['total'] if counts else 0
    result = [public_user(user) for user in service.company.users.aggregate(filtered+[
        {'$sort':{'email':1}},{'$skip':(page-1)*size},{'$limit':size}])]
    for row in result:
        history = service.company.account_provisioning.find_one({'email': row['email'], 'environment': service.settings.environment},
            {'_id': 0, 'invitation_status': 1, 'delivery_status': 1, 'expires_at': 1}, sort=[('created_at', -1)])
        row['invitation_status'] = (history or {}).get('delivery_status') if (history or {}).get('delivery_status') == 'delivery-failed' else (history or {}).get('invitation_status', 'none')
        row['actions'] = ['edit','deactivate' if row['is_active'] else 'reactivate','recovery'] if row['role'] in ('admin','subadmin') and row['status'] != 'deleted' else ['authorized-request'] if row['role'] == 'superadmin' else []
    totals = {'total': 0, 'active': 0, 'pending': 0, 'inactive': 0, 'deleted': 0}
    for group in service.company.users.aggregate(base+[{'$group':{'_id':'$directory_status','count':{'$sum':1}}}]):
        totals[group['_id']]=group['count'];totals['total']+=group['count']
    return {'records': result, 'total': total, 'page': page, 'page_size': size, 'pages': max(1, math.ceil(total / size)), 'totals': totals}

def activity_directory(service, args):
    from modules.accounts.audit import verify_audit
    page, size = paging(args)
    query = {}
    for name in ('actor','action'):
        value = args.get(name, '')
        if len(value)>120:
            raise DeveloperProblem('Audit filters must be bounded.')
        if value:
            query[name] = {'$regex':re.escape(value),'$options':'i'}
    dates = {}
    for key,operator in (('from','$gte'),('to','$lte')):
        value = args.get(key,'')
        if value:
            try:
                parsed=datetime.fromisoformat(value)
                dates[operator]=parsed.isoformat() + ('T23:59:59.999999+00:00' if key=='to' and len(value)==10 else '')
                if len(value)==10:dates[operator]=value+('T23:59:59.999999+00:00' if key=='to' else 'T00:00:00+00:00')
            except ValueError:
                raise DeveloperProblem('Use an ISO date range.') from None
    if dates:query['at']=dates
    category=args.get('category','')
    prefixes={'security':r'^(developer\.|security\.)','accounts':r'^(account\.|invitation\.)','authorization':r'^request\.','maintenance':r'^maintenance\.'}
    if category and category not in prefixes:raise DeveloperProblem('Unknown audit category.')
    if category:query.setdefault('$and',[]).append({'action':{'$regex':prefixes[category]}})
    # Even if future modules use the company chain, expose only account events.
    allowed=r'^(account\.|invitation\.|request\.|developer\.|security\.|maintenance\.)'
    query.setdefault('$and',[]).append({'action':{'$regex':allowed}})
    search=args.get('search','')
    if len(search)>120:raise DeveloperProblem('Audit search must be bounded.')
    if search:query['$or']=[{k:{'$regex':re.escape(search),'$options':'i'}} for k in ('actor','action','target')]
    result=args.get('result','')
    if result:
        if result not in ('success','denied','failed','recorded'):raise DeveloperProblem('Unknown audit result.')
        inferred={'denied':r'reject','failed':r'failed','recorded':r'^(?!.*(?:reject|failed))'}
        conditions=[{'details.result':result}]
        if result in inferred:conditions.append({'details.result':{'$exists':False},'action':{'$regex':inferred[result]}})
        query['$and'].append({'$or':conditions})
    source=args.get('source','')
    if source and source not in ('developer','company'):raise DeveloperProblem('Unknown audit source.')
    records=[];total=0
    for label,db in (('developer',service.control),('company',service.company)):
        if source and source!=label:continue
        total+=db.admin_audit.count_documents(query)
        for row in db.admin_audit.find(query,{'_id':0}).sort('at',-1).limit(page*size):
            row['source']=label
            row['result']=row.get('details',{}).get('result') or ('failed' if 'failed' in row['action'] else 'denied' if 'reject' in row['action'] else 'recorded')
            records.append(row)
    records.sort(key=lambda row:row['at'],reverse=True)
    chains={'developer':verify_audit(service.control),'company':verify_audit(service.company)}
    return {'records':records[(page-1)*size:page*size],'total':total,'page':page,'page_size':size,
            'pages':max(1,math.ceil(total/size)),'chain_valid':all(chains.values()),'chains':chains}
