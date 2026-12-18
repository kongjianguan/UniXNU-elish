import argparse
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED,ThreadPoolExecutor,wait
from datetime import datetime,timedelta,timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlencode,urlparse

ROOT=Path(__file__).resolve().parents[2]
STATE=ROOT/'.local/upstream/watch'
SOURCES=Path(__file__).with_name('sources.json')
BUILD_LOCK=Path(__file__).with_name('graphics.lock.json')
GITLAB='https://gitlab.freedesktop.org/api/v4/projects/mesa%2Fmesa/'
LIMIT=100
WORKERS=4
BATCH=8
FAILURES=(RuntimeError,subprocess.TimeoutExpired,ValueError,KeyError,TypeError)
RETRY=re.compile(r'\b50[234]\b|timed out|EOF|reset by peer|connection reset|TLS handshake timeout',re.I)
SNAPSHOT=re.compile(r'^\d{4}-\d{2}-\d{2}T\d{6}-\d{4}\.json$')
EXPLICIT_DEPS=(
    'scripts/upstream/sources.json',
    'scripts/upstream/graphics.lock.json',
    'drivers/AdrenoMetal/bridge/rust_bridge.py',
    'drivers/AdrenoMetal/bridge/turnip.py',
    'drivers/AdrenoMetal/bridge/metal_bundle.py',
    'drivers/AdrenoMetal/bridge/build-display.py',
    'drivers/AdrenoMetal/bridge/door_profile.py',
    'drivers/AdrenoMetal/bridge/component_cache.py',
    'drivers/AdrenoMetal/bridge/memory_source.py',
    'drivers/AdrenoMetal/bridge/remote_rust.py',
    'drivers/AdrenoMetal/bridge/render-hot.order',
    'scripts/wsl/performance/ElishPerformance.h',
    'scripts/wsl/verify-metal.py',
    'scripts/wsl/macho_sign.py',
    'sprints/20261130/hil-run44-os-stability-perf/patches/metal-sandbox-shader-cache.patch',
    'scripts/wsl/verify-elish-source.sh',
    'scripts/build-performance-kernel.sh',
)
PATCH_DIRS=('drivers/AdrenoMetal/bridge','scripts/wsl','scripts/upstream/patches')
EXTERNAL_DIRS=('scripts/upstream/patches/external',)
TRACKED_INPUTS=(
    'drivers/AdrenoMetal/bridge/*.h',
    '.local/dag-bangdream/turnip-build/inputs/mesa/*.patch',
    '.local/elish-display/mac-night-cache/run43-bridge-work/drivers/AdrenoMetal/bridge/*.h',
    '.local/elish-display/sprint-20261130/hil-run8/metal-input/drivers/GopFramebuffer/*.h',
    '.local/elish-display/sprint-20261130/hil-run8/metal-input/include/*.h',
)
REPO_FIELDS='''nameWithOwner isArchived isFork parent{nameWithOwner}
defaultBranchRef{name target{oid ... on Commit{committedDate messageHeadline}}}
refs(refPrefix:"refs/heads/",first:100){totalCount pageInfo{hasNextPage endCursor} nodes{name target{oid ... on Commit{committedDate messageHeadline}}}}
pullRequests(states:OPEN,first:100){totalCount pageInfo{hasNextPage} nodes{number title headRefOid baseRefName updatedAt isDraft}}
issues(states:OPEN,first:100){totalCount pageInfo{hasNextPage} nodes{number title createdAt updatedAt}}
forks(first:100){totalCount pageInfo{hasNextPage} nodes{nameWithOwner}}'''


