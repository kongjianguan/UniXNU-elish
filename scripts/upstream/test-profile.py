import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

import watch


PROJECT = 'example/renderer'
BASE = 'a' * 40
HEAD = 'b' * 40


def snapshot(oid):
    return {PROJECT: dict(branches={'main': dict(oid=oid), 'mirror': dict(oid=oid)})}


def page(commits, total, behind=0):
    return dict(base_commit=dict(sha=BASE), merge_base_commit=dict(sha=BASE if not behind else HEAD),
                ahead_by=total, behind_by=behind, total_commits=total, commits=[dict(sha=sha) for sha in commits])


def connection(nodes, total=None, cursor=None):
    return dict(nodes=nodes, totalCount=len(nodes) if total is None else total,
                pageInfo=dict(hasNextPage=cursor is not None, endCursor=cursor))


def repository():
    return dict(nameWithOwner=PROJECT, refs=connection([dict(name='main', target=dict(oid=HEAD))]),
                pullRequests=connection([dict(number=7, headRefOid=HEAD)]), issues=connection([dict(number=8)]),
                forks=connection([dict(nameWithOwner='example/fork')]))


class RepositoryTests(unittest.TestCase):
    def test_incomplete_connections_are_retryable(self):
        for field in ('refs', 'pullRequests', 'issues', 'forks'):
            for broken in ({}, connection([], total=1), connection([None]), connection([], total=False)):
                with self.subTest(field=field, broken=broken):
                    item = repository()
                    item[field] = broken
                    with patch.object(watch, 'graphql_run', return_value={'data': {'r0': item}}):
                        projects, missing, failed, _ = watch.graphql_repos([PROJECT])
                    self.assertFalse(projects or missing)
                    self.assertIn(PROJECT, failed)

    def test_branch_pages(self):
        item = repository()
        first = [dict(name=f'topic-{index}', target=dict(oid=HEAD)) for index in range(100)]
        item['refs'] = connection(first, total=101, cursor='first')
        last = dict(name='main', target=dict(oid=BASE))
        with patch.object(watch, 'branch_page', return_value=connection([last], total=101)):
            self.assertEqual(len(watch.parse_repository(item)['branches']), 101)
        for bad in (connection(first[:1], total=101), connection([last], total=102),
                    connection([], total=101), connection([last], total=101, cursor='first')):
            with self.subTest(bad=bad), patch.object(watch, 'branch_page', side_effect=[bad]) as request:
                with self.assertRaises(ValueError):
                    watch.parse_repository(item)
                request.assert_called_once()

    def test_cursor_cycle(self):
        item = repository()
        with patch.object(watch, 'LIMIT', 1):
            item['refs'] = connection([dict(name='first', target=dict(oid=HEAD))], 3, 'same')
            second = connection([dict(name='second', target=dict(oid=BASE))], 3, 'same')
            with patch.object(watch, 'branch_page', side_effect=[second]) as request:
                with self.assertRaisesRegex(ValueError, '游标'):
                    watch.parse_repository(item)
                request.assert_called_once()

    def test_rest_fallback_checks_distinct_totals(self):
        item = repository()
        rows = [dict(number=index + 1) for index in range(101)]
        item['issues'] = connection(rows[:100], total=101, cursor='more')
        with patch.object(watch, 'rest_pages', return_value=rows + [dict(number=200, pull_request={'url': 'pr'})]):
            self.assertEqual(len(watch.parse_repository(item)['issues']), 101)
        with patch.object(watch, 'rest_pages', return_value=rows[:-1] + rows[:1]):
            with self.assertRaises(ValueError):
                watch.parse_repository(item)

    def test_forks_and_pull_rest_fields(self):
        item = repository()
        item['forks'] = connection(item['forks']['nodes'], 2, 'more')
        item['pullRequests'] = connection(item['pullRequests']['nodes'], 2, 'more')
        pulls = [dict(number=number, title='test', head=dict(sha=HEAD), base=dict(ref='dev'), draft=True)
                 for number in (7, 9)]
        forks = [dict(full_name='example/fork'), dict(full_name='other/renderer')]
        with patch.object(watch, 'LIMIT', 1), patch.object(watch, 'rest_pages', side_effect=[pulls, forks]):
            project = watch.parse_repository(item)
        self.assertEqual(watch.pull_signature(project['pulls']['9']), (9, 'test', HEAD, 'dev', True))
        self.assertEqual(project['forks'], ['example/fork', 'other/renderer'])

    def test_discovery_does_not_accept_changing_totals(self):
        pages = [dict(total_count=101, items=[]), dict(total_count=102, items=[])]
        with patch.object(watch, 'search_page', side_effect=pages):
            with self.assertRaisesRegex(RuntimeError, '总数变化'):
                watch.search_window('example', '2026-01-01', '2026-01-02', [])

    def test_organization_partial_preserves_known_projects(self):
        config = dict(repositories=[], organizations=['example'], search_terms=[], search_filter='renderer')
        errors = {}
        with patch.object(watch, 'rest_pages', return_value=[dict(full_name='example/new'), {}]):
            found, _ = watch.discover(config, dict(repositories=snapshot(BASE)), errors)
        self.assertEqual(found, {PROJECT})
        self.assertIn('discovery/orgs/example', errors)

    def test_missing_repo_retried_from_unavailable(self):
        item = repository()
        item['forks'] = connection([])
        missing = dict(data={'r0': None}, errors=[dict(type='NOT_FOUND', path=['r0'])])
        with patch.object(watch, 'graphql_run', side_effect=[missing, dict(data={'r0': item})]):
            projects, unavailable, failed = watch.repositories({PROJECT}, {}, {})
            self.assertFalse(projects or failed)
            self.assertIn(PROJECT, unavailable)
            projects, unavailable, failed = watch.repositories(set(), dict(unavailable=unavailable), {})
            self.assertFalse(unavailable or failed)
            self.assertEqual(projects[PROJECT]['branches']['main']['oid'], HEAD)

    def test_mesa_duplicate_page_vs_overlapping_paths(self):
        commit = dict(id=HEAD, title='test', committed_date='2026-12-17T00:00:00Z')
        with patch.object(watch, 'LIMIT', 1), patch.object(watch, 'gitlab', side_effect=[{'id': HEAD}, [commit], [commit]]):
            with self.assertRaisesRegex(ValueError, '分页重复'):
                watch.mesa('2026-12-16T00:00:00Z')
        with patch.object(watch, 'gitlab', side_effect=[{'id': HEAD}, [commit], [commit], [], [], [], [], []]):
            project = watch.mesa('2026-12-16T00:00:00Z')
        self.assertEqual(project['commits'][HEAD]['paths'], ['src/freedreno', 'src/compiler/nir'])

    def test_truncated_snapshot_does_not_emit_removals(self):
        item = repository()
        item['forks'] = connection([])
        prior = dict(repositories={PROJECT: watch.parse_repository(item)}, checked='2026-12-17T00:00:00+00:00')
        broken = dict(item, refs=connection([], total=1))
        saved = {}
        changes = []

        def save(path, data):
            saved[path.name] = json.loads(json.dumps(data))
            if path.name.endswith('.changes.json'):
                changes.append(data['changes'])

        def response(query):
            self.assertIn('totalCount', query)
            return {'data': {'r0': broken if 'latest.json' not in saved else item}}

        with patch.object(watch, 'save', side_effect=save), patch.object(watch, 'prior_state', side_effect=lambda: saved.get('latest.json', prior)), \
                patch.object(watch, 'discover', return_value=({PROJECT}, {})), patch.object(watch, 'dependencies', return_value={}), \
                patch.object(watch, 'build_sources', return_value={}), patch.object(watch, 'mesa', return_value={}), \
                patch.object(watch, 'graphql_run', side_effect=response), patch('builtins.print'):
            self.assertEqual(watch.inspect(), 1)
            first = saved['latest.json']
            self.assertEqual(first['repositories'][PROJECT], prior['repositories'][PROJECT])
            self.assertEqual(first['status'][PROJECT]['last_success'], prior['checked'])
            self.assertEqual(watch.inspect(), 0)
            self.assertEqual(saved['latest.json']['status'][PROJECT]['state'], 'ok')
        self.assertEqual([row['action'] for batch in changes for row in batch if row['project'] == PROJECT],
                         ['error', 'recovered'])


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.pending = []
        self.complete = []
        self.warnings = {}

    def compare(self, before, status=None):
        self.warnings.clear()
        changes = watch.difference(snapshot(before), {}, snapshot(HEAD), status or {}, [], self.warnings,
                                   pending=self.pending, comparisons=self.complete)
        self.pending = json.loads(json.dumps(self.pending))
        return [row['key'] for row in changes if row['kind'] == 'commit']

    def test_resume_without_another_push(self):
        first = [f'{index:040x}' for index in range(100)]
        middle = 'd' * 40
        with patch.object(watch, 'json_run', side_effect=[page(first, 102), RuntimeError('timeout')]) as request:
            self.assertEqual(self.compare(BASE), first + [HEAD])
            self.assertEqual(request.call_count, 2)
        self.assertEqual(self.pending[0]['page'], 2)
        self.assertTrue(self.warnings)
        with patch.object(watch, 'json_run', return_value=page([middle, HEAD], 102)) as request:
            self.assertEqual(self.compare(HEAD, {PROJECT: dict(state='missing')}), [])
            request.assert_not_called()
            self.assertEqual(self.compare(HEAD), [middle])
            self.assertTrue(request.call_args.args[0][-1].endswith('page=2'))
            self.assertEqual(self.compare(HEAD), [])
            request.assert_called_once()
        self.assertFalse(self.pending or self.warnings)
        self.assertEqual(self.complete[0]['relation'], dict(merge_base=BASE, ahead=102, behind=0))

    def test_retry_truncated_page_and_reject_changed_counts(self):
        first, second = '1' * 40, '2' * 40
        with patch.object(watch, 'json_run', side_effect=[page([first, first], 3), page([HEAD], 1),
                                                        page([first, second, HEAD], 3)]):
            self.assertEqual(self.compare(BASE), [first, HEAD])
            self.assertEqual(self.pending[0]['page'], 1)
            self.assertEqual(self.compare(HEAD), [])
            self.assertTrue(self.warnings)
            self.assertEqual(self.compare(HEAD), [second])
            self.assertFalse(self.pending)

    def test_rewind_has_no_new_commit(self):
        with patch.object(watch, 'json_run', return_value=page([], 0, 5)) as request:
            self.assertEqual(self.compare(BASE), [])
            request.assert_called_once()
        self.assertFalse(self.pending or self.warnings)
        self.assertEqual(self.complete[0]['relation'], dict(merge_base=HEAD, ahead=0, behind=5))

    def test_ten_page_budget_resumes(self):
        pages = [page([f'{index:040x}' for index in range(start, start + 100)], 1001) for start in range(0, 1000, 100)]
        with patch.object(watch, 'json_run', side_effect=[*pages, page([HEAD], 1001)]):
            self.assertEqual(len(self.compare(BASE)), 1001)
            self.assertEqual(self.pending[0]['page'], 11)
            self.assertEqual(self.compare(HEAD), [])
        self.assertFalse(self.pending)
        self.assertEqual(len(self.complete), 1)

    def test_bad_base_then_recovery(self):
        invalid = page([HEAD], 1)
        invalid['base_commit']['sha'] = HEAD
        with patch.object(watch, 'json_run', side_effect=[invalid, page([HEAD], 1)]):
            self.assertEqual(self.compare(BASE), [HEAD])
            self.assertTrue(self.pending and self.warnings)
            self.assertEqual(self.compare(HEAD), [])
            self.assertFalse(self.pending or self.warnings)

    def test_incomplete_head_is_not_accepted(self):
        with patch.object(watch, 'json_run', side_effect=[page(['e' * 40], 1), page([HEAD], 1)]):
            self.assertEqual(self.compare(BASE), [HEAD])
            self.assertIn('缺少目标提交', next(iter(self.warnings.values())))
            self.assertFalse(self.complete)
            self.assertEqual(self.compare(HEAD), [])
            self.assertFalse(self.pending)

    def test_truncation_requires_verified_nonoverlapping_segments(self):
        pivot = 'd' * 40
        cut = dict(page([pivot, HEAD], 2), ahead_by=3)
        left = page([pivot], 1)
        right = page(['e' * 40, HEAD], 2)
        right.update(base_commit=dict(sha=pivot), merge_base_commit=dict(sha=pivot))
        for mismatch in (dict(right, merge_base_commit=dict(sha=BASE)), dict(right, ahead_by=4)):
            with patch.object(watch, 'json_run', side_effect=[cut, cut, left, mismatch]):
                self.assertEqual(self.compare(BASE), [HEAD])
                self.assertEqual(len(self.pending), 1)
                self.assertIn('分段', next(iter(self.warnings.values())))
                self.pending.clear()
        with patch.object(watch, 'json_run', side_effect=[cut, cut, left, right, left, right]):
            self.assertEqual(self.compare(BASE), [HEAD])
            self.assertEqual([(job['before'], job['after']) for job in self.pending], [(BASE, pivot), (pivot, HEAD)])
            self.assertEqual(self.compare(HEAD), [pivot, 'e' * 40])
            self.assertEqual(sum(job['relation']['ahead'] for job in self.complete), 3)
            self.assertFalse(self.pending or self.warnings)

    def test_snapshot_round_trip(self):
        prior = dict(repositories=snapshot(BASE), checked='2026-12-17T00:00:00+00:00')
        saved = {}

        def save(path, data):
            saved[path.name] = json.loads(json.dumps(data))

        with patch.object(watch, 'save', side_effect=save), patch.object(watch, 'prior_state', side_effect=lambda: saved.get('latest.json', prior)), \
                patch.object(watch, 'discover', return_value=({PROJECT}, {})), patch.object(watch, 'dependencies', return_value={}), \
                patch.object(watch, 'build_sources', return_value={}), \
                patch.object(watch, 'repositories', return_value=(snapshot(HEAD), {}, {})), patch.object(watch, 'mesa', return_value={}), \
                patch.object(watch, 'json_run', side_effect=[RuntimeError('timeout'), page(['e' * 40, HEAD], 2)]), patch('builtins.print'):
            self.assertEqual(watch.inspect(), 1)
            self.assertEqual(len(saved['latest.json']['pending_comparisons']), 1)
            self.assertEqual(watch.inspect(), 0)
            self.assertEqual(saved['latest.json']['pending_comparisons'], [])
            changes = [row for key, row in saved.items() if key.endswith('.changes.json')][-1]
            self.assertEqual([item['key'] for item in changes['changes']], ['e' * 40])
            self.assertEqual(changes['comparisons'][0]['relation']['ahead'], 2)

    def test_patch_inventory_distinguishes_historical_drift(self):
        files = {'one.patch': 'original', 'two.patch': 'new', 'copy.patch': 'new', 'input.h': 'new'}
        patches = [dict(path=name, sha256='original', targets=['source']) for name in ('one.patch', 'two.patch', 'lost.patch')]
        sources = dict(mesa=dict(patches=patches))
        result = watch.patch_inventory(files, sources)
        self.assertEqual((result['files'], result['matched']), (3, 1))
        self.assertEqual(result['duplicates'], {'new': ['copy.patch', 'two.patch']})
        self.assertEqual([(row['state'], row['current']) for row in result['drift']], [('modified', 'new'), ('missing', None)])
        self.assertEqual(patches[1]['sha256'], 'original')
        self.assertEqual(watch.normalize_prior(dict(errors={'dependency:src/lost.patch': 'missing'}))['status'], {})

    def test_missing_patch_recovers_without_repository_lookup(self):
        saved = {}
        path = 'src/lost.patch'
        sources = dict(mesa=dict(project='mesa/mesa', patches=[dict(path=path, sha256='old', targets=[])]))

        def save(file, data):
            saved[file.name] = json.loads(json.dumps(data))

        with patch.object(watch, 'save', side_effect=save), patch.object(watch, 'prior_state', side_effect=lambda: watch.normalize_prior(saved.get('latest.json'))), \
                patch.object(watch, 'discover', return_value=(set(), {})), patch.object(watch, 'dependencies', side_effect=[{}, {path: 'old'}]), \
                patch.object(watch, 'build_sources', return_value=sources), patch.object(watch, 'mesa', return_value={}), \
                patch.object(watch, 'graphql_run') as graphql, patch('builtins.print'):
            self.assertEqual(watch.inspect(), 1)
            self.assertIn('dependency:' + path, saved['latest.json']['errors'])
            self.assertEqual(watch.inspect(), 0)
            self.assertFalse(saved['latest.json']['patch_inventory']['drift'])
            graphql.assert_not_called()

    def test_local_only_never_advances_daily_state(self):
        with patch.object(watch, 'inspect') as inspect, patch.object(watch, 'save') as save, \
                patch.object(watch, 'dependencies', return_value={}), patch.object(watch, 'build_sources', return_value={}), \
                patch('sys.argv', ['watch.py', '--local-only']), patch('builtins.print'):
            self.assertEqual(watch.main(), 0)
            inspect.assert_not_called()
            save.assert_not_called()

    def test_tracked_inputs_and_refs(self):
        files = watch.dependencies()
        sources = watch.build_sources()
        for row in sources.values():
            for entry in row['patches']:
                self.assertIn(entry['path'], files)
        self.assertIn('.local/elish-display/sprint-20261130/hil-run8/metal-input/include/vulkan/vulkan_core.h', files)
        self.assertIn('drivers/AdrenoMetal/bridge/NativeCanvas.h', files)
        self.assertNotIn('.local/elish-display/debug-token.txt', files)
        self.assertEqual(watch.dependency_difference(files, files, [], sources), [])
        for name, expected in [('metal-render-tablecell.patch', 'adrenometal'), ('remote_rust.py', 'translator'),
                               ('turnip-draw-times.patch', 'mesa')]:
            path = 'drivers/AdrenoMetal/bridge/' + name
            change, = watch.dependency_difference(files, {**files, path: 'changed'}, [], sources)
            self.assertEqual(change['fix_refs'], [expected])


