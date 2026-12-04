"""Broad-leaved potted plants for the spa, in metres."""

import math


# Azimuth, stem reach and height, blade tip reach and height, width, roll, finish.
LEAVES = (
    (19, .19, .93, .50, 1.38, .29, -.24, "spa-leaf"),
    (60, .14, 1.02, .44, 1.53, .24, .31, "spa-leaf-new"),
    (105, .22, .79, .61, 1.19, .25, -.41, "spa-leaf-dark"),
    (145, .19, .91, .56, 1.41, .30, .16, "spa-leaf"),
    (188, .12, 1.06, .34, 1.55, .24, -.47, "spa-leaf"),
    (225, .23, .77, .63, 1.14, .27, .23, "spa-leaf-dark"),
    (259, .17, .89, .51, 1.36, .29, -.28, "spa-leaf"),
    (308, .16, 1.05, .35, 1.51, .23, .36, "spa-leaf-new"),
    (340, .21, .76, .58, 1.17, .26, -.12, "spa-leaf-dark"),
)
POT_RADIUS = .29
SOIL_HEIGHT = .44


def blade(s, centre, across, width, roll, finish):
    """A curved leaf with a raised midrib, cupped cross section and a softer tip."""
    rows, columns = 12, 7
    points, faces = [centre(0)], []
    for row in range(1, rows):
        t = row / rows
        x, y, z = centre(t)
        taper = math.sin(math.pi * t) ** .86 * (1 - .19 * t)
        for col in range(columns):
            u = 2 * col / (columns - 1) - 1
            offset = u * width / 2 * taper
            vein = .019 * (1 - abs(u)) * taper
            edge = .012 * u**2 * math.sin(17 * t + roll * 7 + u) * taper
            points.append((x + across[0] * offset, y + roll * offset + vein + edge, z + across[1] * offset))

    tip = len(points)
    points.append(centre(1))
    last = 1 + (rows - 2) * columns
    for col in range(columns - 1):
        faces.extend((0, col + 2, col + 1, last + col, last + col + 1, tip))
    for row in range(rows - 2):
        for col in range(columns - 1):
            a = 1 + row * columns + col
            b = a + columns
            faces.extend((a, a + 1, b + 1, a, b + 1, b))

    smooth_mesh(s, finish, points, faces)


def smooth_mesh(s, finish, points, faces):
    normals = [[0., 0., 0.] for _ in points]
    for i in range(0, len(faces), 3):
        a, b, c = faces[i:i + 3]
        u = [points[b][j] - points[a][j] for j in range(3)]
        v = [points[c][j] - points[a][j] for j in range(3)]
        cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        for vertex in (a, b, c):
            for j, value in enumerate(cross):
                normals[vertex][j] += value
    s.mesh(finish, points, faces, "#ffffff")["n"] = [
        [component / math.hypot(*normal) for component in normal] for normal in normals
    ]


def planter_pot(s, x, z, base):
    # Profile starts just above the deck and curves over the rim into the soil.
    profile = ((.218, .012), (.234, .018), (.244, .040), (.269, .382),
               (.284, .416), (POT_RADIUS, .437), (.282, .451), (.267, .452), (.255, .439))
    segments = 48
    points = [(x + r * math.cos(i * math.tau / segments), base + y,
               z + r * math.sin(i * math.tau / segments)) for r, y in profile for i in range(segments)]
    faces = []
    for row in range(len(profile) - 1):
        for col in range(segments):
            a = row * segments + col
            b = row * segments + (col + 1) % segments
            faces.extend((a, a + segments, b, b, a + segments, b + segments))
    smooth_mesh(s, "spa-ceramic", points, faces)
    s.oval("spa-soil", x, z, .259, .259, base + .434, .009, "#ffffff")


def spa_planter(s, x, z, base=0, rotation=0, scale=1):
    """A strelitzia in a satin ceramic pot. Reuses the old pot's walk footprint."""
    planter_pot(s, x, z, base)
    s.barriers.append([x - POT_RADIUS, z - POT_RADIUS, x + POT_RADIUS, z + POT_RADIUS])
    for i, (az, stem_r, stem_h, tip_r, tip_h, width, roll, finish) in enumerate(LEAVES):
        angle = math.radians(az + rotation)
        dx, dz = math.cos(angle), math.sin(angle)

        def point(reach, height):
            return x + dx * reach * scale, base + height * scale, z + dz * reach * scale

        stalk = [point(.034 + (stem_r - .034) * (j / 5) ** 1.65,
                       SOIL_HEIGHT / scale + (stem_h - SOIL_HEIGHT / scale) * j / 5) for j in range(6)]
        for j, (a, b) in enumerate(zip(stalk, stalk[1:])):
            s.tube("spa-stem", a, b, (.013 - j * .0015) * scale)

        def centre(t):
            return point(stem_r + (tip_r - stem_r) * t + .10 * math.sin(math.pi * t),
                         stem_h + (tip_h - stem_h) * t + (.09 + .02 * (i % 3)) * math.sin(math.pi * t))

        blade(s, centre, (-dz, dx), width * scale, roll, finish)
