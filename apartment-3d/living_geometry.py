"""Apply Blender furniture while preserving the floor plan and object identities."""
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

UNITS = Path(__file__).parent / 'units'
TABLE_TOPS = {'Coffee table', 'Coffee table top', 'Dining table top', 'Side table top'}
DINING_CHAIRS = {f'Dining chair {side}{part}' for side in ('east', 'west') for part in ('', ' back')}


def asset_path(module_name):
    return UNITS / f'{module_name}.living.json'


def selected(name):
    return name.startswith(('Sofa ', 'Armchair ')) or name in TABLE_TOPS | DINING_CHAIRS


def signature(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def apply_living_geometry(scene, module_name):
    """Validate the complete replacement set before changing any objects."""
    asset = json.loads(asset_path(module_name).read_text(encoding='utf8'))
    if asset['version'] != 1:
        raise ValueError('Unsupported Blender furniture version')
    counts = Counter()
    source = {}
    for obj in scene.objects:
        if obj['group'] == 'furniture' and selected(obj['name']):
            key = (obj['name'], counts[obj['name']])
            counts[obj['name']] += 1
            source[key] = obj
    replacements = {}
    for part in asset['objects']:
        key = (part['name'], part['occurrence'])
        if key in replacements or key not in source:
            raise ValueError(f'Unexpected Blender furniture: {key}')
        original = source[key]
        if part['source'] != signature(original):
            raise ValueError(f'Furniture changed: regenerate Blender geometry for {key}')
        vertices, normals, indices = (part[k] for k in ('v', 'n', 'i'))
        if not vertices or not indices or len(vertices) != len(normals) or len(indices) % 3:
            raise ValueError(f'Invalid Blender mesh: {key}')
        if any(len(v) != 3 or not all(math.isfinite(x) for x in v) for v in vertices + normals):
            raise ValueError(f'Non-finite Blender mesh: {key}')
        if any(not isinstance(i, int) or not 0 <= i < len(vertices) for i in indices):
            raise ValueError(f'Invalid Blender indices: {key}')
        bounds = scene.bounds(original)
        for axis in range(3):
            if (min(v[axis] for v in vertices) < bounds[axis] - 1e-5
                    or max(v[axis] for v in vertices) > bounds[axis + 3] + 1e-5):
                raise ValueError(f'Blender furniture exceeds the plan: {key}')
        replacements[key] = part
    if replacements.keys() != source.keys():
        raise ValueError('Blender furniture replacement set is incomplete')
    for key, part in replacements.items():
        source[key].update({k: part[k] for k in ('v', 'i', 'n')})
