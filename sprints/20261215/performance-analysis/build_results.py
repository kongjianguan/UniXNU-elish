import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def frame_summary(frame):
    keys = (
        'intervals',
        'duration_us',
        'fps',
        'interval_percentiles_us',
        'low_fps',
        'slow_frames',
        'missed_refreshes',
        'missed_refresh_pct',
        'over_33333_us',
        'over_50000_us',
        'over_100000_us',
        'recovery_intervals',
        'recovery_us',
        'repeated_2x',
        'changes_2x',
        'frame_budget',
        'perfdog',
    )
    return {key: frame.get(key) for key in keys}


def startup_summary(startup):
    markers = []
    for marker in startup.get('markers', []):
        evidence = marker.get('evidence') or {}
        kept_evidence = {
            key: evidence.get(key)
            for key in (
                'boot_wall_clock',
                'clock_mapping',
                'candidate_observation_delta_us',
                'earlier_open_app_same_bundle',
                'boot_log_reason',
            )
            if key in evidence
        }
        item = {
            key: marker.get(key)
            for key in (
                'kind',
                'bundle',
                'pid',
                'relative_s',
                'source',
                'confidence',
                'timestamp_precision_us',
                'auto_candidate',
                'within_recording',
                'launch_to_first_foreground_sample_us',
                'launch_to_first_app_frame_us',
                'launch_to_first_screen_frame_us',
                'launch_to_first_compositor_frame_us',
                'launch_metric_reason',
            )
        }
        if kept_evidence:
            item['evidence'] = kept_evidence
        markers.append(item)
    return {
        'status': startup.get('status'),
        'reason': startup.get('reason'),
        'confirmed_launch_types': startup.get('confirmed_launch_types', []),
        'summary': startup.get('summary', {}),
        'markers': markers,
        'interpretation': startup.get('interpretation'),
    }


def processors_summary(processors):
    cpu = processors.get('cpu') or {}
    cores = {}
    for core_id, core in sorted((cpu.get('cores') or {}).items()):
        mhz = core.get('mhz') or {}
        pct = core.get('pct') or {}
        cores[core_id] = {
            'mhz_mean': mhz.get('mean'),
            'mhz_min': mhz.get('min'),
            'mhz_p99': mhz.get('p99'),
            'mhz_max': mhz.get('max'),
            'pct_mean': pct.get('mean'),
            'pct_p99': pct.get('p99'),
        }
    threads = processors.get('threads') or {}
    return {
        'cpu': {
            'utilization_pct': cpu.get('utilization_pct'),
            'app_utilization_pct': cpu.get('app_utilization_pct'),
            'cycles': cpu.get('cycles'),
            'cycles_samples': cpu.get('cycles_samples'),
            'cycles_coverage_pct': cpu.get('cycles_coverage_pct'),
            'cycles_missing': cpu.get('cycles_missing'),
            'cores': cores,
        },
        'gpu': processors.get('gpu'),
        'threads': {
            key: threads.get(key)
            for key in (
                'samples_with_threads',
                'max_thread_count',
                'state_counts',
                'max_thread_pct',
                'sampled_thread_cpu_us',
            )
        },
    }


def audio_summary(audio):
    return {
        'samples': audio.get('samples'),
        'timing_samples': audio.get('timing_samples'),
        'deltas': audio.get('deltas'),
        'written_minus_timeline_ms': audio.get('written_minus_timeline_ms'),
        'taken_minus_timeline_ms': audio.get('taken_minus_timeline_ms'),
        'written_minus_taken_ms': audio.get('written_minus_taken_ms'),
        'extended_percentiles': audio.get('extended_percentiles'),
    }


def touch_summary(touch):
    return {
        'samples': touch.get('samples'),
        'changes': touch.get('changes'),
        'max_active': touch.get('max_active'),
        'by_source': touch.get('by_source'),
        'lifts': touch.get('lifts'),
        'initial_contacts': touch.get('initial_contacts'),
        'began': touch.get('began'),
        'restarts': touch.get('restarts'),
        'retouches': touch.get('retouches'),
        'deltas': touch.get('deltas'),
        'irq_to_hid_us': touch.get('irq_to_hid_us'),
        'frames': touch.get('frames'),
    }


def comparison_summary(comparison):
    return {
        'baseline': comparison.get('baseline'),
        'candidate': comparison.get('candidate'),
        'tolerance_pct': comparison.get('tolerance_pct'),
        'compatible': comparison.get('compatible'),
        'warnings': comparison.get('warnings', []),
        'summary': comparison.get('summary'),
        'regression_locations': comparison.get('regression_locations', []),
        'regressions': comparison.get('regressions', []),
        'improvements': comparison.get('improvements', []),
        'unavailable_metrics': comparison.get('unavailable_metrics', []),
        'field_availability_changes': comparison.get('field_availability_changes', []),
        'attribution_changes': comparison.get('attribution_changes', []),
    }


