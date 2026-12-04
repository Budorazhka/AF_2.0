"""Run with Blender --background --factory-startup --python apartment-3d/blender_living.py.

Rebuilds furniture from the checked apartment plans. Pass slugs after -- to select units.
Writes reusable geometry and an editable .blend; no network or add-ons needed.
"""
import json
import math
import sys
from collections import Counter
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from build import select_units  # noqa: E402
from living_geometry import TABLE_TOPS, asset_path, selected, signature  # noqa: E402

SUBDIVISIONS = 10
SEAM_RADIUS = 0.0025


def cushion(name, lo, hi, radius, tailored=False):
    """Rounded surface grid with a gentle crown and shallow upholstery creases."""
    centre = (Vector(lo) + Vector(hi)) / 2
    half = (Vector(hi) - Vector(lo)) / 2
    inner = half - Vector((radius,) * 3)
    vertices, faces = [], []
    for axis in range(3):
        other = [a for a in range(3) if a != axis]
        for sign in (-1, 1):
            first = len(vertices)
            for row in range(SUBDIVISIONS + 1):
                for col in range(SUBDIVISIONS + 1):
                    p = Vector((0, 0, 0))
                    p[axis] = sign * half[axis]
                    p[other[0]] = (2 * col / SUBDIVISIONS - 1) * half[other[0]]
                    p[other[1]] = (2 * row / SUBDIVISIONS - 1) * half[other[1]]
                    nearest = Vector(tuple(max(-inner[a], min(inner[a], p[a])) for a in range(3)))
                    p = nearest + (p - nearest).normalized() * radius
                    if tailored and axis == 1 and sign == 1:
                        u, v = p.x / half.x, p.z / half.z
                        crown = max(0, (1 - u*u) * (1 - v*v))
                        crease = math.exp(-((abs(v) - 0.72) / 0.09)**2) * (1 - u*u)
                        p.y += 0.016 * crown - 0.004 * crease
                    p += centre
                    vertices.append((p.x, -p.z, p.y))
            for row in range(SUBDIVISIONS):
                for col in range(SUBDIVISIONS):
                    a = first + row * (SUBDIVISIONS + 1) + col
                    faces.append((a, a + 1, a + SUBDIVISIONS + 2, a + SUBDIVISIONS + 1))
    return smooth_mesh(name, vertices, faces, weld=True)


