import concurrent.futures,json,subprocess,sys,time
from pathlib import Path
name=sys.argv[1]
out=Path('.local/images/hotapp02')/name
build=Path('.local/hot-live/tree-queue/.local')/('client-'+name)
client='scripts/elish-hotupdate/client.py'
def run(key,argv):
    start=time.monotonic_ns()
    value=subprocess.check_output([sys.executable,'-B',*argv],timeout=120)
    end=time.monotonic_ns()
    (out/(key+'.json')).write_bytes(value)
    return dict(task=key,argv=list(map(str,argv)),start_ns=start,end_ns=end,returncode=0)
jobs={'policy':[client,'policy-check'],'signing':[client,'app-check','--component','elish-performance-app','--bundle',build/'ElishPerformance.app','--version','1.1','--build','2'],
      'analyze-history':['sprints/20261216/hotupdate/verify_hil.py','--local']}
with concurrent.futures.ThreadPoolExecutor(3) as pool:
    results=[f.result() for f in [pool.submit(run,k,v) for k,v in jobs.items()]]
    print(results)
    (out/'parallel.json').write_text(json.dumps(results,indent=2)+'\n')
