import argparse
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from evidence import HERE, ROOT, WORK, PACKAGE, encoded, fingerprint, read, require
import glyphs
import resources
import startup


RESULT = HERE / 'results.json'


def audit(legacy, target):
    node, = [item for item in read(ROOT / 'NEXT_DAG_PLAN.json')['nodes'] if item['id'] == 'UNITY-DATA']
    rules = node['metric_rules']
    require(set(rules) == {'cold_starts', 'glyphs', 'outline_match_pct', 'legacy_files', 'manifest_coverage_pct',
                           'missing_data', 'load_errors', 'missing_glyphs', 'gray_blocks'} and
            rules['load_errors'] == {'op': '==', 'value': 0, 'unit': 'count'}, '请核对更新后的验收规则')
    packages = resources.audit(legacy, target)
    trace = startup.audit(read(PACKAGE / 'package.json'))
    visual = glyphs.audit()
    require({s['run'] for s in trace['title_only']} == set(visual['title_captures']), '标题图运行目录不符')
    observed = dict.fromkeys(rules)
    observed.update(legacy_files=packages['legacy']['data_files'], cold_starts=trace['starts'],
                    load_errors=trace['master_errors'])
    require(observed['legacy_files'] == rules['legacy_files']['value'], '历史清单数量不符')
    verdict = 'FAIL' if observed['load_errors'] else 'INCOMPLETE'
    return dict(node=node['id'], verdict=verdict, rules=rules, criteria_sha256=fingerprint(node['done_means']),
                observed=observed, load_errors_lower_bound=True, consecutive_clean_starts_proven=False,
                packages=packages, startup=trace, screen_checks=visual)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--legacy-ipa', required=True, type=Path)
    parser.add_argument('--target-ipa', required=True, type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True)
    require(WORK.resolve() == WORK, '目录路径异常')
    result = audit(args.legacy_ipa.resolve(strict=True), args.target_ipa.resolve(strict=True))
    raw = encoded(result)
    if args.write:
        with NamedTemporaryFile(dir=WORK, delete=False) as temp:
            temp.write(raw)
        os.replace(temp.name, RESULT)
    require(not RESULT.is_symlink() and RESULT.read_bytes() == raw, '脱敏结果与复算内容不一致')
    print('UNITY-DATA', 'reproduced', fingerprint(result), result['verdict'])
    print('legacy', result['observed']['legacy_files'], 'target', result['packages']['target']['data_files'],
          'through_home', result['observed']['cold_starts'], 'load_errors_min', result['observed']['load_errors'])
    return 1 if result['verdict'] == 'FAIL' else 2


if __name__ == '__main__':
    sys.exit(main())
