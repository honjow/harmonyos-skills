#!/usr/bin/env python3
"""Inspect selected nodes in saved UiTest layouts; never connects to a device."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys


FIELDS = ('type', 'id', 'key', 'bounds', 'origBounds', 'visible', 'enabled',
          'selected', 'checked', 'focused', 'clickable', 'scrollable', 'opacity')
BOOL_FIELDS = {'visible', 'enabled', 'selected', 'checked', 'focused', 'clickable', 'scrollable'}


def attributes(node):
    return node.get('attributes', node)


def walk(node, ancestors=()):
    if isinstance(node, list):
        for child in node:
            yield from walk(child, ancestors)
        return
    if not isinstance(node, dict):
        raise ValueError('Expected a UiTest node object or a list of roots')
    attrs = attributes(node)
    if not isinstance(attrs, dict) or not any(k in attrs for k in ('type', 'bounds', 'id')):
        raise ValueError('Unrecognized layout node; expected attributes or flat UiTest fields')
    yield attrs, ancestors
    children = node.get('children', [])
    if not isinstance(children, list):
        raise ValueError('Expected children to be a list')
    for child in children:
        yield from walk(child, ancestors + (attrs,))


def normalize(field, value):
    if value is None or value == '':
        return None
    if field in BOOL_FIELDS:
        if value in ('true', True):
            return True
        if value in ('false', False):
            return False
    if field in ('bounds', 'origBounds') and isinstance(value, str):
        match = re.fullmatch(r'\[(-?\d+),\s*(-?\d+)\]\[(-?\d+),\s*(-?\d+)\]', value)
        if match:
            return [int(part) for part in match.groups()]
    return value


def snapshot(attrs, include_text):
    result = {key: normalize(key, attrs.get(key)) for key in FIELDS}
    if include_text:
        result['text'] = attrs.get('text')
    return result


def inspect(path, ids=(), types=(), bundle=None, within_id=None, include_text=False):
    raw = json.loads(Path(path).read_text(encoding='utf-8'))
    nodes = list(walk(raw))
    if not nodes:
        raise ValueError('Empty layout; no root observation is available')
    scoped = []
    for attrs, ancestors in nodes:
        lineage = ancestors + (attrs,)
        owner = next((n['bundleName'] for n in reversed(lineage) if n.get('bundleName')), None)
        if bundle and owner != bundle:
            continue
        if within_id and not any(n.get('id') == within_id for n in ancestors):
            continue
        scoped.append(attrs)
    queries = []
    for field, values in (('id', ids), ('type', types)):
        for value in values:
            matches = [snapshot(n, include_text) for n in scoped if n.get(field) == value]
            queries.append({'selector': {field: value}, 'count': len(matches),
                            'nodes': matches[:20], 'truncated': len(matches) > 20})
    roots = raw if isinstance(raw, list) else [raw]
    return {'file': str(Path(path).resolve()), 'fileBytes': Path(path).stat().st_size,
            'captureBounds': [normalize('bounds', attributes(n).get('bounds')) for n in roots],
            'scope': {'bundle': bundle, 'withinId': within_id},
            'totalNodes': len(nodes), 'scopedNodes': len(scoped),
            'types': dict(sorted(Counter(n.get('type') or '(unspecified)' for n in scoped).items())),
            'queries': queries}


def compare(before, after):
    changes = []
    for first, second in zip(before['queries'], after['queries']):
        item = {'selector': first['selector'], 'beforeCount': first['count'],
                'afterCount': second['count']}
        if first['count'] > 1 or second['count'] > 1:
            item['status'] = 'ambiguous'
        elif first['count'] == 0 or second['count'] == 0:
            item['status'] = ('absent-both' if first['count'] == second['count'] else
                              'appeared' if second['count'] else 'disappeared')
        else:
            a, b = first['nodes'][0], second['nodes'][0]
            item['fields'] = {key: {'before': a[key], 'after': b[key]}
                              for key in a if a[key] != b[key]}
            item['status'] = 'changed' if item['fields'] else 'unchanged'
        changes.append(item)
    return {'captureBoundsEqual': before['captureBounds'] == after['captureBounds'],
            'changes': changes,
            'interpretation': 'Saved node observations only. Matching bounds do not establish '
                              'device identity, visual correctness, or equivalent scenario state.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layout', help='Saved dumpLayout JSON')
    parser.add_argument('--compare', help='Second saved layout; report changes for unique matches')
    parser.add_argument('--id', action='append', default=[], help='Exact component ID; repeatable')
    parser.add_argument('--type', action='append', default=[], help='Exact node type; repeatable')
    parser.add_argument('--bundle', help='Limit to this bundle and its descendants')
    parser.add_argument('--within-id', help='Limit to descendants of this exact component ID')
    parser.add_argument('--include-text', action='store_true', help='Include selected node text (may be private)')
    args = parser.parse_args()
    try:
        if args.compare and not (args.id or args.type):
            parser.error('--compare requires at least one --id or --type')
        options = (args.id, args.type, args.bundle, args.within_id, args.include_text)
        before = inspect(args.layout, *options)
        output = {'observation': before}
        if args.compare:
            after = inspect(args.compare, *options)
            output.update({'comparison': compare(before, after), 'after': after})
        print(json.dumps(output, ensure_ascii=False, separators=(',', ':')))
        return 0
    except (OSError, ValueError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
