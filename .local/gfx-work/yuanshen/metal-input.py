import runpy,tomllib,json
from pathlib import Path
here=Path(__file__).resolve().parent
tools=runpy.run_path(str(here/'ram-input.py'))
a=tools['a']
read=tools['read']
sha=a['pack']['INVARIANTS']['sha256_file']
kernel=a['kernel']
load_image=tools['load_image']
reader=a['reader']
root=Path.cwd()
current=Path(read(here/'frozen.json')['tree'])
folder=root/'.local/images/gfx-budget03'
g=read(folder/'gfx-budget03.manifest.json')
recipe=tomllib.loads((folder/'release-recipe.toml').read_text())
addon=kernel+'.gpuaddon'
trust=kernel+'.trustcache'
def get(key):
    return (root if key.startswith('.local/') else current)/key
if __name__=='__main__':
    p=load_image(root/'.local/images/door-ram02/door-ram02-debug-hil.img')[1]
    q=load_image(folder/g['image'])[1]
    old,new=[{x['name']:x for x in reader['parse_addon'](d[addon])} for d in [p,q]]
    print('diff',[n for n in new.keys()&old.keys() if old[n]['sha256']!=new[n]['sha256']])
    print('new',[n for n in new.keys()-old.keys() if 'venus' not in n],'old',len(old.keys()-new.keys()))
    left,right=[reader['parse_trust'](d[trust]) for d in [p,q]]
    print('trust',len(left),len(right),[len(m) for m in left if m not in right],[len(m) for m in right if m not in left])
    keys=list(g['metal']['inputs'])
    print('inputs',len(keys),len([k for k in keys if k.endswith('.patch')]),'not equal',[(k,get(k).exists()) for k in keys if not get(k).is_file() or sha(get(k))!=g['metal']['inputs'][k]][:20])
    print('resource',[k for k in keys if 'resource' in k or 'upstream' in k])
    print('patch',len(recipe['component'][addon]['patches']),[x for x in recipe['component'][addon]['patches'] if x not in keys][:5])
