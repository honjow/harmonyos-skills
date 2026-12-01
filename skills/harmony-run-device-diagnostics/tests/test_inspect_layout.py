import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

MODULE_PATH = Path(__file__).resolve().parents[1] / 'scripts' / 'inspect_layout.py'
SPEC = importlib.util.spec_from_file_location('inspect_layout', MODULE_PATH)
layout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(layout)


class LayoutInspectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def save(self, value, name='layout.json'):
        path = Path(self.tmp.name) / name
        path.write_text(json.dumps(value))
        return path

    def test_real_uitest_shape_keeps_parent_scope_without_double_counting(self):
        raw = {'attributes': {'type': 'root', 'bundleName': 'app'}, 'children': [
            {'attributes': {'type': 'Column', 'id': 'panel'}, 'children': [
                {'attributes': {'type': 'Text', 'id': 'page', 'text': 'private',
                                'visible': 'true', 'bounds': '[0,2][50,60]'}}]},
            {'attributes': {'type': 'Text', 'id': 'page', 'text': 'outside'}}]}
        result = layout.inspect(self.save(raw), ['page'], bundle='app', within_id='panel')
        self.assertEqual(result['totalNodes'], 4)
        self.assertEqual(result['queries'][0]['count'], 1)
        node = result['queries'][0]['nodes'][0]
        self.assertNotIn('text', node)
        self.assertEqual(node['bounds'], [0, 2, 50, 60])
        self.assertIs(node['visible'], True)
        self.assertIsNone(node['selected'])

    def test_absent_is_not_false_and_text_is_opt_in(self):
        a = layout.inspect(self.save({'type': 'Text', 'id': 'page', 'text': '1 / 5'}), ['page'], include_text=True)
        b = layout.inspect(self.save({'type': 'Text', 'id': 'page', 'text': '2 / 5', 'selected': 'false'}, 'after.json'), ['page'], include_text=True)
        fields = layout.compare(a, b)['changes'][0]['fields']
        self.assertEqual(fields['text'], {'before': '1 / 5', 'after': '2 / 5'})
        self.assertEqual(fields['selected'], {'before': None, 'after': False})

    def test_duplicate_ids_never_pair_by_index(self):
        a = layout.inspect(self.save([{'type': 'Text', 'id': 'page'}, {'type': 'Text', 'id': 'page'}]), ['page'])
        result = layout.compare(a, a)['changes'][0]
        self.assertEqual(result['status'], 'ambiguous')
        self.assertNotIn('fields', result)

    def test_appeared_disappeared_and_absent(self):
        a = layout.inspect(self.save({'type': 'Text', 'id': 'old'}), ['old', 'new', 'missing'])
        b = layout.inspect(self.save({'type': 'Text', 'id': 'new'}, 'after.json'), ['old', 'new', 'missing'])
        self.assertEqual([n['status'] for n in layout.compare(a, b)['changes']],
                         ['disappeared', 'appeared', 'absent-both'])

    def test_capture_size_change_is_reported(self):
        a = layout.inspect(self.save({'type': 'root', 'bounds': '[0,0][100,200]'}))
        b = layout.inspect(self.save({'type': 'root', 'bounds': '[0,0][200,100]'}, 'after.json'))
        self.assertFalse(layout.compare(a, b)['captureBoundsEqual'])

    def test_unknown_shape_does_not_report_missing_controls(self):
        with self.assertRaises(ValueError):
            layout.inspect(self.save({'error': 'dump failed'}), ['page'])

    def test_empty_capture_does_not_prove_node_absence(self):
        with self.assertRaises(ValueError):
            layout.inspect(self.save([]), ['page'])

    def test_nested_other_bundle_is_excluded(self):
        raw = {'type': 'root', 'bundleName': 'app', 'children': [
            {'type': 'root', 'bundleName': 'system', 'children': [
                {'type': 'Text', 'id': 'page', 'text': 'private'}]}]}
        result = layout.inspect(self.save(raw), ['page'], bundle='app')
        self.assertEqual(result['queries'][0]['count'], 0)

    def test_broad_query_is_bounded_but_count_is_preserved(self):
        raw = [{'type': 'Text', 'id': 'repeated'} for _ in range(24)]
        result = layout.inspect(self.save(raw), types=['Text'])['queries'][0]
        self.assertEqual(result['count'], 24)
        self.assertEqual(len(result['nodes']), 20)
        self.assertTrue(result['truncated'])


if __name__ == '__main__':
    unittest.main()