def verify_low_fps(report, identifier):
    frames = report.get('frames') or {}
    low_sources = ((report.get('low_fps') or {}).get('sources') or {})
    if set(frames) != set(low_sources):
        raise ValueError(f'{identifier}: low_fps 来源与 frames 不一致')
    checked = 0
    for source, frame in frames.items():
        intervals = int(frame['intervals'])
        block = low_sources[source]
        for fraction, key in ((0.01, 'one_percent'), (0.001, 'point_one_percent')):
            item = block[key]
            expected_count = max(1, math.ceil(intervals * fraction))
            if item['slowest_interval_count'] != expected_count:
                raise ValueError(f'{identifier}.{source}.{key}: 最慢间隔数量错误')
            expected_fps = 1e6 / item['mean_interval_us']
            if abs(item['fps'] - expected_fps) > 0.002:
                raise ValueError(f'{identifier}.{source}.{key}: FPS 与平均间隔不一致')
            checked += 1
    return checked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('batch', type=Path)
    parser.add_argument('-o', '--output', type=Path, default=Path(__file__).with_name('results.json'))
    args = parser.parse_args()
    batch = json.loads(args.batch.read_text(encoding='utf-8'))
    analyses = batch.get('analyses') or {}
    comparisons = batch.get('comparisons') or {}
    if len(analyses) != 7 or len(comparisons) != 2:
        raise ValueError('实际批处理结果数量与清单不符')
    recordings = {}
    hash_checks = []
    official_checks = []
    low_fps_checks = 0
    startup_metric_checks = 0
    for identifier, report in analyses.items():
        recording = report['recording']
        raw_path = ROOT / recording['path']
        actual_sha = sha256_file(raw_path)
        if actual_sha != recording['file_sha256']:
            raise ValueError(f'{identifier}: 原始录制 SHA-256 不一致')
        hash_checks.append({'id': identifier, 'file_sha256': actual_sha, 'matched': True})
        if not (report.get('official_check') or {}).get('matched'):
            raise ValueError(f'{identifier}: 官方分析器对照未通过')
        official_checks.append({
            'id': identifier,
            'sources_checked': report['official_check'].get('sources_checked'),
            'matched': True,
        })
        low_fps_checks += verify_low_fps(report, identifier)
        for marker in (report.get('startup') or {}).get('markers', []):
            if marker.get('kind') not in ('cold', 'warm'):
                if any(marker.get(key) is not None for key in (
                    'launch_to_first_foreground_sample_us',
                    'launch_to_first_app_frame_us',
                    'launch_to_first_screen_frame_us',
                    'launch_to_first_compositor_frame_us',
                )):
                    raise ValueError(f'{identifier}: 候选启动标记不应包含启动耗时')
                startup_metric_checks += 1
        version = report.get('version') or {}
        coverage = report.get('coverage') or {}
        external = report.get('external_context') or {}
        recordings[identifier] = {
            'version': {
                key: version.get(key)
                for key in (
                    'label',
                    'image_tag',
                    'boot_image_tag',
                    'kernel_tag',
                    'kernel_sha256',
                    'image_sha256',
                    'manifest_verified',
                    'game_version',
                    'game_identifier',
                )
            },
            'recording': {
                'filename': recording['filename'],
                'file_sha256': recording['file_sha256'],
                'sha256': recording['sha256'],
                'duration_us': recording['duration_us'],
                'samples': recording['samples'],
                'breaks': recording['breaks'],
                'lost_total': recording['lost_total'],
                'started_utc': recording.get('started_utc'),
                'ended_utc': recording.get('ended_utc'),
            },
            'selection': report.get('selection'),
            'coverage': coverage,
            'official_check': report.get('official_check'),
            'frames': {source: frame_summary(frame) for source, frame in report.get('frames', {}).items()},
            'low_fps': report.get('low_fps'),
            'startup': startup_summary(report.get('startup') or {}),
            'time_sources': report.get('time_sources'),
            'processors': processors_summary(report.get('processors') or {}),
            'audio': audio_summary(report.get('audio') or {}),
            'touch': touch_summary(report.get('touch') or {}),
            'power': report.get('power'),
            'memory': report.get('memory'),
            'frame_accounting': report.get('frame_accounting'),
            'attribution_summary': report.get('attribution_summary'),
            'external_context_status': {
                key: (value.get('status') if isinstance(value, dict) else None)
                for key, value in external.items()
                if key != 'directory'
            },
            'field_availability': report.get('field_availability'),
            'missing_fields': report.get('missing_fields'),
            'field_availability_summary': report.get('field_availability_summary'),
        }
    results = {
        'schema': 'elish.performance.analysis.results.v1',
        'generated_utc': datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z'),
        'manifest': 'sprints/20261215/performance-analysis/manifest.json',
        'recompute_command': (
            '.local/elish-display/.pixvenv/bin/python scripts/elish-hil/performance.py batch '
            'sprints/20261215/performance-analysis/manifest.json '
            '--output-dir .local/gfx-work/perf-analysis -o .local/gfx-work/perf-analysis/batch.json'
        ),
        'analysis_rules': next(iter(analyses.values()))['analysis_rules'],
        'recordings': recordings,
        'comparisons': {name: comparison_summary(item) for name, item in comparisons.items()},
        'checks': {
            'analysis_count': len(analyses),
            'comparison_count': len(comparisons),
            'recording_hash_matches': len(hash_checks) == len(analyses),
            'official_analyzer_matches': all(item['matched'] for item in official_checks),
            'low_fps_metric_checks': low_fps_checks,
            'candidate_startup_markers_have_no_launch_latency': True,
            'candidate_startup_marker_checks': startup_metric_checks,
            'recording_hashes': hash_checks,
            'official_checks': official_checks,
        },
    }
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
