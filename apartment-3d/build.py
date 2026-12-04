"""Build the Aurum Fort apartment models.

    python build.py            # every unit
    python build.py 66 26-1    # selected units

Each model is checked for furniture pushing into structure before it is written,
so a column standing in the cooktop fails the build instead of shipping.
"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import export  # noqa: E402
from living_geometry import apply_living_geometry  # noqa: E402

MODULES = ['u26_1', 'u28_3', 'u40_5', 'u48_5', 'u66_0', 'u81_8', 'u107_1', 'u113_7']


def select_units(argv):
    units = {mod.UNIT['slug']: mod for mod in (importlib.import_module(f'units.{name}') for name in MODULES)}
    wanted = set(argv)
    unknown = wanted.difference(units)
    if unknown:
        raise ValueError(f'Unknown apartment model: {", ".join(sorted(unknown))}')
    return [mod for slug, mod in units.items() if not wanted or slug in wanted]


def build_scene(mod):
    scene = mod.build()
    apply_living_geometry(scene, mod.__name__.split('.')[-1])
    return scene


def main(argv):
    prepared = []
    failed = False
    for mod in select_units(argv):
        scene = build_scene(mod)
        clashes = scene.clashes()
        stray = scene.outside(mod.FOOTPRINT)
        if clashes or stray:
            print(f"{mod.UNIT['slug']:>6}  {len(clashes)} clash, {len(stray)} stray")
            failed = True
        for c in clashes:
            print(f'         clash: {c[0]} x {c[1]}  ({c[2]}m by {c[3]}m)')
        for st in stray:
            print(f'         outside footprint: {st[0]} at ({st[1]}, {st[2]})')
        prepared.append((mod.UNIT, scene))
    if failed:
        return 1
    for unit, scene in prepared:
        count, size, res = export(scene, unit)
        print(f"{unit['slug']:>6}  {count:4d} objects  {size / 1024:7.0f} KB  -> {res.relative_to(res.parents[2])}  [ok]")
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
