import argparse
import hashlib
import json
from pathlib import Path
import re


HZ = 19200000
LEAD_SECONDS = 60
WINDOW_SECONDS = 310
LABELS = ['[ci-start]'] + ['[ci-cpu]', '[ci-set]', '[ci-irq]'] * 8 + ['[ci-p99]'] * 2 + ['[ci-end]']
PROBE_LINE = re.compile(r'\[ci-(start|cpu|set|irq|p99|end)\]')


def check(condition, message):
    if not condition:
        raise ValueError(message)


def quantile(row, limit):
    n, bucket = row['n'], row['bucket']
    check(0 <= bucket <= limit + 1 and row['over'] <= n, '分桶或超限次数异常')
    if not n:
        check(not any(row.values()), '空分布计数异常')
        return dict(samples=0, rank=None, p99_upper_us=None, above_limit=0, limit_us=limit, within_limit=None)
    rank = (99 * n + 99) // 100
    check(row['below'] < rank <= row['through'] <= n, 'P99 累计计数不符')
    check((bucket <= limit) == (n - row['over'] >= rank), '超限样本与 P99 不符')
    if bucket > limit:
        check(row['below'] == n - row['over'] and row['through'] == n, '超限桶计数异常')
        return dict(samples=n, rank=rank, p99_upper_us=None, above_limit=row['over'], limit_us=limit, within_limit=False)
    check(row['through'] <= n - row['over'], '累计样本包含超限桶')
    return dict(samples=n, rank=rank, p99_upper_us=bucket, above_limit=row['over'], limit_us=limit, within_limit=True)


def parse(path):
    path = Path(path)
    digest = hashlib.sha256()
    size = 0
    rows = []
    with path.open('rb') as stream:
        for line in stream:
            digest.update(line)
            size += len(line)
            if b'[ci-' not in line:
                continue
            text = line.decode('ascii', 'strict').strip()
            check(bool(PROBE_LINE.search(text)), '出现错误或不完整探针记录')
            label, *fields = text.split()
            check(bool(PROBE_LINE.fullmatch(label)), '出现错误或不完整探针记录')
            values = {}
            for field in fields:
                check('=' in field, '探针字段缺少等号')
                name, value = field.split('=', 1)
                check(name not in values, '探针字段重复')
                if name == 'source':
                    check(value in ('interactive', 'ppi27'), '未知延迟来源')
                    values[name] = value
                else:
                    check(bool(re.fullmatch(r'[0-9]+', value)), '探针计数字段异常')
                    values[name] = int(value)
            rows.append((label, values))
    return digest.hexdigest(), size, rows


