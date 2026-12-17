import re
import subprocess
import time

from device import require,save

STORE='com.apple.AppStore'
SAFARI='com.apple.mobilesafari'


def wait_for_home(request):
    deadline=time.monotonic()+65
    woke=False
    while time.monotonic()<deadline:
        try:
            front=request('ax','find','--type','Application',timeout=12)
        except RuntimeError as error:
            if 'AX screen locked' in str(error):
                if not woke:
                    state=request('ax','status')
                    require(state.get('locked') and state.get('bundle')=='com.apple.springboard','锁屏前台未确认')
                    image=request('screenshot','--scale','4','-o','lock.png')
                    require(subprocess.check_output(['magick',image,'-format','%wx%h','info:'])==b'400x640','锁屏方向异常')
                    light=float(subprocess.check_output(['magick',image,'-format','%[fx:mean]','info:']))
                    if light<.001:
                        request('key','power','85')
                        time.sleep(2)
                        image=request('screenshot','--scale','4','-o','awake.png')
                        light=float(subprocess.check_output(['magick',image,'-format','%[fx:mean]','info:']))
                        require(light>=.001,'屏幕未点亮')
                    request('swipe','800','2450','800','1100','350')
                    woke=True
            elif not any(msg in str(error) for msg in ('AX primaryApp unavailable','AX foreground changed',
                                                        'AX application accessibility inactive','AX stale reference')):
                raise
            time.sleep(2)
            continue
        if front.get('pid') and front.get('bundle'):
            state=request('ax','status')
            if state.get('locked') is False and state.get('pid')==front['pid']:
                if re.search(r'\bip=(?!169\.254\.)\d+\.',request('ping')):return state
        time.sleep(1)
    raise RuntimeError('尚未确认设备已联网且前台可用')


def inspect_store(request,folder):
    request('window-start','app-store')
    opened=False
    try:
        state=wait_for_home(request)
        request('ls-info',STORE)
        request('open-app',STORE,timeout=45)
        opened=True
        start=time.monotonic()
        samples=[]
        for offset in (6,20,45):
            time.sleep(max(0,start+offset-time.monotonic()))
            tree=request('ax','tree','--bundle',STORE,timeout=25)
            shot=request('screenshot','--scale','4','-o','store.png')
            labels={n['label'] for n in tree['nodes']}
            retry=[n for n in tree['nodes'] if n['label'] in ('重试','Retry') and n['type']=='Button' and n['enabled']]
            failed=any('无法连接' in name or 'Cannot Connect' in name for name in labels)
            samples.append(dict(elapsed_s=round(time.monotonic()-start,3),pid=tree['pid'],image=shot.name,
                                nodes=tree['count'],connection_error=failed,search=bool(labels&{'搜索','Search'})))
            save(folder/'app-store.json',dict(initial_bundle=state['bundle'],samples=samples))
            if offset==20 and failed and len(retry)==1:
                request('ax','press','--bundle',STORE,'--ref',retry[0]['ref'])
        require(not samples[-1]['connection_error'] and samples[-1]['search'],'App Store 尚未显示可用的搜索入口')
    finally:
        try:
            request('ax','close')
            if opened:
                for selector in ('process=AppStore','process=itunesstored','subsystem=com.apple.AppleMediaServices'):
                    request('oslog-query','75',selector,timeout=20)
        finally:request('window-end','app-store')


def product_link(request,folder):
    request('window-start','store-product')
    try:
        wait_for_home(request)
        request('open-app',SAFARI,timeout=45)
        time.sleep(4)
        address=request('ax','find','--bundle',SAFARI,'--identifier','URL')
        if address['count']!=1:
            address=request('ax','find','--bundle',SAFARI,'--type','TextEntry','--visible','true')
        request('screenshot','--scale','4','-o','address.png')
        fields=[n for n in address['nodes'] if n['enabled'] and not n['secure'] and
                (n['identifier']=='URL' or n['label'] in ('地址','地址栏','Address','搜索或输入网站名称'))]
        require(len(fields)==1,'浏览器地址栏尚未唯一确认')
        request('ax','press','--bundle',SAFARI,'--ref',fields[0]['ref'])
        time.sleep(.6)
        field=request('ax','find','--bundle',SAFARI,'--editing','true')
        require(field['count']==1 and field['pid']==address['pid'] and not field['nodes'][0]['secure'],'地址栏没有进入编辑状态')
        url='https://apps.apple.com/cn/app/id1467190251'
        event=request('ax','input',url,'--bundle',SAFARI,'--ref',field['nodes'][0]['ref'])
        require(event['verified'],'官方页面地址读回失败')
        request('screenshot','--scale','4','-o','url.png')
        key=request('ax','find','--bundle',SAFARI,'--label','前往','--visible','true')
        require(key['count']==1,'没有识别到前往按钮')
        request('ax','press','--bundle',SAFARI,'--ref',key['nodes'][0]['ref'])
        time.sleep(8)
        shot=request('screenshot','--scale','4','-o','product.png')
        state=request('ax','status')
        require(state.get('bundle') in (STORE,SAFARI),'官方产品页面的前台应用发生变化')
        result=request('ax','find','--bundle',state['bundle'],'--label','原神')
        save(folder/'store-product.json',dict(url=url,bundle=state['bundle'],screenshot=shot.name,matches=result['count']))
        require(result['count']>0 and state['bundle']==STORE,'尚未在 App Store 确认原神页面')
    finally:
        request('ax','close')
        request('window-end','store-product')
