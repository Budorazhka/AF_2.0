import copy
import json
import struct
import unittest
from pathlib import Path
from importlib import import_module

from build import MODULES, build_scene
from lib import Scene
from living_geometry import apply_living_geometry, selected
from units import u40_5


class LivingGeometryTest(unittest.TestCase):
    def test_every_plan_exports_detailed_furniture_within_the_previous_envelope(self):
        expected = {'26-1': 5, '28-3': 7, '40-5': 12, '48-5': 9,
                    '66': 12, '81-8': 15, '107-1': 13, '113-7': 16}
        for name in MODULES:
            unit = import_module(f'units.{name}')
            slug = unit.UNIT['slug']
            with self.subTest(slug=slug):
                before = unit.build()
                detailed = build_scene(unit)
                self.assertEqual(len(detailed.objects), len(before.objects))
                changed = 0
                for original, mesh in zip(before.objects, detailed.objects):
                    if mesh == original:
                        continue
                    changed += 1
                    self.assertEqual(mesh['group'], 'furniture')
                    self.assertEqual(mesh['name'], original['name'])
                    self.assertEqual(mesh['c'], original['c'])
                    self.assertEqual(len(mesh['v']), len(mesh['n']))
                    for a, b in zip(before.bounds(original), detailed.bounds(mesh)):
                        self.assertAlmostEqual(a, b, places=5)
                self.assertEqual(changed, expected[slug])
                self.assertEqual(detailed.clashes(), before.clashes())
                self.assertEqual(detailed.outside(unit.FOOTPRINT), before.outside(unit.FOOTPRINT))

    def test_furniture_stays_inside_original_plan_bounds_and_keeps_identity(self):
        baseline = json.loads(Path(u40_5.__file__).with_name('u40_5.scene.json').read_text(encoding='utf8'))
        scene = build_scene(u40_5)
        original = [o for o in baseline if selected(o['name'])]
        enhanced = [o for o in scene.objects if selected(o['name'])]
        self.assertEqual(len(enhanced), 12)
        self.assertEqual([o['name'] for o in enhanced], [o['name'] for o in original])
        for before, after in zip(original, enhanced):
            with self.subTest(name=before['name']):
                self.assertEqual(before['group'], after['group'])
                self.assertEqual(before['c'], after['c'])
                for a, b in zip(scene.bounds(before), scene.bounds(after)):
                    self.assertAlmostEqual(a, b, places=5)
                self.assertGreater(len(after['i']), len(before['i']))
                self.assertEqual(len(after['n']), len(after['v']))

    def test_changing_source_geometry_fails_before_any_mesh_is_replaced(self):
        scene = Scene()
        scene.objects = json.loads(Path(u40_5.__file__).with_name('u40_5.scene.json').read_text(encoding='utf8'))
        next(o for o in scene.objects if o['name'] == 'Sofa base')['v'][0][0] += .05
        snapshot = copy.deepcopy(scene.objects)
        with self.assertRaisesRegex(ValueError, 'Furniture changed'):
            apply_living_geometry(scene, 'u40_5')
        self.assertEqual(scene.objects, snapshot)

    def test_missing_source_object_is_rejected(self):
        scene = Scene()
        scene.objects = []
        with self.assertRaisesRegex(ValueError, 'Unexpected Blender furniture'):
            apply_living_geometry(scene, 'u40_5')

    def test_normals_from_blender_survive_glb_export(self):
        scene = build_scene(u40_5)
        data = scene.glb()
        end = 20 + struct.unpack_from('<I', data, 12)[0]
        model = json.loads(data[20:end])
        index = next(i for i, obj in enumerate(scene.objects) if obj['name'] == 'Sofa seat')
        original = scene.objects[index]
        primitive = model['meshes'][index]['primitives'][0]
        attrs = primitive['attributes']
        self.assertIn('indices', primitive, 'Detailed furniture should reuse vertices in GLB')
        accessor = model['accessors'][attrs['NORMAL']]
        view = model['bufferViews'][accessor['bufferView']]
        actual = struct.unpack_from('<' + 'f' * accessor['count'] * 3, data, end + 8 + view['byteOffset'])
        expected = [n for normal in original['n'] for n in normal]
        self.assertEqual(accessor['count'], len(original['v']))
        index_accessor = model['accessors'][primitive['indices']]
        index_view = model['bufferViews'][index_accessor['bufferView']]
        actual_indices = struct.unpack_from('<' + 'I' * index_accessor['count'], data, end + 8 + index_view['byteOffset'])
        self.assertEqual(list(actual_indices), original['i'])
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, places=6)
        self.assertTrue(any(0.05 < abs(n) < .95 for n in actual))

    def test_legacy_geometry_keeps_flat_nonindexed_export(self):
        scene = Scene()
        scene.box('Legacy box', 0, 0, 0, 1, 1, 1, 'wood')
        data = scene.glb()
        end = 20 + struct.unpack_from('<I', data, 12)[0]
        model = json.loads(data[20:end])
        primitive = model['meshes'][0]['primitives'][0]
        self.assertNotIn('indices', primitive)
        self.assertEqual(model['accessors'][primitive['attributes']['POSITION']]['count'], 36)

    def test_living_room_to_balcony_passage_stays_clear(self):
        scene = build_scene(u40_5)
        # 44 cm camera diameter, same as walk.js RADIUS, along the east aisle.
        for z in (3.1, 3.7, 4.3, 4.9, 5.5, 5.9):
            for obj in scene.objects:
                if obj['group'] != 'furniture':
                    continue
                x0, y0, z0, x1, y1, z1 = scene.bounds(obj)
                if y1 < .3 or y0 > .9:
                    continue
                self.assertFalse(x0 - .22 < 2.5 < x1 + .22 and z0 - .22 < z < z1 + .22, obj['name'])


if __name__ == '__main__':
    unittest.main()