def smooth_mesh(name, vertices, faces, *, weld=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    # Merge face boundaries and orient normals without relying on face winding.
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if weld:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    for face in mesh.polygons:
        face.use_smooth = True
    return obj


def rounded_oval(name, lo, hi, radius, segments):
    """Chamfer the original oval with concentric rings inside its perimeter."""
    x, z = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
    rx, rz = hi[0] - x, hi[2] - z
    vertices, faces = [], []
    for side in (-1, 1):
        edge = lo[1] if side < 0 else hi[1]
        angles = range(4) if side < 0 else reversed(range(4))
        for step in angles:
            angle = step * math.pi / 6
            inset = radius * (1 - math.sin(angle))
            y = edge - side * radius * (1 - math.cos(angle))
            for i in range(segments):
                phi = math.tau * i / segments
                vertices.append((x + (rx - inset) * math.cos(phi),
                                 -(z + (rz - inset) * math.sin(phi)), y))
    for ring in range(7):
        a, b = ring * segments, (ring + 1) * segments
        for i in range(segments):
            j = (i + 1) % segments
            faces.append((a + i, a + j, b + j, b + i))
    faces.extend([tuple(range(segments)), tuple(range(7 * segments, 8 * segments))])
    return smooth_mesh(name, vertices, faces)


def piping(lo, hi):
    """Inset sewn welt around a seat, contained inside its existing footprint."""
    x0, _, z0 = lo
    x1, y1, z1 = hi
    inset, radius = 0.022, 0.045
    points = []
    for x, z, start in ((x1-inset-radius, z1-inset-radius, 0),
                        (x0+inset+radius, z1-inset-radius, 90),
                        (x0+inset+radius, z0+inset+radius, 180),
                        (x1-inset-radius, z0+inset+radius, 270)):
        for step in range(9):
            angle = math.radians(start + step * 90 / 8)
            points.append((x + radius * math.cos(angle), -(z + radius * math.sin(angle)), y1 - 0.031))
    curve = bpy.data.curves.new('Upholstery welt', 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = SEAM_RADIUS
    curve.bevel_resolution = 2
    spline = curve.splines.new('POLY')
    spline.points.add(len(points) - 1)
    for point, co in zip(spline.points, points):
        point.co = (*co, 1)
    spline.use_cyclic_u = True
    obj = bpy.data.objects.new('Upholstery welt', curve)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    obj.select_set(False)
    return bpy.context.view_layer.objects.active


def sofa_back(name, lo, hi, radius):
    axis = 0 if hi[0] - lo[0] > hi[2] - lo[2] else 2
    length = hi[axis] - lo[axis]
    count = max(2, round(length / 0.65))
    split = lo[1] + (hi[1] - lo[1]) * 0.425
    lower = hi.copy()
    lower[1] = split + radius * 0.35
    parts = [cushion(name, lo, lower, radius)]
    for index in range(count):
        start, end = lo.copy(), hi.copy()
        start[1] = split
        start[axis] += length * index / count + 0.008
        end[axis] = lo[axis] + length * (index + 1) / count - 0.008
        parts.append(cushion(name, start, end, radius))
    return parts


def furniture(original, bounds):
    lo, hi = list(bounds[:3]), list(bounds[3:])
    name = original['name']
    soft = name not in TABLE_TOPS
    seat = name.endswith(('seat', 'cushion'))
    radius = min(hi[a] - lo[a] for a in range(3)) * (0.30 if soft else 0.16)
    oval = len(original['v']) > 8  # Selected non-box shapes are oval slabs from Scene.oval.
    if oval:
        parts = [rounded_oval(name, lo, hi, radius, len(original['v']) // 2)]
    elif name.startswith('Sofa ') and name.endswith('back'):
        parts = sofa_back(name, lo, hi, radius)
    else:
        parts = [cushion(name, lo, hi, radius, tailored=seat)]
    if seat and not oval:
        parts.append(piping(lo, hi))
    if len(parts) > 1:
        bpy.ops.object.select_all(action='DESELECT')
        for part in parts:
            part.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
    obj = parts[0]
    obj.name = name
    # Fit the crowned upholstery back to the exact plan envelope.
    for axis, target_axis, direction in ((0, 0, 1), (1, 2, 1), (2, 1, -1)):
        values = [direction * v.co[target_axis] for v in obj.data.vertices]
        a, b = min(values), max(values)
        for vertex in obj.data.vertices:
            t = (direction * vertex.co[target_axis] - a) / (b - a)
            vertex.co[target_axis] = direction * (lo[axis] + t * (hi[axis] - lo[axis]))
    mat = bpy.data.materials.get('Stone' if not soft else 'Upholstery')
    obj.data.materials.append(mat)
    obj['group'] = 'furniture'
    return obj


def geometry(obj):
    mesh = obj.data
    mesh.update()
    mesh.calc_loop_triangles()
    vertices, normals, indices, unique = [], [], [], {}
    for triangle in mesh.loop_triangles:
        for loop in triangle.loops:
            p = mesh.vertices[mesh.loops[loop].vertex_index].co
            n = mesh.corner_normals[loop].vector
            position = [round(p.x, 6), round(p.z, 6), round(-p.y, 6)]
            normal = [round(n.x, 6), round(n.z, 6), round(-n.y, 6)]
            key = tuple(position + normal)
            if key not in unique:
                unique[key] = len(vertices)
                vertices.append(position)
                normals.append(normal)
            indices.append(unique[key])
    return dict(v=vertices, n=normals, i=indices)


def add_plan_reference(source, bounds):
    """Keep a locked architectural reference in the editable Blender file only."""
    collection = bpy.data.collections.new('Plan reference (metres)')
    bpy.context.scene.collection.children.link(collection)
    for original in source:
        if original['group'] == 'furniture' and selected(original['name']):
            continue
        mesh = bpy.data.meshes.new(original['name'])
        vertices = [(x, -z, y) for x, y, z in original['v']]
        faces = [original['i'][k:k+3] for k in range(0, len(original['i']), 3)]
        mesh.from_pydata(vertices, [], faces)
        obj = bpy.data.objects.new(original['name'], mesh)
        collection.objects.link(obj)
        obj.hide_select = True
        obj.color = tuple(int(original['c'][i:i+2], 16) / 255 for i in (1, 3, 5)) + (1,)
    furniture_boxes = [bounds(o) for o in source if o['group'] == 'furniture' and selected(o['name'])]
    centre = [(min(b[i] for b in furniture_boxes) + max(b[i + 3] for b in furniture_boxes)) / 2 for i in (0, 2)]
    from mathutils import Euler
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.shading.color_type = 'OBJECT'
                view = area.spaces.active.region_3d
                view.view_location = (centre[0], -centre[1], .5)
                view.view_distance = 7
                view.view_rotation = Euler((math.radians(40), 0, math.radians(25))).to_quaternion()


def build_unit(unit):
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for collection in list(bpy.context.scene.collection.children):
        if collection.name.startswith('Plan reference'):
            bpy.data.collections.remove(collection)
    bpy.data.orphans_purge(do_recursive=True)
    for name, colour in [('Upholstery', (0.55, 0.48, 0.37, 1)), ('Stone', (0.64, 0.57, 0.46, 1))]:
        material = bpy.data.materials.new(name)
        material.diffuse_color = colour
    scene = unit.build()
    source = scene.objects
    result, counts = [], Counter()
    for original in source:
        name = original['name']
        if original['group'] != 'furniture' or not selected(name):
            continue
        obj = furniture(original, scene.bounds(original))
        result.append(dict(name=name, occurrence=counts[name], source=signature(original), **geometry(obj)))
        counts[name] += 1
    asset = asset_path(unit.__name__.split('.')[-1])
    asset.write_text(json.dumps(dict(version=1, objects=result), separators=(',', ':')), encoding='utf8')
    add_plan_reference(source, scene.bounds)
    output = ROOT / 'units-out' / unit.UNIT['slug']
    output.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output / 'living-room.blend'))
    print(f'{unit.UNIT["slug"]}: {len(result)} objects, {sum(len(o["i"]) // 3 for o in result)} triangles -> {asset.name}')


def main():
    slugs = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    for unit in select_units(slugs):
        build_unit(unit)


if __name__ == '__main__':
    main()
