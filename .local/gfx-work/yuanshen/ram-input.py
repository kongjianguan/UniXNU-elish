from pathlib import Path
import runpy,hashlib,tomllib
a=runpy.run_path('.local/gfx-work/check-hil-artifacts.py')
pack=a['pack']
kernel=a['kernel']
read=a['read']
p2=a['root']/'.local/images/p2-v11/p2-v11-debug-hil.img'
d1=a['root']/'.local/images/door-gpu01/door-gpu01-debug-hil.img'
def load_image(img):
    parts=pack['boot'](img)['sections']
    with pack['PyFatFS'](str(img),offset=parts['ramdisk']['offset'],read_only=True) as fs:
        payload={n.lstrip('/'):fs.readbytes(n) for n in fs.walk.files()}
    hashes={n:hashlib.sha256(v).hexdigest() for n,v in payload.items()}
    return parts,payload,hashes
if __name__=='__main__':
    b,c=[load_image(p)[1] for p in (p2,d1)]
    parse=a['reader']['parse_addon']
    maps=[{item['name']:item['sha256'] for item in parse(x[kernel+'.gpuaddon'])} for x in [b,c]]
    print('unique P2',maps[0].keys()-maps[1].keys())
    print('unique door',len(maps[1].keys()-maps[0].keys()))
    print('changed',[k for k in maps[0].keys()&maps[1].keys() if maps[0][k]!=maps[1][k]])
    for p in [b,c]:
        print('trust count',len(a['reader']['parse_trust'](p[kernel+'.trustcache'])))
        cfg=tomllib.loads(p[a['configuration']].decode())
        del cfg['entry'][0]['args']
        print(cfg)