def save(path,content):
    temp=path.with_suffix(path.suffix+'.new')
    temp.write_text(json.dumps(content,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    temp.replace(path)


def run(args):
    last=''
    for attempt in range(3):
        try:result=subprocess.run(args,capture_output=True,timeout=120)
        except subprocess.TimeoutExpired:
            last='命令执行超时'
        else:
            if not result.returncode:return result.stdout
            last=result.stderr.decode(errors='replace').strip() or result.stdout.decode(errors='replace').strip()[:500] or f'命令失败 {result.returncode}'
        if attempt<2 and RETRY.search(last):time.sleep(2**attempt);continue
        raise RuntimeError(last[:500])
    raise RuntimeError(last[:500] or '命令执行失败')


def json_run(args):
    try:return json.loads(run(args))
    except ValueError as error:raise RuntimeError(f'JSON 解析失败: {error}') from error


def graphql_run(query):
    last=''
    for attempt in range(3):
        try:result=subprocess.run(['gh','api','graphql','-f','query='+query],capture_output=True,timeout=120)
        except subprocess.TimeoutExpired:
            last='GraphQL 请求超时'
        else:
            out=result.stdout.decode(errors='replace')
            err=result.stderr.decode(errors='replace').strip()
            try:payload=json.loads(out) if out.strip() else None
            except ValueError:payload=None
            if isinstance(payload,dict) and isinstance(payload.get('data'),dict):return payload
            last=err or out.strip()[:500] or 'GraphQL 返回为空'
        if attempt<2 and RETRY.search(last):time.sleep(2**attempt);continue
        raise RuntimeError(last[:500])
    raise RuntimeError(last[:500])


def error_text(errors):
    return '; '.join(f"{error.get('type','ERROR')}: {error.get('message','')}" for error in errors)[:500]


def rest_pages(path):
    rows=[]
    page=1
    sep='&' if '?' in path else '?'
    while True:
        batch=json_run(['gh','api',f'{path}{sep}per_page=100&page={page}'])
        if not isinstance(batch,list) or len(batch)>100 or not all(isinstance(row,dict) for row in batch):
            raise RuntimeError(f'分页返回类型错误 {path}')
        rows.extend(batch)
        if len(batch)<100:return rows
        page+=1
        if page>100:raise RuntimeError(f'分页过多 {path}')


def wait_search_reset():
    reset=json_run(['gh','api','rate_limit'])['resources']['search']['reset']
    while time.time()<reset+1:time.sleep(min(30,max(1,reset-time.time()+1)))


def search_page(query,page,per_page=100):
    params=dict(q=query,per_page=per_page,page=page)
    for attempt in range(3):
        try:data=json_run(['gh','api','search/repositories?'+urlencode(params)])
        except RuntimeError as error:
            if 'rate limit' not in str(error).lower() or attempt==2:raise
            wait_search_reset()
            continue
        if not data.get('incomplete_results'):return data
        time.sleep(1)
    raise RuntimeError('搜索结果不完整 '+query)


def search_window(term,start,end,stats):
    query=f'{term} created:{start}..{end}'
    first=search_page(query,1)
    total=first['total_count']
    if total>1000:
        if start>=end:raise RuntimeError(f'单日搜索结果超过 1000 条 {term} {start}')
        begin=datetime.strptime(start,'%Y-%m-%d').date()
        finish=datetime.strptime(end,'%Y-%m-%d').date()
        middle=begin+timedelta(days=(finish-begin).days//2)
        return search_window(term,start,middle.isoformat(),stats)+search_window(term,(middle+timedelta(days=1)).isoformat(),end,stats)
    rows=list(first['items'])
    for page in range(2,(total+99)//100+1):
        data=search_page(query,page)
        if data['total_count']!=total:raise RuntimeError(f'搜索窗口总数变化 {query}')
        rows.extend(data['items'])
    unique={row['full_name']:row for row in rows if row.get('full_name')}
    stats.append(dict(term=term,start=start,end=end,total=total,returned=len(unique)))
    if len(rows)!=total or len(unique)!=total:raise RuntimeError(f'搜索分页缺口 {query} {len(unique)}/{total}')
    return list(unique.values())


def search_term(term,stats):
    return search_window(term,'2008-01-01',datetime.now(timezone.utc).date().isoformat(),stats)


def discover(source,prior,errors):
    prior_repos=prior.get('repositories') or {}
    found=set(source['repositories'])|set(prior_repos)|set(prior.get('status') or {})|set(prior.get('unavailable') or {})
    meta={'organizations':{},'search_matches':{},'search_windows':[]}
    for org in source['organizations']:
        try:rows=rest_pages(f'orgs/{org}/repos?type=public')
        except FAILURES as error:errors['discovery/orgs/'+org]=str(error);continue
        names={row['full_name'] for row in rows if row.get('full_name')}
        if len(names)!=len(rows):
            errors['discovery/orgs/'+org]='组织仓库缺失或重复'
            continue
        found.update(names)
        meta['organizations'][org]=len(names)
    pattern=re.compile(source['search_filter'],re.I)
    for term in source['search_terms']:
        stats=[]
        try:rows=search_term(term,stats)
        except FAILURES as error:
            errors['discovery/search/'+term]=str(error)
            meta['search_windows'].extend(stats)
            continue
        meta['search_windows'].extend(stats)
        hits=set()
        for row in rows:
            name=row.get('full_name')
            if not name:continue
            text=' '.join([name,row.get('description') or '',' '.join(row.get('topics') or [])])
            if pattern.search(text):hits.add(name)
        meta['search_matches'][term]=len(hits)
        found.update(hits)
    return found,meta


def commit_fields(target):
    target=target or {}
    return dict(oid=target.get('oid'),committedDate=target.get('committedDate'),messageHeadline=target.get('messageHeadline'))


def issue_fields(row):
    return dict(number=row.get('number'),title=row.get('title'),createdAt=row.get('createdAt',row.get('created_at')),updatedAt=row.get('updatedAt',row.get('updated_at')))


def branch_page(name,cursor):
    owner,repo=name.split('/',1)
    after='' if cursor is None else f',after:{json.dumps(cursor)}'
    query=f'query {{ repository(owner:{json.dumps(owner)},name:{json.dumps(repo)}) {{ refs(refPrefix:"refs/heads/",first:100{after}) {{ totalCount pageInfo{{hasNextPage endCursor}} nodes{{name target{{oid ... on Commit{{committedDate messageHeadline}}}}}}}} }} }}'
    payload=graphql_run(query)
    errors=payload.get('errors') or []
    item=(payload.get('data') or {}).get('repository')
    if errors or not item or not item.get('refs'):raise RuntimeError(error_text(errors) or f'分支分页失败 {name}')
    return item['refs']


def checked_page(connection,field,offset=0):
    if not isinstance(connection,dict):raise ValueError('GraphQL 连接缺失 '+field)
    nodes=connection.get('nodes')
    info=connection.get('pageInfo')
    total=connection.get('totalCount')
    if (type(total) is not int or total<offset or not isinstance(nodes,list) or
            len(nodes)!=min(LIMIT,total-offset) or not all(isinstance(node,dict) for node in nodes) or
            not isinstance(info,dict) or info.get('hasNextPage') is not (offset+len(nodes)<total)):
        raise ValueError('GraphQL 分页不完整 '+field)
    return nodes


def checked_rows(rows,key,total,field):
    values=[row.get(key) for row in rows if isinstance(row,dict)]
    valid=all(type(value) is int and value>0 for value in values) if key=='number' else all(
        isinstance(value,str) and value.count('/')==1 and all(value.split('/')) for value in values)
    if len(rows)!=total or len(values)!=total or not valid or len(set(values))!=total:
        raise ValueError('仓库条目重复、缺失或总数变化 '+field)
    return rows


def repository_rows(name,connection,field,key,endpoint,rest_key=None):
    rows=checked_page(connection,field)
    if connection['pageInfo']['hasNextPage']:
        rows=rest_pages(f'repos/{name}/{endpoint}')
        if field=='issues':rows=[row for row in rows if 'pull_request' not in row]
        key=rest_key or key
    return checked_rows(rows,key,connection['totalCount'],field)


def parse_repository(item):
    if not isinstance(item,dict):raise ValueError('GraphQL 仓库条目无效')
    name=item.get('nameWithOwner')
    if not name:raise RuntimeError('GraphQL 缺少 nameWithOwner')
    refs=item.get('refs')
    pulls=item.get('pullRequests')
    issues_conn=item.get('issues')
    forks=item.get('forks')
    if not all(isinstance(value,dict) for value in (refs,pulls,issues_conn,forks)):raise RuntimeError(f'GraphQL 连接缺失 {name}')
    branches={}
    connection=refs
    cursors=set()
    while True:
        nodes=checked_page(connection,'refs',len(branches))
        if connection['totalCount']!=refs['totalCount']:raise ValueError('分支总数变化 '+name)
        for node in nodes:
            branch=node.get('name')
            target=node.get('target')
            if (not isinstance(branch,str) or not branch or branch in branches or not isinstance(target,dict) or
                    not re.fullmatch('[0-9a-f]{40}',target.get('oid') or '')):
                raise ValueError('分支重复或缺少目标 '+name)
            branches[branch]=commit_fields(target)
        page=connection['pageInfo']
        if not page['hasNextPage']:break
        cursor=page.get('endCursor')
        if not cursor or cursor in cursors:raise ValueError('分支分页游标缺失或重复 '+name)
        cursors.add(cursor)
        connection=branch_page(name,cursor)
    rows=repository_rows(name,pulls,'pullRequests','number','pulls?state=open')
    prs={str(row['number']):dict(number=row['number'],title=row.get('title'),
         headRefOid=row.get('headRefOid') or (row.get('head') or {}).get('sha'),
         baseRefName=row.get('baseRefName') or (row.get('base') or {}).get('ref'),
         updatedAt=row.get('updatedAt',row.get('updated_at')),isDraft=bool(row.get('isDraft',row.get('draft')))) for row in rows}
    rows=repository_rows(name,issues_conn,'issues','number','issues?state=open')
    issues={str(row['number']):issue_fields(row) for row in rows}
    rows=repository_rows(name,forks,'forks','nameWithOwner','forks','full_name')
    forks_list=sorted(row.get('nameWithOwner') or row['full_name'] for row in rows)
    return dict(canonical=name,archived=bool(item.get('isArchived')),default=(item.get('defaultBranchRef') or {}).get('name'),isFork=bool(item.get('isFork')),parent=(item.get('parent') or {}).get('nameWithOwner'),branches=branches,pulls=prs,issues=issues,forks=forks_list)


def graphql_repos(names):
    aliases={f'r{index}':name for index,name in enumerate(names)}
    parts=[]
    for alias,name in aliases.items():
        owner,repo=name.split('/',1)
        parts.append(f'{alias}:repository(owner:{json.dumps(owner)},name:{json.dumps(repo)})'+'{'+REPO_FIELDS+'}')
    payload=graphql_run('query {'+' '.join(parts)+'}')
    data=payload.get('data') or {}
    grouped=defaultdict(list)
    extra=[]
    for error in payload.get('errors') or []:
        path=error.get('path') or []
        if path and path[0] in aliases:grouped[path[0]].append(error)
        else:extra.append(error)
    projects={}
    missing={}
    failed={}
    warnings={}
    for alias,name in aliases.items():
        errors=grouped.get(alias,[])
        item=data.get(alias)
        if item is None:
            if errors and all(error.get('type')=='NOT_FOUND' for error in errors):missing[name]=error_text(errors)
            else:failed[name]=error_text(errors) if errors else 'GraphQL 返回缺少仓库数据'
            continue
        critical=[error for error in errors if len(error.get('path') or [])<=1 or (error.get('path') or [None,None])[1] in ('refs','pullRequests','issues','forks','defaultBranchRef')]
        if critical:
            failed[name]=error_text(critical)
            continue
        try:projects[name]=parse_repository(item)
        except FAILURES as error:failed[name]=str(error)
        else:
            if errors:warnings[name]=error_text(errors)
    if extra:
        message=error_text(extra)
        for name in names:
            if name not in projects and name not in missing:failed.setdefault(name,message)
        warnings['graphql']=message
    return projects,missing,failed,warnings


def repositories(seeds,prior,warnings):
    prior_repos=prior.get('repositories') or {}
    known=set(seeds)|set(prior_repos)|set(prior.get('status') or {})|set(prior.get('unavailable') or {})
    for item in prior_repos.values():known.update(item.get('forks') or [])
    known.discard('mesa/mesa')
    checked=set()
    projects={}
    missing={}
    failed={}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        jobs={}
        while True:
            todo=sorted(name for name in known if name.lower() not in checked)
            for name in todo:checked.add(name.lower())
            for index in range(0,len(todo),BATCH):
                batch=todo[index:index+BATCH]
                jobs[pool.submit(graphql_repos,batch)]=batch
            if not jobs:break
            while jobs:
                done,_=wait(jobs,return_when=FIRST_COMPLETED)
                for future in done:
                    batch=jobs.pop(future)
                    try:found,not_found,partial,batch_warnings=future.result()
                    except FAILURES as error:
                        if len(batch)>1:
                            half=len(batch)//2
                            for part in (batch[:half],batch[half:]):jobs[pool.submit(graphql_repos,part)]=part
                        else:failed[batch[0]]=str(error)
                        continue
                    projects.update(found)
                    missing.update(not_found)
                    warnings.update({'graphql/'+key:value for key,value in batch_warnings.items()})
                    for name in batch:
                        previous=prior_repos.get(name)
                        if previous:known.update(previous.get('forks') or [])
                        if name in found:known.update(found[name].get('forks') or [])
                    for name,message in partial.items():
                        if len(batch)>1:jobs[pool.submit(graphql_repos,[name])]=[name]
                        else:failed[name]=message
    return projects,missing,failed


def gitlab(endpoint,**params):
    url=GITLAB+endpoint
    if params:url+='?'+urlencode(params)
    return json_run(['curl','-fsSL','--max-time','60','--retry','2',url])


def gitlab_rows(endpoint,key,**params):
    seen=set()
    page=1
    while True:
        rows=gitlab(endpoint,page=page,per_page=LIMIT,**params)
        if not isinstance(rows,list) or len(rows)>LIMIT:raise ValueError('GitLab 分页错误 '+endpoint)
        for row in rows:
            if not isinstance(row,dict) or not row.get(key) or row[key] in seen:
                raise ValueError('GitLab 条目缺失或分页重复 '+endpoint)
            seen.add(row[key])
            yield row
        if len(rows)<LIMIT:return
        page+=1


def mesa(since):
    head=gitlab('repository/commits/main')['id']
    commits={}
    pulls={}
    for path in ('src/freedreno','src/compiler/nir','src/compiler/spirv'):
        for row in gitlab_rows('repository/commits','id',ref_name=head,path=path,since=since):
            commit=commits.setdefault(row['id'],dict(oid=row['id'],sha=row['id'],branch='main',committedDate=row['committed_date'],messageHeadline=row['title'],title=row['title'],date=row['committed_date'],paths=[]))
            commit['paths'].append(path)
    for word in ('turnip','freedreno','ir3','nir'):
        for row in gitlab_rows('merge_requests','iid',scope='all',state='opened',search=word,**{'in':'title'}):
            pulls[str(row['iid'])]=dict(title=row['title'],headRefOid=row['sha'],updatedAt=row['updated_at'])
    return dict(canonical='mesa/mesa',archived=False,default='main',isFork=False,parent=None,branches={'main':dict(oid=head)},pulls=pulls,issues={},forks=[],commits=commits)


def dependencies():
    tracked=subprocess.check_output(['git','ls-files','-z','--',*TRACKED_INPUTS],cwd=ROOT,text=True)
    paths=[ROOT/name for name in tracked.split('\0') if name and (ROOT/name).is_file()]
    for name in EXPLICIT_DEPS:
        path=ROOT/name
        if path.is_file():paths.append(path)
    for subdir in PATCH_DIRS:paths.extend((ROOT/subdir).rglob('*.patch'))
    for subdir in EXTERNAL_DIRS:paths.extend(path for path in (ROOT/subdir).rglob('*') if path.is_file())
    result={}
    for path in sorted(set(paths),key=str):
        if path.resolve()!=path:raise ValueError('依赖路径含符号链接 '+str(path.relative_to(ROOT)))
        result[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def dependency_area(path):
    if path.startswith('.local/dag-bangdream/turnip-build/'):return 'Mesa 固定补丁'
    if path.startswith('.local/elish-display/'):return 'Metal 编译头文件'
    if path.startswith('drivers/AdrenoMetal'):return 'AdrenoMetal 图形驱动桥接'
    if path.startswith('scripts/wsl'):return 'WSL 构建补丁'
    if path.startswith('scripts/upstream/patches/external'):return '上游外置输入快照'
    if path.startswith('scripts/upstream/patches'):return '上游差异补丁'
    if path=='scripts/upstream/sources.json':return '上游监控配置'
    if path=='scripts/upstream/graphics.lock.json':return '上游固定版本与修复补丁'
    if 'kernel' in path:return '内核构建'
    return '本地输入'


def repository_slug(url):
    parsed=urlparse(url or '')
    path=parsed.path.strip('/')
    if parsed.netloc=='gitlab.freedesktop.org' and path=='mesa/mesa':return 'mesa/mesa'
    return path


def build_sources():
    lock=json.loads(BUILD_LOCK.read_bytes())
    sequences=lock.get('build',{}).get('sequences') or {}
    sequence_names={'adrenometal':'metal','translator':'translator','mesa':'turnip'}
    result={}
    for component,row in sorted((lock.get('sources') or {}).items()):
        patches={}
        candidates=list(row.get('patches') or [])+list(row.get('build_patches') or [])+list(sequences.get(sequence_names.get(component,''),[]) or [])
        for patch in candidates:
            path=patch.get('path')
            if not path:continue
            targets=sorted(set(patch.get('targets') or ([patch['target']] if patch.get('target') else [])))
            patches[path]=dict(path=path,sha256=patch.get('sha256'),targets=targets)
        result[component]=dict(project=repository_slug(row.get('repository')),repository=row.get('repository'),baseline_commit=row.get('commit'),patches=[patches[path] for path in sorted(patches)])
    return result


def patch_inventory(inputs,sources):
    by_digest=defaultdict(list)
    for path,digest in sorted(inputs.items()):
        if path.endswith('.patch'):by_digest[digest].append(path)
    duplicates={digest:paths for digest,paths in by_digest.items() if len(paths)>1}
    drift=[]
    matched=0
    for component,source in sorted(sources.items()):
        for patch in source['patches']:
            path=patch['path']
            actual=inputs.get(path)
            if actual and actual==patch['sha256']:
                matched+=1
                continue
            drift.append(dict(component=component,path=path,locked=patch['sha256'],current=actual,
                              state='modified' if actual else 'missing',targets=patch['targets']))
    return dict(files=sum(map(len,by_digest.values())),matched=matched,drift=drift,duplicates=duplicates)


def fix_references(project,row,sources):
    names={project.lower()}
    for key in ('canonical','parent'):
        if (row or {}).get(key):names.add(str(row[key]).lower())
    return sorted(component for component,item in sources.items() if item['project'].lower() in names)


def dependency_references(path,sources):
    lock_path=BUILD_LOCK.relative_to(ROOT).as_posix()
    refs={component for component,item in sources.items() if path==lock_path or any(patch['path']==path for patch in item['patches'])}
    if path.startswith('drivers/AdrenoMetal/bridge/'):
        name=Path(path).name
        if name=='door_profile.py':refs.update(('mesa','translator','adrenometal'))
        elif name.startswith('turnip'):refs.add('mesa')
        elif name.startswith('translator-') or name in ('rust_bridge.py','remote_rust.py'):refs.add('translator')
        else:refs.add('adrenometal')
    return sorted(refs.intersection(sources))


def annotate(change,text,rules,verification='待验证'):
    links=[rule for rule in rules if re.search(rule['pattern'],text,re.I)]
    change.update(
        nodes=sorted({node for rule in links for node in rule['nodes']}),
        issues=sorted({rule['issue'] for rule in links}) or ['未匹配已知规则，待分类'],
        risk=sorted({rule['risk'] for rule in links}) or ['影响范围待分类'],
        dependencies=sorted({dependency for rule in links for dependency in rule['dependencies']}),
        applicability='待核实源码' if links else '待分类',
        verification=verification,
    )
    return change


def branch_commit_entry(branch,detail,previous=None):
    oid=(detail or {}).get('oid')
    if not oid:return None
    headline=(detail or {}).get('messageHeadline')
    return dict(oid=oid,sha=oid,branch=branch,previous=previous,committedDate=(detail or {}).get('committedDate'),messageHeadline=headline,title=headline)


def comparison_page(repo,before,after,page):
    data=json_run(['gh','api',f'repos/{repo}/compare/{before}...{after}?per_page=100&page={page}'])
    relation=dict(merge_base=data['merge_base_commit']['sha'],ahead=data['ahead_by'],behind=data['behind_by'])
    total=data['total_commits']
    batch=data['commits']
    if (data['base_commit']['sha']!=before or not relation['merge_base'] or not 0<=total<=relation['ahead'] or
            relation['behind']<0 or not isinstance(batch,list) or len(batch)>100):
        raise ValueError('比较基线、双向计数或提交列表无效')
    return relation,total,batch


def split_comparison(repo,before,after,relation,total):
    if relation['behind'] or relation['merge_base']!=before or total<2:
        raise ValueError('截断区间未验证为快进')
    middle,count,batch=comparison_page(repo,before,after,max(1,(total+199)//200))
    if middle!=relation or count!=total or not batch:raise ValueError('截断区间中点缺失')
    pivot=batch[(len(batch)-1)//2]['sha']
    if not re.fullmatch('[0-9a-f]{40}',pivot) or pivot in (before,after):raise ValueError('中点无效')
    left,_,_=comparison_page(repo,before,pivot,1)
    right,_,_=comparison_page(repo,pivot,after,1)
    if (left['merge_base']!=before or right['merge_base']!=pivot or left['behind'] or right['behind'] or
            not min(left['ahead'],right['ahead']) or left['ahead']+right['ahead']!=relation['ahead']):
        raise ValueError('分段祖先或计数不符')
    return pivot,left,right


def compare_commits(repo,before,after,warnings,progress):
    commits=[]
    seen=set(progress.get('seen',[]))
    page=progress.get('page',1)
    key=f'commits/{repo}/{before}..{after}'
    try:
        for attempt in range(10):
            relation,total,batch=comparison_page(repo,before,after,page)
            if progress.get('relation',relation)!=relation:raise ValueError('比较关系变化')
            progress['relation']=relation
            if total<relation['ahead']:
                if seen:raise ValueError('已分页区间出现截断')
                progress['split']=split_comparison(repo,before,after,relation,total)
                warnings[key]=f"比较接口仅列出 {total}/{relation['ahead']}，已校验分段，待续查"
                return commits
            received=set()
            for row in batch:
                if not isinstance(row,dict):raise ValueError('提交记录无效')
                sha=row.get('sha')
                if not isinstance(sha,str) or not re.fullmatch('[0-9a-f]{40}',sha):raise ValueError('提交 SHA 无效')
                received.add(sha)
            expected=min(100,total-(page-1)*100)
            if len(received)>expected or len(seen | received)>min(page*100,total):raise ValueError('提交数超限')
            if total and page*100>=total and len(received)==expected and after not in received:
                raise ValueError('比较结果缺少目标提交')
            for row in batch:
                sha=row['sha']
                if sha in seen:continue
                commit=row.get('commit') or {}
                headline=(commit.get('message') or '').partition('\n')[0]
                date=(commit.get('committer') or commit.get('author') or {}).get('date')
                commits.append(dict(oid=sha,sha=sha,branch=None,committedDate=date,messageHeadline=headline,title=headline))
                seen.add(sha)
            if len(received)!=expected or len(batch)!=expected or len(seen)!=min(page*100,total):
                raise ValueError(f'提交列表截断或重复 {len(seen)}/{total}')
            if len(seen)==total:
                progress.pop('seen',None)
                progress.pop('page',None)
                return commits
            page+=1
        warnings[key]=f'提交分页达到单轮上限，续查第 {page} 页'
    except FAILURES as error:
        warnings[key]=str(error)
    progress.update(page=page,seen=sorted(seen))
    return commits


def pull_signature(row):
    row=row or {}
    return row.get('number'),row.get('title'),row.get('headRefOid'),row.get('baseRefName'),bool(row.get('isDraft'))


def issue_signature(row):
    row=row or {}
    return row.get('number'),row.get('title')


def known_commits(prior_repos):
    known=set()
    for project,row in prior_repos.items():
        for detail in (row.get('branches') or {}).values():
            oid=(detail or {}).get('oid')
            if oid:known.add((project,oid))
        for sha in row.get('commits') or {}:known.add((project,sha))
    return known


def fresh_commit(entry,watermark):
    date=(entry or {}).get('committedDate')
    if not date or not watermark:return True
    return datetime.fromisoformat(date.replace('Z','+00:00'))>datetime.fromisoformat(watermark.replace('Z','+00:00'))


def difference(prior_repos,prior_status,current_repos,current_status,rules,warnings,build_source_map=None,prior_checked=None,
               pending=None,comparisons=None):
    build_source_map=build_source_map or {}
    changes=[]
    seen_commits=known_commits(prior_repos)
    ranges={}
    for job in pending or []:
        ranges[job['project'],job['before'],job['after']]=job
        seen_commits.update((job['project'],sha) for sha in job.get('seen',[]))
        if job.get('reported_head'):seen_commits.add((job['project'],job['after']))
    def emit(project,kind,action,key,detail,before=None,verification='待验证'):
        change=dict(project=project,kind=kind,action=action,key=key,detail=detail or {})
        if before is not None:change['before']=before
        detail=detail or {}
        text=' '.join([project,str(key),str(detail.get('title','')),str(detail.get('messageHeadline','')),str(detail.get('fork','')),str(detail.get('field',''))])
        annotate(change,text,rules,verification)
        refs=fix_references(project,current_repos.get(project) or prior_repos.get(project),build_source_map)
        if refs:change['fix_refs']=refs
        changes.append(change)
    def add_commit(project,entry,branch=None,before_oid=None,fallback_oid=None):
        oid=(entry or {}).get('oid') or (entry or {}).get('sha') or fallback_oid
        if not oid or (project,oid) in seen_commits:return
        full=dict(entry or {})
        full['oid']=oid
        full.setdefault('sha',oid)
        if branch is not None:full['branch']=branch
        if before_oid and not full.get('previous'):full['previous']=before_oid
        seen_commits.add((project,oid))
        emit(project,'commit','added',oid,full)
    for project in sorted(set(current_repos)|set(current_status)):
        row=current_repos.get(project)
        current=current_status.get(project) or {}
        previous=prior_status.get(project) or {}
        state=current.get('state','ok')
        prior_state=previous.get('state') or ('ok' if project in prior_repos else 'absent')
        prior_row=prior_repos.get(project)
        if state!='ok':
            if prior_state!=state:
                verification='仓库缺失，保留历史值' if state=='missing' else '获取失败，保留历史值，待重试'
                emit(project,'repository',state,project,{'state':state,'error':current.get('error'),'last_success':current.get('last_success')},verification=verification)
            continue
        if prior_row is None:
            if prior_state in ('missing','error'):
                emit(project,'repository','recovered',project,{'state':'ok','previous_error':previous.get('error')},before={'state':prior_state})
            else:
                summary=dict(canonical=row.get('canonical'),default=row.get('default'),isFork=row.get('isFork'),parent=row.get('parent'),branches=len(row.get('branches') or {}),pulls=len(row.get('pulls') or {}),issues=len(row.get('issues') or {}),forks=len(row.get('forks') or []))
                emit(project,'repository','added',project,summary)
            continue
        if prior_state in ('missing','error'):
            emit(project,'repository','recovered',project,{'state':'ok','previous_error':previous.get('error')},before={'state':prior_state})
        watermark=previous.get('last_success') if prior_state in ('missing','error') else prior_checked
        for field,default in (('canonical',project),('archived',False),('default',None)):
            before=prior_row.get(field,default)
            after=row.get(field,default)
            if before!=after:emit(project,'repository','updated',field,{'field':field,'from':before,'to':after},before=before)
        for field in ('isFork','parent'):
            if field in prior_row and field in row and prior_row[field]!=row[field]:
                emit(project,'repository','updated',field,{'field':field,'from':prior_row[field],'to':row[field]},before=prior_row[field])
        before_branches=prior_row.get('branches') or {}
        after_branches=row.get('branches') or {}
        for name in sorted(before_branches.keys()|after_branches.keys()):
            before=before_branches.get(name)
            after=after_branches.get(name)
            if before is None:
                emit(project,'branches','added',name,after)
                entry=branch_commit_entry(name,after)
                if entry and (project,entry['oid']) not in seen_commits and fresh_commit(entry,watermark):
                    add_commit(project,entry,name)
            elif after is None:
                emit(project,'branches','removed',name,before)
            elif before.get('oid')!=after.get('oid'):
                emit(project,'branches','updated',name,after,before=before)
                if project!='mesa/mesa' and before.get('oid') and after.get('oid'):
                    ranges.setdefault((project,before['oid'],after['oid']),dict(project=project,repo=row.get('canonical') or project,
                                      before=before['oid'],after=after['oid'],branch=name,head=after))
        before_pulls=prior_row.get('pulls') or {}
        after_pulls=row.get('pulls') or {}
        for key in sorted(before_pulls.keys()|after_pulls.keys(),key=str):
            before=before_pulls.get(key)
            after=after_pulls.get(key)
            if before is None:emit(project,'pulls','added',key,after)
            elif after is None:emit(project,'pulls','removed',key,before)
            elif pull_signature(before)!=pull_signature(after):emit(project,'pulls','updated',key,after,before=before)
        if 'issues' in prior_row:
            before_issues=prior_row.get('issues') or {}
            after_issues=row.get('issues') or {}
            for key in sorted(before_issues.keys()|after_issues.keys(),key=str):
                before=before_issues.get(key)
                after=after_issues.get(key)
                if before is None:emit(project,'issues','added',key,after)
                elif after is None:emit(project,'issues','removed',key,before)
                elif issue_signature(before)!=issue_signature(after):emit(project,'issues','updated',key,after,before=before)
        before_forks=set(prior_row.get('forks') or [])
        after_forks=set(row.get('forks') or [])
        for fork in sorted(after_forks-before_forks):emit(project,'fork','added',fork,{'fork':fork,'parent':project})
        for fork in sorted(before_forks-after_forks):emit(project,'fork','removed',fork,{'fork':fork,'parent':project},before={'fork':fork,'parent':project})
        before_commits=prior_row.get('commits') or {}
        for sha,entry in (row.get('commits') or {}).items():
            if sha not in before_commits:add_commit(project,entry,(entry or {}).get('branch'),fallback_oid=sha)
    for project in sorted(prior_repos.keys()-current_repos.keys()):
        if (prior_status.get(project) or {}).get('state','ok')=='ok':
            emit(project,'repository','missing',project,{'state':'missing','last_success':(prior_status.get(project) or {}).get('last_success')},verification='仓库缺失，保留历史值')
    if pending is not None:pending.clear()
    for (project,before,after),job in ranges.items():
        if (current_status.get(project) or {}).get('state','ok')!='ok':
            if pending is not None:pending.append(job)
            continue
        rows=compare_commits(job['repo'],before,after,warnings,job)
        for entry in rows:add_commit(project,entry,job['branch'],before)
        if 'split' in job:
            pivot,left,right=job['split']
            if pending is not None:
                common=dict(project=project,repo=job['repo'],branch=job['branch'])
                pending.append(dict(common,before=before,after=pivot,relation=left,head=dict(oid=pivot)))
                pending.append(dict(common,before=pivot,after=after,relation=right,head=job['head'],reported_head=True))
            add_commit(project,branch_commit_entry(job['branch'],job['head'],before))
        elif 'page' in job:
            if 'relation' not in job or job['relation']['ahead']:
                add_commit(project,branch_commit_entry(job['branch'],job['head'],before))
                job['reported_head']=True
            if pending is not None:pending.append(job)
        elif comparisons is not None:comparisons.append(job)
    return changes


def dependency_difference(prior_inputs,current_inputs,rules,build_source_map=None):
    build_source_map=build_source_map or {}
    changes=[]
    for path in sorted(set(prior_inputs)|set(current_inputs)):
        before=prior_inputs.get(path)
        after=current_inputs.get(path)
        if before==after:continue
        action='added' if before is None else 'removed' if after is None else 'modified'
        area=dependency_area(path)
        change=dict(project='local',kind='dependency',action=action,key=path,detail=dict(path=path,area=area,before=before,after=after))
        annotate(change,path+' '+area,rules,'本地依赖变化，待验证')
        refs=dependency_references(path,build_source_map)
        if refs:change['fix_refs']=refs
        changes.append(change)
    return changes


def normalize_prior(document):
    if not document:return {}
    repos=dict(document.get('repositories') or {})
    status={name:dict(value) for name,value in (document.get('status') or {}).items()}
    checked=document.get('checked')
    for name in repos:status.setdefault(name,dict(state='ok',checked=checked,last_success=checked))
    unavailable={name:dict(value) for name,value in (document.get('unavailable') or {}).items()}
    for scope,message in (document.get('errors') or {}).items():
        if '/' not in scope or scope.startswith(('discovery/','dependency:')):continue
        text=str(message)
        missing=any(token in text for token in ('NOT_FOUND','Could not resolve to a Repository','HTTP 404'))
        state='missing' if missing else 'error'
        if scope not in repos:
            status[scope]=dict(state=state,checked=checked,last_success=None,error=text,first_seen=checked)
            if missing:unavailable.setdefault(scope,dict(error=text,first_seen=checked,last_success=None))
        elif status.get(scope,{}).get('state','ok')=='ok':
            status[scope]=dict(state=state,checked=checked,last_success=checked,error=text,first_seen=checked)
    return dict(document,repositories=repos,status=status,unavailable=unavailable)


def prior_state():
    latest=STATE/'latest.json'
    if latest.is_file():return normalize_prior(json.loads(latest.read_bytes()))
    snapshots=sorted(path for path in STATE.glob('*.json') if SNAPSHOT.match(path.name))
    return normalize_prior(json.loads(snapshots[-1].read_bytes())) if snapshots else {}


def inspect():
    source=json.loads(SOURCES.read_bytes())
    prior=prior_state()
    build_source_map=build_sources()
    started=datetime.now(timezone.utc).isoformat(timespec='seconds')
    since=prior.get('checked') or source['since']
    errors={}
    warnings={}
    seeds,discovery=discover(source,prior,errors)
    mesa_since=(prior.get('since_by_source') or {}).get('mesa/mesa',since)
    with ThreadPoolExecutor(max_workers=2) as pool:
        mesa_job=pool.submit(mesa,mesa_since)
        projects,missing,failed=repositories(seeds,prior,warnings)
        try:mesa_project=mesa_job.result()
        except FAILURES as error:
            errors['mesa/mesa']=str(error)
            mesa_project=None
    if mesa_project is not None:projects['mesa/mesa']=mesa_project
    else:failed['mesa/mesa']=errors['mesa/mesa']
    prior_repos=prior.get('repositories') or {}
    prior_status=prior.get('status') or {}
    for name,message in failed.items():errors.setdefault(name,message)
    merged={}
    status={}
    unavailable={}
    names=set(prior_repos)|set(prior_status)|set(projects)|set(missing)|set(failed)
    for name in sorted(names):
        if name in projects:
            merged[name]=projects[name]
            status[name]=dict(state='ok',checked=started,last_success=started)
            continue
        if name in prior_repos:merged[name]=prior_repos[name]
        state='missing' if name in missing else 'error'
        message=missing.get(name) or failed.get(name) or errors.get(name) or '未返回仓库数据'
        previous=prior_status.get(name) or {}
        last_success=previous.get('last_success') if previous.get('state') in ('missing','error') else previous.get('last_success') or (prior.get('checked') if name in prior_repos else None)
        first_seen=previous.get('first_seen') if previous.get('state')==state else started
        status[name]=dict(state=state,checked=started,last_success=last_success,first_seen=first_seen,error=message)
        if state=='missing':
            old=(prior.get('unavailable') or {}).get(name) or {}
            unavailable[name]=dict(error=message,first_seen=old.get('first_seen') or previous.get('first_seen') or first_seen,last_success=last_success)
        else:errors.setdefault(name,message)
    inputs=dependencies()
    inventory=patch_inventory(inputs,build_source_map)
    for row in inventory['drift']:
        key='dependency:'+row['path']
        if row['state']=='missing':errors[key]='锁定补丁缺失'
        else:warnings[key]='当前补丁与历史锁不符，需分别核实构建版本'
    for digest,paths in inventory['duplicates'].items():warnings['dependency:'+digest]='补丁内容重复: '+', '.join(paths)
    pending=list(prior.get('pending_comparisons') or [])
    comparisons=[]
    changes=difference(prior_repos,prior_status,merged,status,source['rules'],warnings,build_source_map,prior.get('checked'),
                       pending,comparisons)
    dep_changes=dependency_difference(prior.get('inputs') or {},inputs,source['rules'],build_source_map)
    all_changes=changes+dep_changes
    since_by_source=dict(prior.get('since_by_source') or {})
    if mesa_project is not None:since_by_source['mesa/mesa']=started
    elif 'mesa/mesa' not in since_by_source:since_by_source['mesa/mesa']=mesa_since
    result=dict(since=since,checked=started,errors=errors,warnings=warnings,unavailable=unavailable,discovery=discovery,repositories=merged,status=status,inputs=inputs,since_by_source=since_by_source,build_sources=build_source_map)
    result['pending_comparisons']=pending
    result['patch_inventory']=inventory
    name=started.replace(':','').replace('+','-')
    save(STATE/(name+'.json'),result)
    save(STATE/(name+'.changes.json'),dict(since=since,checked=started,errors=errors,warnings=warnings,unavailable=unavailable,discovery=discovery,build_sources=build_source_map,dependencies=[change['key'] for change in dep_changes],dependency_changes=dep_changes,changes=all_changes,
                                         comparisons=comparisons,pending_comparisons=pending,patch_inventory=inventory))
    save(STATE/'latest.json',result)
    print(json.dumps(dict(snapshot=name,projects=len(merged),fresh=len(projects),branches=sum(len(project.get('branches') or {}) for project in merged.values()),prs=sum(len(project.get('pulls') or {}) for project in merged.values()),issues=sum(len(project.get('issues') or {}) for project in merged.values()),changes=len(all_changes),dependencies=len(dep_changes),missing=len(unavailable),errors=len(errors),warnings=len(warnings),comparisons=len(comparisons),pending_comparisons=len(pending),discovery=discovery),ensure_ascii=False))
    return int(bool(errors or pending))


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--local-only',action='store_true',help='只读核对本机补丁，不访问上游或推进快照')
    args=parser.parse_args()
    if args.local_only:
        inputs=dependencies()
        inventory=patch_inventory(inputs,build_sources())
        print(json.dumps(dict(inputs=len(inputs),patch_inventory=inventory),sort_keys=True,ensure_ascii=False))
        return int(bool(inventory['drift'] or inventory['duplicates']))
    STATE.mkdir(parents=True,exist_ok=True)
    os.environ['TMPDIR']=str(STATE)
    with (STATE/'watch.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print('上游检查未取得独占锁',file=sys.stderr)
            return 2
        subprocess.run([sys.executable,'-B',ROOT/'scripts/elish_disk.py','--dry-run','--peak-mib','64'],check=True,stdout=subprocess.DEVNULL)
        return inspect()


if __name__=='__main__':sys.exit(main())