def measure(path):
    sha256, size, rows = parse(path)
    check(bool(rows), '缺少 PPI 27 采集记录')
    check([label for label, _ in rows] == LABELS, '要求单次启动的完整 28 行探针记录')
    first, last = rows[0][1], rows[-1][1]
    check(first['hz'] == HZ and first['end'] - first['begin'] == WINDOW_SECONDS * HZ,
          '窗口长度或计数器频率异常')
    check(first['mach'] > 0 and last['mach'] >= first['mach'], 'Mach 时钟倒退')
    check(first['bracket'] > 0 and last['bracket'] > 0, '时钟读数边界缺失')
    check(last['invalid_cpu'] == 0, '采集入口遇到非法 CPU 编号')
    check(last['counter'] >= first['end'] + HZ, '汇总发生在窗口排空期之前')
    check(first['begin'] == last['begin'] and first['end'] == last['end'], '起止窗口不一致')
    cores = []
    for index in range(8):
        cpu, timer, irq = [row for label, row in rows[1 + index * 3:4 + index * 3]]
        check(set(cpu) == {'cpu', 'dispatch', 'from_idle', 'returned', 'backwards'}, '逐核调度字段异常')
        check(set(timer) == {'cpu', 'programmed', 'cancelled', 'overdue', 'uncertain', 'alternate', 'pending'},
              '逐核定时器字段异常')
        check(set(irq) == {'cpu', 'entered', 'matched', 'unmatched', 'invalid', 'tail', 'peak_ticks'},
              '逐核中断字段异常')
        check(cpu['cpu'] == timer['cpu'] == irq['cpu'] == index and timer['pending'] <= 1, '逐核记录不完整')
        check(cpu['from_idle'] <= cpu['dispatch'], '逐核空闲切换数大于调度数')
        check(irq['tail'] <= irq['matched'], '尾段样本数大于匹配数')
        check(irq['entered'] == irq['matched'] + irq['unmatched'] + irq['invalid'], '入口计数不符')
        check(timer['programmed'] == irq['matched'] + timer['cancelled'] + timer['overdue'] +
              timer['uncertain'] + timer['pending'], '定时器编程计数不符')
        complete = (irq['matched'] > 0 and not (irq['unmatched'] or irq['invalid'] or timer['overdue'] or
                    timer['uncertain'] or timer['pending'] or timer['alternate']))
        cores.append(dict(cpu=index, dispatch=cpu['dispatch'], from_idle=cpu['from_idle'],
                          idle_returns=cpu['returned'], dispatch_clock_backwards=cpu['backwards'],
                          timer=dict(programmed=timer['programmed'], cancelled=timer['cancelled'],
                                     overdue=timer['overdue'], uncertain=timer['uncertain'],
                                     alternate=timer['alternate'], pending=timer['pending']),
                          irq=dict(entered=irq['entered'], matched=irq['matched'], unmatched=irq['unmatched'],
                                   invalid=irq['invalid'], tail=irq['tail'], peak_ticks=irq['peak_ticks']),
                          accounted=complete))
    distributions = {}
    for row, name, limit in (
        (rows[-3][1], 'interactive', 5000),
        (rows[-2][1], 'ppi27', 2000),
    ):
        check(set(row) == {'source', 'n', 'bucket', 'below', 'through', 'over'}, 'P99 字段异常')
        check(row.pop('source') == name, '延迟来源顺序异常')
        distributions[name] = quantile(row, limit)
    check(distributions['ppi27']['samples'] == sum(core['irq']['matched'] for core in cores),
          '入口样本和 PPI 27 分布不符')

    arm_counter = first['begin'] - LEAD_SECONDS * HZ
    end_counter = last['counter']
    mach_elapsed = last['mach'] - first['mach']
    counter_elapsed = end_counter - arm_counter
    clock_delta = mach_elapsed - counter_elapsed
    uncertainty = (first['bracket'] + 1) // 2 + (last['bracket'] + 1) // 2
    clock_reversals = sum(core['dispatch_clock_backwards'] for core in cores)
    cores_with_work = sum(core['dispatch'] > 0 for core in cores)
    cores_with_idle_exit = sum(core['from_idle'] > 0 and core['idle_returns'] > 0 for core in cores)
    active_cores = sum(core['dispatch'] > 0 and core['from_idle'] > 0 and core['idle_returns'] > 0 for core in cores)

    checks = {
        'window_seconds': dict(op='>=', value=300, observed=WINDOW_SECONDS,
                               passes=300 <= WINDOW_SECONDS <= 600),
        'active_cores': dict(op='==', value=8, observed=active_cores, passes=active_cores == 8),
        'scheduler_p99_us': dict(
            op='<=', value=5000, observed=distributions['interactive']['p99_upper_us'],
            passes=None if distributions['interactive']['within_limit'] is None
            else distributions['interactive']['within_limit']),
        'irq_p99_us': dict(
            op='<=', value=2000, observed=distributions['ppi27']['p99_upper_us'],
            passes=None if distributions['ppi27']['within_limit'] is None
            else distributions['ppi27']['within_limit']),
        'clock_reversals': dict(op='==', value=0, observed=clock_reversals, passes=clock_reversals == 0),
        'clock_mapping_consistent': dict(
            op='<=', value=uncertainty, observed=abs(clock_delta),
            passes=abs(clock_delta) <= uncertainty),
        'timer_programs_accounted': dict(
            op='==', value=True, observed=all(core['accounted'] for core in cores),
            passes=all(core['accounted'] for core in cores)),
        'lost_interrupts': dict(op='==', value=0, observed=None, passes=None,
                                reason='比较器记录不能独立证明硬件产生的定时器中断总数'),
    }
    probe_values = [row['passes'] for name, row in checks.items() if name != 'lost_interrupts']
    if any(value is False for value in probe_values):
        probe_verdict = 'FAIL'
    elif any(value is None for value in probe_values):
        probe_verdict = 'BLOCK'
    else:
        probe_verdict = 'PASS'
    formal_checks = [row['passes'] for row in checks.values()]
    if any(value is False for value in formal_checks):
        verdict = 'BLOCK'
    elif all(value is True for value in formal_checks):
        verdict = 'PASS'
    else:
        verdict = 'BLOCK'
    return dict(
        schema='elish.cpu-irq.measure.v1',
        source=dict(sha256=sha256, bytes=size),
        window=dict(hz=HZ, lead_seconds=LEAD_SECONDS, collection_seconds=WINDOW_SECONDS,
                    begin_ticks=first['begin'], end_ticks=first['end'], arm_counter_mid_ticks=arm_counter,
                    end_counter_mid_ticks=end_counter, arm_mach_ticks=first['mach'], end_mach_ticks=last['mach'],
                    read_uncertainty_ticks=uncertainty, mach_minus_counter_change_ticks=clock_delta),
        cores=cores,
        distributions=distributions,
        coverage=dict(
            probe_records=len(rows), timer_programs_accounted=all(core['accounted'] for core in cores),
            cores_with_work=cores_with_work, cores_with_idle_exit=cores_with_idle_exit,
            active_cores=active_cores, source_interrupt_count=False, lost_interrupts=None),
        checks=checks,
        metrics=dict(window_seconds=float(WINDOW_SECONDS), active_cores=active_cores,
                     scheduler_p99_us=distributions['interactive']['p99_upper_us'],
                     irq_p99_us=distributions['ppi27']['p99_upper_us'],
                     clock_reversals=clock_reversals, lost_interrupts=None),
        verdict=verdict,
        probe_verdict=probe_verdict,
        gaps=['lost_interrupts 缺独立源端计数', '服务存活与图形服务恢复由既有实测证据单独复核'],
    )


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('console', type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.console), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