@unittest.skipUnless((watch.ROOT / '.local/elish-display/mac-gpu-addon/sdks/iPhoneOS17.5.sdk').is_dir(), 'local SDK')
class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = runpy.run_path(str(Path(__file__).with_name('verify-profile.py')))

    def test_configuration_isolation(self):
        original = self.tool['graphics'].rust.patches.copy()
        with patch.object(self.tool['graphics'].turnip, 'build_inputs', side_effect=lambda paths: (None, paths, {})):
            control, *_ = self.tool['configuration']('sparse')
            experiment, *_ = self.tool['configuration']('tablecell')
        self.assertEqual(self.tool['graphics'].rust.patches, original)
        self.assertEqual(control['metal'], experiment['metal'][:-1])
        self.assertEqual(experiment['metal'][-1].name, 'metal-render-tablecell.patch')
        for key in ('translator', 'turnip'):
            self.assertEqual(control[key], experiment[key])

    def test_order_and_duplicates(self):
        paths = [watch.ROOT / name for name in ('a.patch', 'b.patch')]
        receipt = dict(inputs={'a.patch': 'one', 'b.patch': 'two'}, patches={})
        rust = dict(patches=list(receipt['inputs']))
        for order, error in [([*paths, paths[0]], 'duplicate patch'), (paths[:1], 'inventory'),
                             (paths[::-1], 'translator order')]:
            with self.assertRaisesRegex(ValueError, error):
                self.tool['verify_order'](dict(metal=[], translator=order), receipt, rust)
        receipt['inputs']['b.patch'] = 'one'
        with self.assertRaisesRegex(ValueError, 'duplicate patch content'):
            self.tool['verify_order'](dict(metal=[], translator=paths), receipt, rust)

    def test_cache_invalidation(self):
        identity = self.tool['identity']
        rust = dict(compiled_sources={'source': 'original'})
        result = dict(key=identity(rust), sha256='library', files=1)
        turnip = dict(binary=dict(uuid='uuid', sha256='driver'))
        receipt = dict(rust='library', files={'libvulkan_freedreno.dylib': 'driver'}, inputs={}, sources={})
        gpu = dict(runtime=result['key'][:32], component=result['key'][:40], rust_bridge_sha256='library',
                   turnip_uuid='uuid', cache_build=result['key'][:32] + '-uuid', metal_source_sha256=identity([{}, {}]))
        verify = self.tool['verify_cache']
        verify(gpu, rust, result, turnip, receipt)
        for key in gpu:
            with self.assertRaises(ValueError):
                verify({**gpu, key: 'changed'}, rust, result, turnip, receipt)
        with self.assertRaisesRegex(ValueError, 'Rust key'):
            verify(gpu, dict(compiled_sources={'source': 'different'}), result, turnip, receipt)
        with self.assertRaisesRegex(ValueError, 'Metal source identity'):
            verify(gpu, rust, result, turnip, dict(receipt, inputs={'patch': 'different'}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
