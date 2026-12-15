import argparse
import json
from pathlib import Path
import runpy

import numpy as np


HERE = Path(__file__).resolve().parent
SESSION = runpy.run_path(str(HERE / 'verify-session.py'))
LOAD, PROCESS, UI = (SESSION[key] for key in ('LOAD','PROCESS','UI'))
read, small, digest, require = (UI[key] for key in ('read','small','digest','require'))
FOLDER = UI['LOCAL'] / 'gfx-hil' / 'ui45-flow'
IMAGE = '223470952e3666648607d1542a0247dcb23c6a825ddee4358fdebbae42d41368'
LEDGER = 'eb0a244cebb14e220bc780ad2f28894d2d31b8c2b939871bd3533437f04517b1'
OUTPUT = HERE / 'display-results.json'


def rendering(folder, gestures):
    data = np.fromfile(small(folder / 'display.trace'), dtype=UI['RECORD']).view(np.recarray)
    results = {}
    for key, portrait in [('portrait', True), ('landscape', False)]:
        width, height = (1600,2560) if portrait else (2560,1600)
        inside = np.zeros(len(data), dtype=bool)
        for g in gestures:
            if g['name'].startswith('process') == portrait:
                inside |= (g['start_us'] <= data.t0) & (data.t0 <= g['end_us'])
        commands = data[inside & (data.type == 23)]
        passes = data[inside & (data.type == 7) & (data.a == width + (height << 16))]
        require(len(commands) and len(passes) and np.all(commands.cpu1 == 4) and
                np.all(passes.t2 > 0) and np.all(passes.t3 >= passes.t2), '合成命令或 GPU 计时不完整')
        costs = passes.t3 - passes.t2
        results[key] = dict(commands=len(commands), fullscreen_passes=len(passes),
                            pass_ratio=round(len(passes)/len(commands),4),
                            gpu_fullscreen_us_per_command=round(int(costs.sum())/len(commands),2),
                            median_draws=float(np.median(commands.tid2)),
                            median_scheduled_to_completion_us=float(np.median(commands.t3-commands.t2)))
    return results


def check(folder, tag, image, ledger, stop):
    gate = PROCESS['verify_gate'](tag, folder, image)
    pid = int(small(folder / 'pid.txt').read_text())
    rows, protocol = LOAD['receipts'](folder, pid, ledger)
    files = {r['file']:r for r in rows}
    marks = {key:files[name] for key,name in read(folder / 'scene.json').items()}
    require(rows[stop-1]['argv'][-1] == '停止并回看' and read(folder / rows[stop-1]['file'])['dispatched'],
            '停止录制回执不符')
    samples, recording = LOAD['recording'](folder,pid)
    serial = UI['serial_metrics'](folder)
    trace, display = UI['gpu_trace'](folder)
    require(not any(serial['gpu'][k] for k in ('faults','smmu_fault_samples','restarts','vm_failures')) and
            not serial['metal']['bad'] and not serial['swaps']['rejected'], '图形故障或拒绝提交')
    swipes = SESSION['swipes'](rows,samples,serial,trace,pid,12,stop,folder)
    process = SESSION['process_pages'](rows,marks,pid,folder)
    display.update(rendering(folder,swipes['gestures']))
    display['graphics'] = serial['gpu']
    report = SESSION['nodes'](marks['report'],folder)
    require(any(n['label']=='录制回看' for n in report) and
            any('SHA-256 校验通过' in n['label'] for n in report), '未进入校验成功的回看界面')
    hud_path = folder / marks['ranking-check']['file']
    status, payload = small(hud_path).read_text().split('\n',1)
    hud = json.loads(payload)['hud']
    ranked = hud['ranking']['rows']
    require(status=='exit=0' and hud['options']['mode']=='processes' and not hud['hidden'] and
            hud['stage']=='submitted' and hud['context_options']['ignoresHitTest'] and
            len({p['pid'] for p in ranked})==3 and all(p['name'] and p['resident']>0 and p['pct']>=0 for p in ranked) and
            ranked==sorted(ranked,key=lambda p:-p['pct']), '进程排行读数异常')
    return dict(gate=gate, recording=recording, process=process, ranking=dict(stage=hud['stage'],
                sorted_cpu_pct=[p['pct'] for p in ranked], ignores_hit_test=True), swipes=swipes,
                display=display, protocol=protocol,
                sha256={name:digest(folder/name) for name in ('boot.log','console.log','metrics.json','frames.jsonl','scene.json')})


def verify():
    result = check(FOLDER,'gfx-scene45',IMAGE,LEDGER,109)
    old = read(HERE / 'session-results.json')
    SESSION['UI']['gpu_trace'](SESSION['RUN'])
    result['ui43'] = rendering(SESSION['RUN'],old['swipes']['gestures'])
    controls = read(FOLDER / '128.json')['nodes']
    mode, = [n for n in controls if n['label']=='平均电流' and n['type']=='Button']
    interval, = [n for n in controls if n['type']=='Button' and 'com.bilibili.star，第 1 段' in n['label']]
    require(mode['selected'] and interval['visible'], '前台分组模式或游戏时段不符')
    result['replay'] = dict(main_flow_through=124, continuation='EDB2', current_selected=True,
        group_request=128, linked_screenshot=130, marker_screenshot=132,
        core_button_visible=any(n['label']=='核心分析' and n['visible'] for n in read(FOLDER / '138.json')['nodes']))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result = verify()
    data = SESSION['encoded'](result)
    if args.write:
        require(not OUTPUT.is_symlink(), '输出路径异常')
        OUTPUT.write_bytes(data)
    require(small(OUTPUT).read_bytes()==data, '复算与记录不符')
    print(result['display'])
    for name in ('portrait','landscape'):
        stats = result['swipes'][name]
        print(name,stats['over_12500_us'],stats['intervals'],stats['over_12500_pct'],stats['interval_us'])
