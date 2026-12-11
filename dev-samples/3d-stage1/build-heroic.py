"""Refined, more dramatic versions of the Stage 1-2 characters, fairies and marks.

Run with: blender --factory-startup --background --threads 4 --python dev-samples/3d-stage1/build-heroic.py

This builds the three scenes (monsters, Stage 5 members and the others; see
heroic_groups.py) in parallel child processes and renders the group shot from
them; `-- --save-only` skips the group shot, `-- --group monsters` (or
`members`, `others`) rebuilds just that one scene, and `-- --preview-only`
renders the group shot from the saved scenes without rebuilding them.
`-- --only h` rebuilds just the listed characters (all from one group) inside
that group's saved scene, leaving the others and the scene setup as they are.

The player (`@` and its sword states, facings and collapsed pose) comes from
the rigged armor's low head-to-body build (rigged-armor/hero-rig-chibi.blend,
made by rigged-armor/build-chibi.py), posed by rigged-armor/sprite_pose.py.

Keeps the accepted silhouettes (attached obtuse cones, angular bison and
dragon) and adds glowing cores, rim light, sharper features and stronger
poses.
"""
from pathlib import Path
import math
import random
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from heroic_groups import GROUPS, MEMBER_TONES, MEMBER_VARIANTS, blend_path, group_of
# The player is the rigged armor's low head-to-body build (see
# rigged-armor/README.md); build it first with rigged-armor/build-chibi.py.
sys.path.insert(0, str(Path(__file__).resolve().parent / 'rigged-armor'))
from sprite_pose import HEROIC_PLAYER_SIZE, heroic_player
# The Stage 6 robot Iris is built by robot_iris.py (also used by build-robot-iris.py).
import robot_iris

OUT = Path(__file__).resolve().parent / 'heroic'
GROUP = sys.argv[sys.argv.index('--group') + 1] if '--group' in sys.argv else None
ONLY = sys.argv[sys.argv.index('--only') + 1:] if '--only' in sys.argv else []
if ONLY:
    GROUP = group_of(ONLY[0])
    assert all(group_of(char) == GROUP for char in ONLY), '--only takes one group'
assert GROUP in (None, *GROUPS)
OUT.mkdir(parents=True, exist_ok=True)
if ONLY:
    # Replace just these characters in the saved scene.
    bpy.ops.wm.open_mainfile(filepath=str(blend_path(GROUP)))
    for collection in [c for c in bpy.data.collections
                       if any(c.name.startswith('Character ' + char + ' ') for char in ONLY)]:
        for obj in list(collection.objects):
            bpy.data.objects.remove(obj)
        bpy.data.collections.remove(collection)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 96
scene.cycles.use_denoising = False
scene.cycles.sample_clamp_indirect = 2.0
scene.cycles.blur_glossy = 1.0
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'Medium High Contrast'
if not ONLY:
    world = bpy.data.worlds.new('Night studio')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.012, 0.018, 0.03, 1)
    scene.world = world

# The group shot lays the characters out on the game's own grid. Sprites are
# exported at 256 px per 2.6 units and drawn so that 186 px span 1.8 times
# 11 px (the 13 px sprite unit less 1 px padding each side), so one screen
# pixel is 186 / 1.8 / 11 * 2.6 / 256 units. Sprite-mode cells are 15 px wide
# (SPRITE_CELL_SIZE_X), 1.43 units, and 20 px tall; the 60-degree view
# shortens floor depth by sin 60, so a cell is 20 px / sin 60 = 2.20 units
# deep. The models are built at their in-game size, so on these cells they
# look as large as in the game.
SCREEN_PIXEL = 186 / 1.8 / 11 * 2.6 / 256
CELL_W = SCREEN_PIXEL * 15
CELL_D = SCREEN_PIXEL * 20 / math.sin(math.radians(60))
GRID_COLS, GRID_ROWS = 14, 8
# Back to front, roughly in the order they first appear in the game: the
# player and its sword variants, then each stage's newcomers, monsters and
# fairies before elves and party members (in the medium skin tone, female
# and male for the Healer, Fairy Seer and Mason, whose hair shows). Robot
# Iris and her Stage 7 and Stage 9 versions stand side by side in the last
# row, after Stage 7's hurlhorn, followed by Stage 8's newcomers.
MEMBER_LABELS = {'jester': 'JESTER', 'healer': 'HEALER', 'rogue': 'ROGUE', 'knight': 'KNIGHT',
                 'guardian': 'GUARDIAN', 'explorer': 'EXPLORER', 'seer': 'FAIRY SEER',
                 'mason': 'MASON'}
GENDER_LABELS = {'f': ' FEMALE', 'm': ' MALE', 'n': ''}
MEMBER_ORDER = {job: [(f'{job}-{gender}-m', MEMBER_LABELS[job] + GENDER_LABELS[gender])
                     for j, gender in MEMBER_VARIANTS if j == job]
                for job, _ in MEMBER_VARIANTS}
ORDER = [('@', 'PLAYER'), ('@c', 'PLAYER + SWORD'), ('@C', 'PLAYER + CURSED SWORD'),
         ('@K', 'PLAYER + K BLESSING'),
         # Stage 1.
         ('a', 'AMOEBA'), ('A', 'RARE AMOEBA'), ('b', 'BISON'), ('c', 'CHIMERA'),
         ('d', 'COMODO DRAGON'), ('T', 'TREASURE CHEST'), ('M', 'MIMIC'), ('D', 'DRAGON'),
         ('n', 'NOMICON'), ('o', 'OCULAR'),
         # Stage 2.
         ('p', 'PEGASUS'), ('C', 'RARE CHIMERA'), ('F', 'FIRE DRAKE'), ('g', 'GOLEM'),
         ('rock', 'GOLEM ROCK'), ('X', 'CALTROP PLANT'), ('e', 'EREBUS'), ('H', 'HIGH ELF'),
         # Stage 3.
         ('l', 'LOOP'), ('w', 'WYRM'), ('W', 'DREAD WYRM'), ('I', 'ISOLATED ELF'),
         ('J', 'JAVELIN ELF'), ('K', 'COLLECTOR ELF'),
         # Stage 4.
         ('k', 'MARKSMAN'), ('V', 'VORTEX'), ('E', 'RARE EREBUS'), ('L', 'LIFEBRINGER ELF'),
         ('S', 'SYLVAN ELF'),
         # Stage 5.
         ('m', 'SPORE'), ('f', 'FLAME COBRA'), ('B', 'BUFFALO'), ('i', 'IVY'),
         ('T-toy', 'TOY CHEST'),
         *[entry for job in ('jester', 'healer', 'rogue', 'knight', 'guardian', 'explorer')
           for entry in MEMBER_ORDER[job]],
         # Stages 6 and 7.
         *MEMBER_ORDER['seer'], ('cat', 'YAWNING CAT'), ('h', 'HURLHORN'),
         # Robot Iris (Stage 6), Iris.v2 (Stage 7) and Iris.v3 (Stage 9).
         ('iris', 'ROBOT IRIS'), ('iris2', 'ROBOT IRIS.V2'), ('iris3', 'ROBOT IRIS.V3'),
         # Stage 8.
         *MEMBER_ORDER['mason'], ('mini-juggernaut', 'MINI-JUGGERNAUT'),
         ('researcher', 'RESEARCHER')]
# Characters built by other scripts, brought into the group shot from their
# own saved scenes (see render_group_shot): the Mini-Juggernaut comes from
# `build-juggernaut.py -- --mini --save-blend`.
EXTERNAL = {'mini-juggernaut': OUT / 'mini-juggernaut.blend'}
# The members in the light and dark skin tones are built for sprite export
# only, off the preview grid like the marks and rations below.
OTHER_TONES = [(f'{job}-{gender}-{tone}', f'{job}-{gender}-{tone}'.upper())
               for job, gender in MEMBER_VARIANTS for tone in MEMBER_TONES if tone != 'm']
# Characters stand on every other cell, like the light squares of a
# chessboard, so neighbours in a row are two cells apart.
SLOTS = [(col, row) for row in range(GRID_ROWS) for col in range(GRID_COLS)
         if (col + row) % 2 == 0]
assert len(ORDER) <= len(SLOTS)


def cell_centre(col, row):
    return ((col - (GRID_COLS - 1) / 2) * CELL_W, -row * CELL_D)


ROW = [(char, name, *cell_centre(*slot)) for (char, name), slot in zip(ORDER, SLOTS)]
# Rank marks remain available for sprite export, outside the preview grid.
ROW += [("'", 'RANK 2', 50, 0), ('"', 'RANK 3', 55, 0)]
# So are the symbols shown for unidentified monsters, fairies and elves.
ROW += [('?', 'UNKNOWN ?', 60, 0), ('!', 'UNKNOWN !', 65, 0), ('&', 'UNKNOWN &', 70, 0)]
# And the Stage 6 emergency rations (see preview-rations.py).
RATIONS = ('ration-hyorogan', 'ration-hardtack', 'ration-jerky')
ROW += [('ration-hyorogan', 'HYOROGAN', 75, 0), ('ration-hardtack', 'HARDTACK', 80, 0),
        ('ration-jerky', 'JERKY', 85, 0)]
ROW += [(char, name, 90 + 5 * k, 0) for k, (char, name) in enumerate(OTHER_TONES)]
# The player turned up, left and right, for each sword state, built for
# sprite export only.
# Each facing other than down, with its character-key suffix and preview name.
PLAYER_FACINGS = (('up', '^', 'UP'), ('left', '<', 'LEFT'), ('right', '>', 'RIGHT'))
PLAYER_VARIANTS = (('@', 'PLAYER'), ('@c', 'PLAYER + SWORD'), ('@C', 'PLAYER + CURSED SWORD'),
                   ('@K', 'PLAYER + K BLESSING'))
PLAYER_TURNS = [(char + suffix, name + ' ' + label)
                for char, name in PLAYER_VARIANTS for _, suffix, label in PLAYER_FACINGS]
ROW += [(char, name, 300 + 5 * k, 0) for k, (char, name) in enumerate(PLAYER_TURNS)]
# The player collapsed from hunger, face down without a sword (player-collapsed.png).
ROW += [('@_', 'PLAYER COLLAPSED', 400, 0)]
# The Stage 7 Dungeon Core shards, for sprite export only (preview-terrain.py
# shows the first).
SHARDS = [('shard', 'CORE SHARD'), *[(f'shard{k}', f'CORE SHARD {k + 1}') for k in range(1, 6)]]
ROW += [(char, name, 450 + 5 * k, 0) for k, (char, name) in enumerate(SHARDS)]
# The Stage 9 wounded Knight, lying on its back, in each skin tone, for
# sprite export only.
WOUNDED_KNIGHTS = [(f'knight-wounded-{tone}', f'KNIGHT WOUNDED {tone.upper()}')
                   for tone in MEMBER_TONES]
ROW += [(char, name, 500 + 5 * k, 0) for k, (char, name) in enumerate(WOUNDED_KNIGHTS)]
# The Stage 8 researcher turned left, right and up, for sprite export only.
RESEARCHER_TURNS = [(f'researcher-{facing}', f'RESEARCHER {facing.upper()}')
                    for facing in ('left', 'right', 'up')]
ROW += [(char, name, 520 + 5 * k, 0) for k, (char, name) in enumerate(RESEARCHER_TURNS)]
OFF_GRID = ("'", '"', '?', '!', '&', *RATIONS, *(char for char, _ in OTHER_TONES),
            *(char for char, _ in PLAYER_TURNS), '@_', *(char for char, _ in SHARDS),
            *(char for char, _ in WOUNDED_KNIGHTS), *(char for char, _ in RESEARCHER_TURNS))
# Sprite export reads the character centres from here.
CENTERS = {char: (x, y) for char, _, x, y in ROW}
# Model sizes relative to the amoeba's first size, baked into the meshes.
# Sprites are exported and drawn at one common scale, so these decide how
# large each character appears; the boss dragon is built large, its wings
# spreading past its cell. The amoebas, comodo dragon and Erebuses were
# later shrunk to 0.9 of their first sizes, and the Stage 5 members enlarged
# to 1.05 times theirs, as they looked small on screen. The comodo dragon
# was then enlarged 1.2 times (1.04 to 1.25) after its triangle facets and
# tucked-in legs made it look smaller. The Healer (1.26 to 1.4) and the
# Jester (1.26 to 1.3) were enlarged later still, as the Healer looked small
# beside the Dungeon Explorer; the members' heads are kept one size
# (MEMBER_HEAD_SIZE). The bison and buffalo were then shrunk to 0.95 of
# their sizes, as they looked too large, with their eyes enlarged by as
# much (BOVINE_EYE) so these stay as large on screen.
# The amoeba was later shrunk to 0.9 of that again (0.9 to 0.81), the rare
# amoeba kept as it was.
SIZES = {**{base + turn: HEROIC_PLAYER_SIZE for base in ('@', '@c', '@C', '@K')
            for turn in ('', '^', '<', '>')}, '@_': 1.6, 'a': 0.81, 'A': 0.9, 'b': 1.09 * 0.95, 'B': 1.13 * 0.95, 'h': 1.1, 'shard': 1.6, **{f'shard{k}': 1.6 for k in range(1, 6)}, 'c': 1.2, 'd': 1.25, 'T': 1.66, 'T-toy': 1.66, 'M': 1.66, 'D': 1.44,
         'l': 1.4, 'n': 1.15, 'o': 1.25, 'C': 1.28, 'F': 1.52, "'": 1.7, '"': 1.7,
         'w': 1.52, 'W': 2.2, 'V': 1.4, 'k': 1.4, 'm': 1.35, 'f': 1.25, 'g': 1.3, 'e': 1.71, 'E': 1.98, 'X': 1.35, 'i': 2.1, 'p': 1.3, 'H': 1.8, 'I': 1.6, 'J': 1.6, 'K': 1.6, 'L': 1.7, 'S': 1.6,
         'rock': 2.5,
         '?': 1.3, '!': 1.3, '&': 1.3,
         'ration-hyorogan': 1.4, 'ration-hardtack': 1.3, 'ration-jerky': 1.45,
         'cat': 1.2,
         # Iris is built at its own size, hovering at the player's shoulder height.
         'iris': 1.0, 'iris2': 1.0, 'iris3': 1.0}
# Each party member job is one size for both genders and every skin tone.
MEMBER_SIZES = {'jester': 1.3, 'healer': 1.4, 'rogue': 1.42, 'knight': 1.79, 'guardian': 1.49,
                'explorer': 1.49, 'seer': 1.3, 'mason': 1.49}
SIZES.update({f'{job}-{gender}-{tone}': MEMBER_SIZES[job]
              for job, gender in MEMBER_VARIANTS for tone in MEMBER_TONES})
SIZES.update({char: MEMBER_SIZES['knight'] for char, _ in WOUNDED_KNIGHTS})
SIZES['researcher'] = 1.3  # a short dwarf, as the Jester
SIZES.update({char: SIZES['researcher'] for char, _ in RESEARCHER_TURNS})
# The unknown symbols float this high above the floor and lean back this many
# degrees, so they read almost undistorted from the 60-degree camera.
UNKNOWN_FLOAT = 0.2
UNKNOWN_LEAN = 40
# Their font (SIL Open Font License; only its outlines go into the meshes, the
# font file is neither packed nor bundled). Without it, Blender's built-in font
# is used, emboldened, though its '?' has an unusual cut hook.
UNKNOWN_FONT = Path('/usr/share/fonts/opentype/inter/Inter-Bold.otf')
# The pegasus fairy turns further left, so its horse profile shows.
PEGASUS_YAW = math.radians(-45)
# Monsters and the chest turn slightly toward screen left; the player and fairies face front.
MONSTER_YAW = math.radians(-30)
# Wyrms turn less, so both of their tall folded wings show.
WYRM_YAW = math.radians(-12)


def material(name, color, transmission=0.0, roughness=0.35, emission=None,
             strength=0.0, rim=None, rim_strength=0.0, metallic=0.0, coat=0.0):
    """Principled material, optionally mixed with a Fresnel-driven glowing rim."""
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Transmission Weight'].default_value = transmission
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Coat Weight'].default_value = coat
    bsdf.inputs['IOR'].default_value = 1.45
    if emission:
        bsdf.inputs['Emission Color'].default_value = (*emission, 1)
        bsdf.inputs['Emission Strength'].default_value = strength
    if rim:
        out = nodes['Material Output']
        weight = nodes.new('ShaderNodeLayerWeight')
        weight.inputs['Blend'].default_value = 0.3
        power = nodes.new('ShaderNodeMath')
        power.operation = 'POWER'
        power.inputs[1].default_value = 3.5
        glow = nodes.new('ShaderNodeEmission')
        glow.inputs['Color'].default_value = (*rim, 1)
        glow.inputs['Strength'].default_value = rim_strength
        add = nodes.new('ShaderNodeAddShader')
        mix = nodes.new('ShaderNodeMixShader')
        links.new(weight.outputs['Facing'], power.inputs[0])
        links.new(power.outputs[0], mix.inputs['Fac'])
        links.new(bsdf.outputs[0], add.inputs[0])
        links.new(glow.outputs[0], add.inputs[1])
        links.new(bsdf.outputs[0], mix.inputs[1])
        links.new(add.outputs[0], mix.inputs[2])
        links.new(mix.outputs[0], out.inputs['Surface'])
    return mat

def fairy_green(name, strength=0.3, trim=False):
    """Translucent, softly glowing green resin that every fairy (n, o, l,
    p) is made of; `trim` is a deeper green for details set on that body."""
    if trim:
        return material(name, (0.01, 0.25, 0.08), 0.3, 0.15, emission=(0.02, 0.35, 0.1),
                        strength=strength, rim=(0.3, 1.0, 0.5), rim_strength=0.8, coat=0.8)
    return material(name, (0.22, 0.85, 0.42), 0.6, 0.15, emission=(0.2, 0.9, 0.4),
                    strength=strength, rim=(0.6, 1.0, 0.7), rim_strength=1.2, coat=0.8)


def auto_smooth(mesh, angle=math.radians(30)):
    """Keep edges sharper than angle (Blender 4.0's auto smooth, 30 degrees by
    default) sharp; Blender 4.1+ marks them sharp in the mesh instead."""
    if hasattr(mesh, 'use_auto_smooth'):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = angle
    else:
        mesh.set_sharp_from_angle(angle=angle)


def finish(obj, mat, smooth=True, name=None):
    if name:
        obj.name = name
    obj.data.materials.append(mat)
    for face in obj.data.polygons:
        face.use_smooth = smooth
    return obj


def recalc_normals(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')


def mesh_object(name, vertices, faces, mat, smooth):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    recalc_normals(obj)
    return finish(obj, mat, smooth)


def sphere(name, pos, scale, mat, segments=40, smooth=True):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=segments // 2,
                                         location=pos)
    obj = bpy.context.object
    obj.scale = scale
    return finish(obj, mat, smooth, name)


def block(name, pos, size, mat, radius, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos, rotation=rotation)
    obj = bpy.context.object
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(obj, mat, True, name)
    bevel = obj.modifiers.new('Rounded edges', 'BEVEL')
    bevel.width = radius
    bevel.segments = 5
    auto_smooth(obj.data)
    obj.modifiers.new('Weighted normals', 'WEIGHTED_NORMAL')
    return obj


def tube(name, points, radii, mat, sides=8, smooth=False, flat=1.0, twist=0.0, up=None):
    """Loft rings along a polyline; radius 0 closes the end to a point.

    `flat` squashes the vertical axis of every ring, giving reptile bodies.
    Each ring is oriented by `up` if given (one vector, or a list with one
    per point); otherwise by the vertical, or by +Y where the path runs
    nearly vertical, which twists the rings where the path turns between
    the two.
    """
    points = [Vector(p) for p in points]
    vertices, rings = [], []
    for i, (center, radius) in enumerate(zip(points, radii)):
        ahead = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
        ahead.normalize()
        ring_up = (Vector(up[i]) if isinstance(up, list) else
                   Vector(up) if up is not None else
                   Vector((0, 0, 1)) if abs(ahead.z) < 0.9 else Vector((0, 1, 0)))
        side = ahead.cross(ring_up).normalized()
        ring_up = side.cross(ahead).normalized()
        if radius == 0:
            rings.append([len(vertices)])
            vertices.append(tuple(center))
            continue
        ring = []
        for k in range(sides):
            a = 2 * math.pi * k / sides + twist
            rx, rz = (radius, radius * flat) if isinstance(radius, (int, float)) else radius
            ring.append(len(vertices))
            vertices.append(tuple(center + side * (rx * math.cos(a))
                                  + ring_up * (rz * math.sin(a))))
        rings.append(ring)
    faces = []
    if len(rings[0]) > 1:
        faces.append(tuple(reversed(rings[0])))
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1:
            faces += [(a[0], b[(k + 1) % sides], b[k]) for k in range(sides)]
        elif len(b) == 1:
            faces += [(a[k], a[(k + 1) % sides], b[0]) for k in range(sides)]
        else:
            faces += [(a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k])
                      for k in range(sides)]
    if len(rings[-1]) > 1:
        faces.append(tuple(rings[-1]))
    return mesh_object(name, vertices, faces, mat, smooth)


def loft(name, x, y, sections, mat, profile=None):
    """Octagonal sections (along, half width, z, half height) along +Y."""
    profile = profile or [(-0.65, 1), (0.65, 1), (1, 0.55), (1, -0.55),
                          (0.65, -1), (-0.65, -1), (-1, -0.55), (-1, 0.55)]
    n = len(profile)
    vertices = [(x + px * w, y + along, z + pz * h)
                for along, w, z, h in sections for px, pz in profile]
    faces = [tuple(reversed(range(n)))]
    for ring in range(len(sections) - 1):
        faces += [(ring * n + i, ring * n + (i + 1) % n, ring * n + (i + 1) % n + n,
                   ring * n + i + n) for i in range(n)]
    faces.append(tuple((len(sections) - 1) * n + i for i in range(n)))
    return mesh_object(name, vertices, faces, mat, False)


def soften(obj, width, segments=3):
    bevel = obj.modifiers.new('Soft facets', 'BEVEL')
    bevel.width = width
    bevel.segments = segments
    bevel.use_clamp_overlap = True
    bevel.harden_normals = True
    auto_smooth(obj.data)
    return obj


def triangle_facets(obj, levels=1):
    """Finer faceting in triangles: subdivide the mesh once (which also
    rounds it a little), split every face into triangles and shade them
    flat, so the surface reads as many small triangular facets."""
    subsurf = obj.modifiers.new('Finer facets', 'SUBSURF')
    subsurf.levels = subsurf.render_levels = levels
    obj.modifiers.new('Triangle facets', 'TRIANGULATE')
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def cone(name, start, end, r1, r2, mat, vertices=32, smooth=True):
    delta = Vector(end) - Vector(start)
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=r1, radius2=r2,
                                    depth=delta.length,
                                    location=(Vector(start) + Vector(end)) / 2)
    obj = bpy.context.object
    obj.rotation_euler = delta.to_track_quat('Z', 'Y').to_euler()
    finish(obj, mat, False, name)
    if smooth:
        for face in obj.data.polygons:
            face.use_smooth = len(face.vertices) in (3, 4)
    return obj


ink = material('Ivory lettering', (0.85, 0.92, 1.0))
ink_name = ink.name
dark = material('Night floor', (0.006, 0.008, 0.014), roughness=0.8)
tile = material('Smoked glass tile', (0.06, 0.10, 0.15), 0.5, 0.22,
                rim=(0.25, 0.55, 0.9), rim_strength=0.6)
obsidian = material('Obsidian', (0.01, 0.012, 0.018), roughness=0.18, coat=1.0)


def amoeba(x, y, rare):
    if rare:
        shell = material('Rare amoeba tangerine resin', (1.0, 0.42, 0.04), 0.6, 0.14,
                         rim=(1.0, 0.8, 0.4), rim_strength=1.5, coat=0.6)
        cone_mat = material('Rare amoeba deep orange cones', (0.80, 0.24, 0.02), 0.55, 0.16,
                            rim=(1.0, 0.75, 0.35), rim_strength=1.2, coat=0.8)
        core = (1.0, 0.88, 0.25)
    else:
        shell = material('Amoeba sky blue resin', (0.08, 0.55, 0.98), 0.6, 0.14,
                         rim=(0.55, 0.9, 1.0), rim_strength=1.5, coat=0.6)
        cone_mat = material('Amoeba deep blue cones', (0.03, 0.30, 0.80), 0.55, 0.16,
                            rim=(0.5, 0.85, 1.0), rim_strength=1.2, coat=0.8)
        core = (0.55, 1.0, 0.95)
    # The plain amoeba's body is a size smaller than the rare one's; its
    # nucleus and pupil keep the same size and only move with the body.
    k = 1.0 if rare else 0.87
    body = sphere('Membrane', (x, y, 0.40 * k), (0.72 * k, 0.65 * k, 0.36 * k), shell, 64)
    wobble = body.modifiers.new('Organic wobble', 'DISPLACE')
    texture = bpy.data.textures.new('Membrane wobble', 'CLOUDS')
    texture.noise_scale = 0.55
    wobble.texture = texture
    wobble.strength = 0.05 * k
    wobble.mid_level = 0.5
    # Accepted obtuse cones (r 0.34, depth 0.25), pulled 0.06 into the body.
    for angle in range(0, 360, 60):
        r = math.radians(angle)
        cone('Radial cone', (x + 0.64 * k * math.cos(r), y + 0.58 * k * math.sin(r), 0.32 * k),
             (x + 0.89 * k * math.cos(r), y + 0.83 * k * math.sin(r), 0.32 * k), 0.34 * k, 0,
             cone_mat)
    # A glowing eye-like nucleus visible through the shell.
    glow = material('Nucleus glow', core, emission=core, strength=5.0)
    sphere('Nucleus', (x, y - 0.12 * k, 0.47 * k), (0.24, 0.22, 0.18), glow)
    sphere('Nucleus slit pupil', (x, y - 0.25 * k, 0.56 * k), (0.045, 0.05, 0.13), obsidian)
    vacuole = material('Vacuole', (1, 1, 1), 0.3, 0.1,
                       emission=core, strength=1.5)
    for dx, dy, s in ((-0.36, 0.18, 0.08), (0.33, 0.24, 0.065), (0.12, 0.34, 0.05)):
        sphere('Vacuole', (x + dx * k, y + dy * k, 0.52 * k), (s * k, s * k, s * 0.8 * k),
               vacuole, 24)
    if rare:
        crystal = material('Rare crown crystal', (1.0, 0.92, 0.65), 0.6, 0.05,
                           emission=(1.0, 0.65, 0.1), strength=2.0,
                           rim=(1.0, 0.85, 0.5), rim_strength=4.0)
        for dx, tilt, h in ((-0.30, -0.12, 0.40), (0, 0, 0.52), (0.30, 0.12, 0.40)):
            base = Vector((x + dx, y + 0.24, 0.62))
            cone('Crown crystal', base, base + Vector((tilt, 0.06, h)),
                 0.12, 0, crystal, vertices=6, smooth=False)


def animal_hide(name, color, rim, rim_strength, shaggy=False, light=1.0):
    """Matte short-haired hide rather than resin: no transmission or coat, a
    sheen for the fuzz of the hair, a fine bump stretched along the body
    (head to tail runs along y) for its lie, darker along the back than the
    belly, with soft mottling. `shaggy` is the long, curly hair of a mane;
    `light` brightens the whole hide."""
    mat = material(name, color, roughness=0.95 if shaggy else 0.8, rim=rim,
                   rim_strength=rim_strength)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    # A sheen in the hair's own color; a white one paled the whole hide.
    bsdf.inputs['Sheen Weight'].default_value = 0.15 if shaggy else 0.12
    bsdf.inputs['Sheen Roughness'].default_value = 0.4
    bsdf.inputs['Sheen Tint'].default_value = (*color, 1)
    bsdf.inputs['Specular IOR Level'].default_value = 0.3
    position = nodes.new('ShaderNodeNewGeometry')
    # Belly to back: lighter low on the body, darker on top; overall darker
    # than the resin's color, as a matte surface scatters more light.
    height = nodes.new('ShaderNodeSeparateXYZ')
    shade = nodes.new('ShaderNodeMapRange')
    shade.inputs['From Min'].default_value = 0.25
    shade.inputs['From Max'].default_value = 0.85
    shade.inputs['To Min'].default_value = 0.85 * light
    shade.inputs['To Max'].default_value = 0.45 * light
    mottle = nodes.new('ShaderNodeTexNoise')
    mottle.inputs['Scale'].default_value = 4.0
    mottle.inputs['Detail'].default_value = 3.0
    patches = nodes.new('ShaderNodeMapRange')
    patches.inputs['To Min'].default_value = 0.85
    patches.inputs['To Max'].default_value = 1.12
    light = nodes.new('ShaderNodeMath')
    light.operation = 'MULTIPLY'
    tint = nodes.new('ShaderNodeVectorMath')
    tint.operation = 'SCALE'
    tint.inputs[0].default_value = color
    # The hair: noise squashed along the body into fine streaks, or round
    # curls for a mane.
    stretch = nodes.new('ShaderNodeMapping')
    stretch.inputs['Scale'].default_value = (30, 30, 30) if shaggy else (45, 6, 45)
    hair = nodes.new('ShaderNodeTexNoise')
    hair.inputs['Scale'].default_value = 1.0
    hair.inputs['Detail'].default_value = 4.0
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5 if shaggy else 0.25
    links.new(position.outputs['Position'], height.inputs[0])
    links.new(height.outputs['Z'], shade.inputs['Value'])
    links.new(position.outputs['Position'], mottle.inputs['Vector'])
    links.new(mottle.outputs['Fac'], patches.inputs['Value'])
    links.new(shade.outputs['Result'], light.inputs[0])
    links.new(patches.outputs['Result'], light.inputs[1])
    links.new(light.outputs[0], tint.inputs['Scale'])
    links.new(tint.outputs['Vector'], bsdf.inputs['Base Color'])
    links.new(position.outputs['Position'], stretch.inputs['Vector'])
    links.new(stretch.outputs['Vector'], hair.inputs['Vector'])
    links.new(hair.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


# Makes up for the bison's and buffalo's 0.95 size, so their eyes, already
# small on screen, keep their size.
BOVINE_EYE = 1 / 0.95


def bison(x, y):
    hide = animal_hide('Bison amber hide', (0.90, 0.38, 0.08), (1.0, 0.7, 0.35), 0.5)
    mane = animal_hide('Bison shaggy mane', (0.16, 0.05, 0.02), (1.0, 0.4, 0.1), 0.6,
                       shaggy=True)
    horn = material('Bison ivory horn', (0.95, 0.92, 0.82), 0.2, 0.15, coat=1.0,
                    rim=(1.0, 0.95, 0.8), rim_strength=1.5)
    eye = material('Bison ember eyes', (1.0, 0.2, 0.05), emission=(1.0, 0.25, 0.05),
                   strength=25.0)
    # Shoulder hump, tapering rump; head lowered for a charge. The body is
    # built 0.78 as wide as at first (`slim`), lean beside the heavier
    # Buffalo `B`.
    slim = 0.78
    soften(loft('Bison torso', x, y,
                [(along, w * slim, z, h) for along, w, z, h in
                 [(-0.42, 0.50, 0.50, 0.32), (-0.18, 0.60, 0.62, 0.42),
                  (0.10, 0.55, 0.58, 0.36), (0.45, 0.42, 0.47, 0.27),
                  (0.70, 0.30, 0.42, 0.20)]], hide), 0.09)
    # A modest shaggy hump: a few low-poly clumps over the shoulders and brow,
    # kept small so the bison does not look too strong.
    clumps = [(0, -0.28, 0.90, 0.25), (-0.22, -0.22, 0.84, 0.19), (0.22, -0.22, 0.84, 0.19),
              (0, -0.04, 0.86, 0.21), (0, -0.52, 0.76, 0.19)]
    for i, (dx, dy, z, r) in enumerate(clumps):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r * 0.85,
                                              location=(x + dx * slim, y + dy, z * 0.95),
                                              rotation=(i * 0.7, i * 1.3, i * 0.4))
        clump = finish(bpy.context.object, mane, False, 'Bison mane clump')
        clump.scale = (1.0, 1.1, 0.8)
    soften(loft('Bison lowered head', x, y,
                [(-0.92, 0.25, 0.34, 0.17), (-0.72, 0.34, 0.44, 0.24),
                 (-0.52, 0.34, 0.52, 0.25)], hide), 0.04)
    soften(loft('Bison muzzle', x, y,
                [(-0.98, 0.18, 0.30, 0.10), (-0.86, 0.22, 0.32, 0.13)], obsidian), 0.03)
    for side in (-1, 1):
        # Horns sweep outward, then hook up and forward.
        # Half-size horns, so they are not mistaken for the chimeras' swords.
        root = Vector((x + side * 0.30, y - 0.66, 0.66))
        horn_path = [(0.30, -0.66, 0.66), (0.56, -0.66, 0.68), (0.74, -0.70, 0.82),
                     (0.76, -0.80, 1.00), (0.66, -0.92, 1.12)]
        tube('Bison horn', [root + (Vector((x + side * px, y + py, pz)) - root) * 0.5
                            for px, py, pz in horn_path],
             [0.065, 0.055, 0.04, 0.025, 0], horn, sides=10, smooth=True)
        sphere('Bison eye', (x + side * 0.20, y - 0.86, 0.50),
               tuple(r * BOVINE_EYE for r in (0.055, 0.04, 0.035)), eye, 16)
        for dy in (-0.32, 0.50):
            block('Bison hoof', (x + side * 0.40 * slim, y + dy, 0.13), (0.17, 0.24, 0.24),
                  obsidian, 0.04)
    tube('Bison tail', [(x, y + 0.66, 0.55), (x + 0.06, y + 0.80, 0.48), (x + 0.10, y + 0.86, 0.30)],
         [0.05, 0.04, 0.07], mane, sides=6)


def buffalo(x, y):
    # A darker, browner resin than the Bison's amber, with near-black horns.
    hide = animal_hide('Buffalo dark chestnut hide', (0.34, 0.13, 0.07), (1.0, 0.6, 0.4), 0.6)
    # Matte horn: a glossy coat mirrored the key light as a white band on
    # the boss's top.
    horn = material('Buffalo black horn', (0.035, 0.03, 0.028), 0.0, 0.6, coat=0.1,
                    rim=(0.85, 0.8, 0.75), rim_strength=0.9)
    eye = material('Buffalo pale gold eyes', (1.0, 0.75, 0.2), emission=(1.0, 0.75, 0.2),
                   strength=12.0)
    # Broad, level back without a hump; the head is held out ahead on a
    # thick neck, unlike the Bison's lowered charge.
    soften(loft('Buffalo torso', x, y,
                [(-0.45, 0.46, 0.50, 0.28), (-0.20, 0.56, 0.52, 0.32),
                 (0.10, 0.56, 0.52, 0.32), (0.42, 0.52, 0.50, 0.29),
                 (0.66, 0.38, 0.47, 0.22)], hide), 0.09)
    soften(loft('Buffalo head', x, y,
                [(-1.00, 0.24, 0.46, 0.15), (-0.86, 0.32, 0.52, 0.20),
                 (-0.66, 0.36, 0.58, 0.24), (-0.46, 0.40, 0.60, 0.26)], hide), 0.04)
    soften(loft('Buffalo muzzle', x, y,
                [(-1.12, 0.20, 0.42, 0.09), (-1.00, 0.25, 0.45, 0.12)], obsidian), 0.03)
    # The horns' bases meet over the brow in a helmet-like boss: two
    # mounded halves with a shallow dip between them.
    for side in (-1, 1):
        sphere('Buffalo boss', (x + side * 0.17, y - 0.78, 0.80), (0.24, 0.16, 0.13), horn, 24)
    for side in (-1, 1):
        # Thick horns droop outward from the boss, then hook up and forward.
        horn_path = [(0.28, -0.78, 0.80), (0.48, -0.78, 0.74), (0.64, -0.77, 0.58),
                     (0.72, -0.84, 0.44), (0.74, -0.96, 0.50), (0.70, -1.05, 0.64)]
        tube('Buffalo horn', [(x + side * px, y + py, pz) for px, py, pz in horn_path],
             [0.15, 0.13, 0.105, 0.08, 0.055, 0], horn, sides=10, smooth=True)
        sphere('Buffalo eye', (x + side * 0.26, y - 0.92, 0.58),
               tuple(r * BOVINE_EYE for r in (0.055, 0.04, 0.035)), eye, 16)
        for dy in (-0.32, 0.46):
            block('Buffalo hoof', (x + side * 0.40, y + dy, 0.13), (0.24, 0.30, 0.26),
                  obsidian, 0.04)
    tube('Buffalo tail', [(x, y + 0.66, 0.60), (x + 0.04, y + 0.82, 0.50), (x + 0.07, y + 0.88, 0.32)],
         [0.04, 0.03, 0.06], hide, sides=6)


# A Dungeon Core shard is the core crystal's tip cut this far from its
# point, with this many uneven steps along each edge of its fracture face.
SHARD_CUT = 0.6
SHARD_EDGE_STEPS = 3
# Which way each variant's point lies, a little down: mostly away from the
# camera (positive y) so the fracture face turns toward it; the last points
# toward the camera, its point to the fore.
SHARD_POINTING = ((0.9, 0.35, -0.12), (0.55, 0.8, -0.15), (-0.9, 0.35, -0.12),
                  (0.9, 0.35, -0.12), (-0.55, 0.8, -0.15), (-0.75, -0.55, -0.1))
# Each variant's fracture face, (direction of its slant in degrees, the
# slant, the centre's dent); the first is the original, flat face.
SHARD_FRACTURES = ((0, 0.0, 0.06), (40, 0.35, 0.02), (150, 0.3, 0.1),
                   (250, 0.4, -0.02), (320, 0.25, 0.12), (290, 0.3, 0.04))
# Small chips round it: position from its centre and size, before scaling.
SHARD_CHIPS = ((-0.44, -0.10, 0.11), (-0.30, -0.33, 0.08), (0.06, -0.36, 0.095),
               (0.40, -0.24, 0.075), (-0.50, 0.18, 0.07))
# How far the Hurlhorn's head tilts down, snout first, against its body;
# negative raises it, so the face looks up from the lowered body.
HURLHORN_HEAD_TILT = math.radians(-8)
# How far its body tilts forward about the haunches, lowering its front.
HURLHORN_BODY_TILT = math.radians(14)
# How far each hind foot steps back (screen left) or forward (screen right).
HURLHORN_HIND_STRIDE = 0.12


def hurlhorn(x, y):
    """Stage 7 Hurlhorn (h): a wild boar with one great horn that sweeps
    forward and up from its brow like a scoop, to toss the player over
    itself. Near-black charcoal hide with a blue crest along the spine and a
    horn glowing yellow-green, so that even small and over the red strength
    disc it is not taken for the amber bison or the chestnut buffalo; low
    wedge-shaped body, heavy at the shoulders, on short legs."""
    hide = animal_hide('Hurlhorn charcoal bristle hide', (0.075, 0.075, 0.085),
                       (0.55, 0.7, 1.0), 0.7)
    crest = animal_hide('Hurlhorn blue crest', (0.06, 0.16, 0.55), (0.4, 0.65, 1.0), 0.9,
                        shaggy=True, light=1.4)
    brow_mat = animal_hide('Hurlhorn dark brows', (0.03, 0.03, 0.035), (0.55, 0.7, 1.0), 0.5,
                           shaggy=True)
    # The horn itself glows faintly yellow-green, its rune lines brighter.
    horn = material('Hurlhorn glowing horn', (0.80, 0.90, 0.55), 0.1, 0.3, coat=0.6,
                    emission=(0.6, 1.0, 0.2), strength=1.2,
                    rim=(0.85, 1.0, 0.6), rim_strength=1.5)
    tusk = material('Hurlhorn ivory tusk', (0.96, 0.94, 0.88), 0.1, 0.2, coat=0.8)
    snout = material('Hurlhorn snout', (0.30, 0.17, 0.16), 0.0, 0.45,
                     rim=(1.0, 0.7, 0.6), rim_strength=0.4)
    eye = material('Hurlhorn yellow-green eyes', (0.75, 1.0, 0.2), emission=(0.7, 1.0, 0.15),
                   strength=20.0)
    start = set(bpy.data.objects)
    # The whole body (all but the legs) tilts forward about the haunches.
    hips = Matrix.Translation((x, y + 0.42, 0.62))
    body_tilt = hips @ Matrix.Rotation(HURLHORN_BODY_TILT, 4, 'X') @ hips.inverted()
    # Wedge body: high, broad shoulders sloping down to a narrow rump,
    # raised (`lift`) on thick legs that show below it, unlike the bison's
    # and buffalo's hooves tucked under their bellies.
    lift = 0.14
    # Narrow body, 0.8 as wide as first built.
    slim = 0.8
    soften(loft('Hurlhorn torso', x, y,
                [(along, w * slim, z + lift, h) for along, w, z, h in
                 [(-0.44, 0.34, 0.52, 0.30), (-0.20, 0.42, 0.58, 0.38),
                  (0.10, 0.39, 0.53, 0.33), (0.40, 0.32, 0.47, 0.26),
                  (0.62, 0.22, 0.45, 0.17)]], hide), 0.09)
    # Long head tapering to the snout, held low.
    soften(loft('Hurlhorn head', x, y,
                [(along, w, z + lift, h) for along, w, z, h in
                 [(-1.06, 0.12, 0.36, 0.10), (-0.92, 0.17, 0.40, 0.15),
                  (-0.74, 0.25, 0.48, 0.22), (-0.54, 0.31, 0.55, 0.28)]], hide), 0.04)
    # The flat disc of the nose.
    cone('Hurlhorn nose', (x, y - 1.05, 0.36 + lift), (x, y - 1.12, 0.35 + lift), 0.12, 0.11, snout)
    for side in (-1, 1):
        sphere('Hurlhorn nostril', (x + side * 0.045, y - 1.125, 0.355 + lift),
               (0.025, 0.01, 0.03), obsidian, 12)
    # A dark crest of bristles along the spine, from the brow to mid-back.
    for i, (dy, z, r) in enumerate([(-0.62, 0.80, 0.13), (-0.44, 0.88, 0.16),
                                     (-0.24, 0.95, 0.18), (-0.02, 0.89, 0.16),
                                     (0.20, 0.80, 0.13), (0.38, 0.72, 0.10)]):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r,
                                              location=(x, y + dy, z + lift),
                                              rotation=(i * 0.7, i * 1.3, i * 0.4))
        clump = finish(bpy.context.object, crest, False, 'Hurlhorn crest clump')
        clump.scale = (0.6, 1.2, 0.9)
    # One great horn: out of the middle of the brow, forward, then curving
    # up until its point stands nearly upright, thick at the root.
    # Heights shrink to half in the 60-degree view, so it rises well above
    # the body to read as a horn.
    # Its curve is drawn long, then shrunk toward the root (`horn_length`).
    horn_root = Vector((x, y - 0.60, 0.70 + lift))
    horn_length = 0.4
    horn_size = 1.2
    horn_path = [horn_root + (Vector((x, y + py, pz + lift)) - horn_root) * horn_length
                 for py, pz in [(-0.60, 0.70), (-0.80, 0.82), (-0.96, 1.08), (-1.03, 1.40),
                                (-1.05, 1.68), (-1.02, 1.92)]]
    horn_radii = [r * horn_size for r in (0.15, 0.13, 0.105, 0.08, 0.045, 0.02)]
    tube('Hurlhorn horn', horn_path, horn_radii, horn, sides=14, smooth=True)
    # A slightly rounded point.
    sphere('Hurlhorn horn tip', horn_path[-1], (0.025, 0.025, 0.025), horn, 16)
    # Monstrous magic in the horn, like the golem's rune seams: three thin
    # glowing lines up its sides, evenly spaced round it (one at the front),
    # in the eyes' yellow-green.
    rune = material('Hurlhorn horn runes', (0.75, 1.0, 0.2), emission=(0.7, 1.0, 0.15),
                    strength=16.0)
    frames = []
    for i, point in enumerate(horn_path[:-1]):
        ahead = (horn_path[i + 1] - horn_path[max(i - 1, 0)]).normalized()
        normal = ahead.cross(Vector((1, 0, 0))).normalized()
        if normal.y > 0:
            normal = -normal
        frames.append((point, normal, normal.cross(ahead).normalized()))
    for k in range(3):
        a = 2 * math.pi * k / 3
        line = [point + (normal * math.cos(a) + across * math.sin(a)) * radius * 0.98
                for (point, normal, across), radius in zip(frames, horn_radii)]
        tube('Hurlhorn horn rune line', line, [0.026] * (len(line) - 1) + [0], rune,
             sides=6, smooth=True)
    for side in (-1, 1):
        # Small tusks from the lower jaw, curving up at the mouth's corners.
        tusk_root = Vector((x + side * 0.09, y - 0.92, 0.29 + lift))
        tube('Hurlhorn tusk', [tusk_root + (Vector((x + side * px, y + py, pz + lift)) - tusk_root) * 0.98
                               for px, py, pz in
                               [(0.09, -0.92, 0.29), (0.14, -0.98, 0.31),
                                (0.17, -1.01, 0.38), (0.168, -1.003, 0.46)]],
             [0.05, 0.042, 0.025, 0], tusk, sides=8, smooth=True)
        # Pointed ears laid back.
        cone('Hurlhorn ear', (x + side * 0.22, y - 0.56, 0.72 + lift),
             (x + side * 0.30, y - 0.46, 0.86 + lift), 0.07, 0.0, hide, vertices=8)
        sphere('Hurlhorn eye', (x + side * 0.17, y - 0.84, 0.52 + lift), (0.05, 0.035, 0.035),
               eye, 16)
        # Heavy brows slanting down toward the middle, for a scowl.
        block('Hurlhorn brow', (x + side * 0.15, y - 0.85, 0.59 + lift), (0.15, 0.07, 0.045),
              brow_mat, 0.015, rotation=(0, -side * 0.45, 0))
        # Muscular legs: a heavy shoulder or haunch swelling out of the body,
        # a bulging forearm or thigh, then a slimmer shank above the hoof,
        # melted together as metaballs so the knee does not pinch in.
        # The hind legs bend back at the hock; the forelegs reach forward
        # from the lowered shoulders, braced for a charge.
        for dy, hind in ((-0.32, False), (0.40, True)):
            # Set out past the narrow body's sides, so the muscles bulge from it.
            lx = side * 0.29
            muscle = Vector((x + lx, y + dy + (0.02 if hind else -0.02), 0.62))
            sphere('Hurlhorn haunch' if hind else 'Hurlhorn shoulder', muscle,
                   (0.15, 0.24 if hind else 0.21, 0.24), hide, 24)
            if hind:
                # Staggered, ready to spring: the hind leg at screen left
                # steps back and the one at screen right forward, each angled
                # more toward its foot.
                top = Vector((x + lx, y + dy, 0.62))
                stride = -side * HURLHORN_HIND_STRIDE
                path = [(pz, py + stride * (0.62 - pz) / 0.5, r) for pz, py, r in
                        [(0.62, 0.00, 0.15), (0.46, 0.05, 0.14), (0.32, 0.08, 0.085),
                         (0.24, 0.03, 0.06), (0.12, -0.01, 0.055)]]
                foot = -0.02 + stride
            else:
                # From where the shoulder ends up once the body tilts.
                top = body_tilt @ muscle
                path = [(top.z, 0.00, 0.15), (top.z - 0.12, -0.04, 0.13), (0.34, -0.09, 0.10),
                        (0.24, -0.13, 0.075), (0.12, -0.15, 0.06)]
                foot = -0.17
            points = [Vector((x + lx + side * 0.01, top.y + py, pz)) for pz, py, _ in path]
            radii = [r for _, _, r in path]
            balls = []
            for i in range(len(points) - 1):
                steps = max(2, round((points[i + 1] - points[i]).length / 0.025))
                for k in range(steps):
                    t = k / steps
                    # Ease the radius between points, so no step shows.
                    ease = t * t * (3 - 2 * t)
                    balls.append((points[i].lerp(points[i + 1], t),
                                  (radii[i] + (radii[i + 1] - radii[i]) * ease) / 0.6))
            balls.append((points[-1], radii[-1] / 0.6))
            metaball_mesh('Hurlhorn leg', balls, hide)
            block('Hurlhorn hoof', (x + lx + side * 0.01, top.y + foot, 0.06),
                  (0.13, 0.16, 0.12), obsidian, 0.035)
    # A thin tail ending in a tuft.
    tube('Hurlhorn tail', [(x, y + 0.64, 0.52 + lift), (x + 0.04, y + 0.76, 0.44 + lift),
                           (x + 0.06, y + 0.80, 0.30 + lift)],
         [0.03, 0.022, 0.05], crest, sides=6)
    # Turn the head (with its horn, tusks, eyes, brows and ears) about the
    # neck, so the boar glares up at the player from under its brows.
    head_parts = ('Hurlhorn head', 'Hurlhorn nose', 'Hurlhorn nostril', 'Hurlhorn horn',
                  'Hurlhorn tusk', 'Hurlhorn ear', 'Hurlhorn eye', 'Hurlhorn brow')
    neck = Matrix.Translation((x, y - 0.50, 0.55 + lift))
    tilt = neck @ Matrix.Rotation(HURLHORN_HEAD_TILT, 4, 'X') @ neck.inverted()
    for obj in set(bpy.data.objects) - start:
        if obj.name.startswith(head_parts):
            obj.matrix_world = tilt @ obj.matrix_world
    # Then lower the front of the body, head and all, for a fighting stance.
    for obj in set(bpy.data.objects) - start:
        if not obj.name.startswith(('Hurlhorn leg', 'Hurlhorn hoof')):
            obj.matrix_world = body_tilt @ obj.matrix_world

def core_shard(x, y, variant=0):
    """Stage 7 Dungeon Core shard: one of the six tips of the Stage 6 core's
    violet octahedron (build-dungeon-core.py), broken off as a square pyramid
    lying tilted on the floor, so that six of them would make the core
    again. Cloudy, nearly opaque violet without the core's glow; only its
    rough fracture face keeps a faint violet light. No pillars, eye or rays.

    The six variants differ in their fracture face (SHARD_FRACTURES: its
    roughness, slant and dent) and in where their chips lie."""
    crystal = material('Shard cloudy violet', (0.22, 0.08, 0.42), 0.15, 0.25, coat=0.8,
                       rim=(0.6, 0.35, 1.0), rim_strength=0.35)
    fracture = material('Shard fracture face', (0.30, 0.15, 0.48), 0.0, 0.7,
                        emission=(0.55, 0.2, 1.0), strength=0.25)
    rng = random.Random(7 + variant)
    slant_angle, slant, dent = SHARD_FRACTURES[variant]
    slant_x = math.cos(math.radians(slant_angle)) * slant
    slant_y = math.sin(math.radians(slant_angle)) * slant
    # The tip of a regular octahedron as wide as the core's crystal (half
    # width 0.62; the core's own is taller, but its sharp tip looked too
    # pointed here), broken off SHARD_CUT of the way from its point, apex
    # along +z.
    length = half = 0.62 * SHARD_CUT
    corners = [(half, 0), (0, half), (-half, 0), (0, -half)]
    rim = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        for k in range(SHARD_EDGE_STEPS):
            t = k / SHARD_EDGE_STEPS
            px, py = ax + (bx - ax) * t, ay + (by - ay) * t
            rim.append((px, py, rng.uniform(-0.05, 0.05) + slant_x * px + slant_y * py))
    # The fracture face: a jagged fan round a dented centre, slanted.
    vertices = rim + [(0.0, 0.0, length), (rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), dent)]
    apex, centre = len(rim), len(rim) + 1
    n = len(rim)
    faces = [(i, (i + 1) % n, apex) for i in range(n)]
    faces += [(centre, (i + 1) % n, i) for i in range(n)]
    # Fallen on its side, the point away from the camera (toward screen
    # right, left or the back) and a little down, so the fracture face
    # turns toward the camera.
    turn = Vector((0, 0, 1)).rotation_difference(
        Vector(SHARD_POINTING[variant]).normalized()).to_matrix().to_4x4()
    placed = [turn @ Vector(v) for v in vertices]
    # Centred on the cell, resting on the floor.
    mid = Vector(((min(v.x for v in placed) + max(v.x for v in placed)) / 2,
                  (min(v.y for v in placed) + max(v.y for v in placed)) / 2,
                  min(v.z for v in placed)))
    placed = [(x + v.x - mid.x, y + v.y - mid.y, v.z - mid.z) for v in placed]
    obj = mesh_object('Core shard', placed, faces, crystal, False)
    obj.data.materials.append(fracture)
    for face in obj.data.polygons:
        face.material_index = 1 if centre in face.vertices else 0
    # A few small chips of the same crystal scattered round it, mostly in
    # front of the fracture face: uneven tetrahedra lying on the floor.
    scatter = random.Random(variant)
    for cx, cy, size in SHARD_CHIPS:
        if variant:
            cx += scatter.uniform(-0.12, 0.12)
            cy += scatter.uniform(-0.1, 0.1)
            size *= scatter.uniform(0.8, 1.2)
        chip = [Vector((-0.8, -0.5, 0)), Vector((0.9, -0.4, 0)), Vector((0, 0.9, 0)),
                Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0.7, 1.1)))]
        chip = [Matrix.Rotation(rng.uniform(0, 2 * math.pi), 3, 'Z') @ v for v in chip]
        mesh_object('Core shard chip', [(x + cx + v.x * size, y + cy + v.y * size, v.z * size)
                                        for v in chip],
                    [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)], crystal, False)


def amphibian_skin(name, color, spot, spots=6.0, transmission=0.15, rim=None,
                   rim_strength=0.0):
    """Moist amphibian skin: smooth and wet-looking under a glossy coat, a
    little light scattering beneath the surface, dark round spots like a
    poison frog's or a salamander's (`spot` is a darker shade of `color`,
    not black). No bumpy grain: on the flat facets it glittered like
    sandpaper in the reflected lights."""
    mat = material(name, color, transmission, 0.25, rim=rim, rim_strength=rim_strength,
                   coat=1.0)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Coat Roughness'].default_value = 0.05
    bsdf.inputs['Subsurface Weight'].default_value = 0.2
    bsdf.inputs['Subsurface Radius'].default_value = (0.1, 0.05, 0.03)
    coords = nodes.new('ShaderNodeTexCoord')
    cells = nodes.new('ShaderNodeTexVoronoi')
    cells.inputs['Scale'].default_value = spots
    cells.inputs['Randomness'].default_value = 0.9
    # Spots where the distance to a cell's centre is small, softly edged.
    ramp = nodes.new('ShaderNodeMapRange')
    ramp.inputs['From Min'].default_value = 0.22
    ramp.inputs['From Max'].default_value = 0.30
    mix = nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.inputs['A'].default_value = (*spot, 1)
    mix.inputs['B'].default_value = (*color, 1)
    links.new(coords.outputs['Object'], cells.inputs['Vector'])
    links.new(cells.outputs['Distance'], ramp.inputs['Value'])
    links.new(ramp.outputs['Result'], mix.inputs['Factor'])
    links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])
    return mat


def dragon(x, y):
    # Deep cobalt like the wyrm's sapphire, but as wet amphibian skin with
    # darker blue spots instead of dry scales.
    scales = amphibian_skin('Dragon cobalt skin', (0.015, 0.07, 0.32), (0.006, 0.03, 0.15),
                            rim=(0.4, 0.8, 1.0), rim_strength=0.6)
    belly = material('Dragon pale crest', (0.45, 0.65, 0.90), 0.3, 0.2,
                     rim=(0.7, 0.9, 1.0), rim_strength=0.8)
    eye = material('Dragon gold eyes', (1.0, 0.8, 0.1), emission=(1.0, 0.75, 0.1),
                   strength=25.0)
    # One continuous body, snout to a sinuous tail, in small triangular
    # facets so the wet skin does not turn it into a soft round toy.
    spine = [(0.00, -1.00, 0.26), (0.00, -0.86, 0.30), (0.00, -0.68, 0.34), (0.02, -0.50, 0.33),
             (0.03, -0.28, 0.36), (0.01, 0.02, 0.37), (-0.05, 0.30, 0.33), (-0.15, 0.55, 0.27),
             (-0.14, 0.78, 0.21), (0.04, 0.96, 0.16), (0.26, 1.04, 0.12), (0.40, 1.04, 0.10)]
    radii = [(0.08, 0.05), (0.17, 0.10), (0.22, 0.14), (0.17, 0.12), (0.31, 0.19), (0.34, 0.21),
             (0.27, 0.17), (0.17, 0.12), (0.11, 0.08), (0.07, 0.05), (0.035, 0.03), 0]
    # The head (the first three spine points, the brows and where the eyes
    # sit) is 1.1 times as large about the neck, so the face does not look
    # weak beside the boss dragon's, and raised 15 degrees there so it does
    # not lie flat on the ground like a crocodile's; the eyes keep their size.
    head_scale, neck = 1.1, Vector(spine[3])
    head_lift = Matrix.Rotation(-math.radians(15), 3, 'X')

    def face(px, py, pz):
        p = neck + head_lift @ ((Vector((px, py, pz)) - neck) * head_scale)
        return (x + p.x, y + p.y, p.z)

    spine = [face(*p) for p in spine[:3]] + [(x + px, y + py, pz) for px, py, pz in spine[3:]]
    radii = [(a * head_scale, b * head_scale) for a, b in radii[:3]] + radii[3:]
    triangle_facets(tube('Dragon body', spine, radii,
                         scales, sides=8, twist=math.pi / 8))
    for side in (-1, 1):
        # Brow ridge over each glowing eye gives a scowl.
        cone('Dragon brow', face(side * 0.08, -0.78, 0.45), face(side * 0.24, -0.62, 0.50),
             0.05 * head_scale, 0, belly, 5, False)
        sphere('Dragon eye', face(side * 0.15, -0.76, 0.42), (0.05, 0.045, 0.035), eye, 16)
        for dy, back in ((-0.24, -0.16), (0.24, 0.12)):
            # Rooted inside the body and splayed less than before; the
            # extra points keep the subdivided leg from bowing into an arc.
            hip = Vector((x + side * 0.12, y + dy, 0.34))
            knee = Vector((x + side * 0.42, y + dy + back * 0.3, 0.36))
            foot = Vector((x + side * 0.50, y + dy + back, 0.08))
            triangle_facets(tube('Dragon splayed leg',
                                 [hip, hip.lerp(knee, 0.5), knee, knee.lerp(foot, 0.5), foot],
                                 [0.12, 0.105, 0.09, 0.08, 0.07], scales, sides=6))
            foot = tuple(foot)
            sphere('Dragon foot', foot, (0.10, 0.12, 0.05), scales, 12, False)
    # A low crest along the spine, kept as a single smooth fin.
    crest = [(px, py, pz + rz) for (px, py, pz), r in zip(spine[3:9], radii[3:9])
             for rz in [r[1] + 0.02]]
    tube('Dragon dorsal crest', crest, [(0.025, 0.05)] * len(crest), belly, sides=4)


def chimera_sword_materials(cursed):
    """Blade and hilt of the chimeras' swords: pale glowing steel and gold
    for the chimera's, black steel glowing red and iron for the cursed one."""
    if cursed:
        steel = material('Cursed sword black steel', (0.04, 0.03, 0.04), 0.0, 0.15,
                         emission=(0.9, 0.05, 0.02), strength=0.6, metallic=0.6,
                         rim=(1.0, 0.15, 0.05), rim_strength=4.0)
        hilt = material('Cursed sword iron hilt', (0.25, 0.22, 0.24), roughness=0.3,
                        metallic=1.0)
    else:
        steel = material('Chimera sword steel', (0.85, 0.92, 1.0), 0.3, 0.08,
                         emission=(0.7, 0.85, 1.0), strength=0.8, metallic=0.5,
                         rim=(0.9, 0.95, 1.0), rim_strength=1.5)
        hilt = material('Chimera sword hilt', (1.0, 0.68, 0.18), roughness=0.25, metallic=1.0)
    return steel, hilt


def chimera_blade(name, base, tip, width, steel):
    """A flat blade narrowing steadily from `base` to a sharp point at `tip`,
    an acute isosceles triangle seen from above."""
    return tube(name, [base, tip], [(width, width * 0.2), 0], steel, sides=4)


def chimera(x, y, cursed=False):
    if cursed:
        # Rare chimera with the cursed sword: ash-grey lion, black mane with
        # ember edges, bone-white serpent, and a black blade glowing red.
        # Brighter than the bison's hide, so the glossy serpent tail does not
        # outshine the lion.
        hide = animal_hide('Rare chimera ash hide', (0.30, 0.32, 0.38), (0.75, 0.80, 0.95), 0.6,
                           light=1.4)
        mane = animal_hide('Rare chimera black mane', (0.03, 0.02, 0.03), (1.0, 0.18, 0.05), 1.6,
                           shaggy=True, light=1.4)
        snake = material('Rare chimera bone serpent', (0.76, 0.68, 0.54), roughness=0.72)
        bands = material('Rare chimera serpent bands', (0.10, 0.055, 0.09), roughness=0.75)
        snake_eye = material('Rare chimera snake eyes', (1.0, 0.1, 0.05),
                             emission=(1.0, 0.1, 0.05), strength=8.0)
    else:
        hide = animal_hide('Chimera golden lion hide', (0.95, 0.66, 0.18), (1.0, 0.85, 0.45), 0.5,
                           light=1.4)
        mane = animal_hide('Chimera crimson mane', (0.62, 0.05, 0.04), (1.0, 0.25, 0.1), 0.6,
                           shaggy=True, light=1.4)
        snake = material('Chimera serpent tail', (0.025, 0.48, 0.19), roughness=0.72)
        bands = material('Chimera serpent bands', (0.006, 0.065, 0.045), roughness=0.75)
        snake_eye = material('Chimera snake eyes', (1.0, 0.9, 0.1), emission=(1.0, 0.85, 0.1),
                             strength=6.0)
    steel, hilt = chimera_sword_materials(cursed)
    tongue = material('Chimera snake tongue', (1.0, 0.1, 0.15), emission=(1.0, 0.1, 0.15),
                      strength=2.0)
    eye = material('Chimera ember eyes', (1.0, 0.3, 0.05), emission=(1.0, 0.3, 0.05),
                   strength=6.0)
    # Lion: small body, maned head, sword carried crosswise in the jaws.
    soften(loft('Chimera lion torso', x, y,
                [(-0.40, 0.26, 0.42, 0.17), (-0.16, 0.28, 0.43, 0.18),
                 (0.14, 0.23, 0.40, 0.15), (0.32, 0.17, 0.37, 0.12)], hide), 0.05)
    soften(loft('Chimera lion head', x, y,
                [(-0.92, 0.14, 0.50, 0.09), (-0.80, 0.22, 0.56, 0.14),
                 (-0.56, 0.25, 0.62, 0.18)], hide), 0.04)
    sphere('Chimera nose', (x, y - 0.93, 0.55), (0.06, 0.04, 0.04), obsidian, 12)
    # Full mane: two rings of clumps framing the face.
    for ring, (dy, radius, size) in enumerate(((-0.52, 0.34, 0.15), (-0.40, 0.30, 0.17))):
        for i in range(12):
            a = math.pi * (-0.15 + 1.3 * i / 11)
            bpy.ops.mesh.primitive_ico_sphere_add(
                subdivisions=1, radius=size,
                location=(x + radius * math.cos(a), y + dy, 0.60 + radius * math.sin(a)),
                rotation=(i * 0.9, i * 0.5 + ring, 0))
            finish(bpy.context.object, mane, False, 'Chimera mane clump')
    # Flat blade so its broad face shows from above, tapering to a point.
    chimera_blade('Chimera sword blade', (x - 0.20, y - 0.88, 0.50), (x - 0.80, y - 0.88, 0.50),
                  0.085, steel)
    tube('Chimera sword guard', [(x - 0.18, y - 0.88, 0.40), (x - 0.18, y - 0.88, 0.62)],
         [0.03, 0.03], hilt, sides=6)
    tube('Chimera sword grip', [(x - 0.17, y - 0.88, 0.50), (x + 0.20, y - 0.88, 0.50)],
         [0.025, 0.025], hilt, sides=6)
    sphere('Chimera sword pommel', (x + 0.23, y - 0.88, 0.50), (0.045, 0.045, 0.045), hilt, 12)
    for side in (-1, 1):
        sphere('Chimera lion eye', (x + side * 0.11, y - 0.82, 0.66), (0.04, 0.03, 0.03), eye, 12)
        for dy in (-0.28, 0.22):
            foot = (x + side * 0.23, y + dy - 0.05, 0.06)
            tube('Chimera leg', [(x + side * 0.18, y + dy, 0.36), foot], [0.09, 0.07], hide, sides=6)
            sphere('Chimera paw', foot, (0.08, 0.09, 0.045), hide, 12, False)
    # Curve out from the top of the rump, then double back over the lion.
    def head(px, py, pz):
        return (x + px, y + py - 0.096, pz + 0.024)

    tail = tube('Chimera serpent tail',
                [head(*p) for p in [
                    (0, 0.24, 0.42), (0.08, 0.34, 0.58), (0.21, 0.41, 0.65),
                    (0.29, 0.49, 0.70), (0.31, 0.61, 0.76), (0.25, 0.69, 0.81),
                    (0.13, 0.73, 0.85), (0.04, 0.73, 0.87), (-0.10, 0.71, 0.90),
                    (-0.18, 0.68, 0.94), (-0.29, 0.60, 1.03), (-0.32, 0.53, 1.07),
                    (-0.32, 0.40, 1.10)]],
                [0.14, 0.115, 0.095, 0.09, 0.10, 0.105, 0.11, 0.105, 0.09,
                 0.08, 0.072, 0.075, 0.095], snake, sides=8, twist=math.pi / 8)
    tail.data.materials.append(bands)
    # The first face caps the root. Each subsequent ring spans eight faces.
    for i in (2, 4, 6, 8, 10):
        for face in tail.data.polygons[1 + i * 8:1 + (i + 1) * 8]:
            face.material_index = 1
    triangle_facets(tail)
    triangle_facets(tube('Chimera snake head', [head(-0.32, 0.44, 1.10), head(-0.32, 0.42, 1.10),
                                                head(-0.29, 0.24, 1.10), head(-0.275, 0.13, 1.07),
                                                head(-0.27, 0.08, 1.06)],
                         [(0.12, 0.06), (0.165, 0.088), (0.132, 0.077), (0.08, 0.05), 0], snake,
                         sides=8, twist=math.pi / 8))
    fork = head(-0.26, -0.02, 1.02)
    tube('Chimera snake tongue', [head(-0.27, 0.14, 1.05), fork],
         [0.018, 0.014], tongue, sides=5)
    for side in (-1, 1):
        tube('Chimera forked tongue', [fork, head(-0.26 + side * 0.05, -0.11, 1.01)],
             [0.015, 0], tongue, sides=5)
        sphere('Chimera snake eye socket', head(-0.29 + side * 0.08, 0.26, 1.15),
               (0.052, 0.063, 0.032), bands, 12)
        sphere('Chimera snake eye', head(-0.29 + side * 0.08, 0.26, 1.16),
               (0.035, 0.035, 0.03), snake_eye, 12)

def gilded_bronze(name):
    """Blackened bronze in low relief with its raised ornament gilded: a
    swirling pattern as bump, gold where it stands high and dark in the
    recesses between."""
    # Not fully metallic, so the faces turned from the lights do not mirror
    # the dark studio and go black.
    mat = material(name, (0.08, 0.06, 0.04), roughness=0.5, metallic=0.65,
                   rim=(1.0, 0.8, 0.5), rim_strength=0.25)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    coords = nodes.new('ShaderNodeTexCoord')
    pattern = nodes.new('ShaderNodeTexMagic')
    pattern.turbulence_depth = 2
    pattern.inputs['Scale'].default_value = 15.0
    pattern.inputs['Distortion'].default_value = 2.2
    gray = nodes.new('ShaderNodeRGBToBW')
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.3
    bump.inputs['Distance'].default_value = 0.02
    raised = nodes.new('ShaderNodeMapRange')
    raised.inputs['From Min'].default_value = 0.45
    raised.inputs['From Max'].default_value = 0.6
    color = nodes.new('ShaderNodeMix')
    color.data_type = 'RGBA'
    # Color sockets by index: the float and vector ones share their names.
    color.inputs[6].default_value = (0.30, 0.22, 0.14, 1)
    color.inputs[7].default_value = (0.70, 0.47, 0.17, 1)
    rough = nodes.new('ShaderNodeMapRange')
    rough.inputs['To Min'].default_value = 0.6
    rough.inputs['To Max'].default_value = 0.35
    links.new(coords.outputs['Object'], pattern.inputs['Vector'])
    links.new(pattern.outputs['Color'], gray.inputs['Color'])
    links.new(gray.outputs['Val'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(gray.outputs['Val'], raised.inputs['Value'])
    links.new(raised.outputs['Result'], color.inputs['Factor'])
    links.new(color.outputs[2], bsdf.inputs['Base Color'])
    links.new(raised.outputs['Result'], rough.inputs['Value'])
    links.new(rough.outputs['Result'], bsdf.inputs['Roughness'])
    return mat


def treasure(x, y, mimic=False, toy=False):
    """Treasure chest (T), or with `mimic` the revealed Mimic (M), a kind of
    golem: the chest's straps in the golem's dark basalt and slate, its lid
    only slightly open on a black inside where two round amber lights glow,
    and no lock. It stands raised on four pointed legs
    like a starfish's arms, growing from the box's corners, and has a small
    three-fingered hand like a newt's on each end.

    With `toy`, the toy chest of the Stage 5 training room (T-toy): the
    mimic's shape without its legs and hands, with the chest's lock and hasp,
    in painted tin like a tin toy, bright red with yellow straps, holding
    chunky toy coins.

    The treasure chest itself is blackened bronze with gilded relief: four
    wide flat gold straps over the lid and box, the end ones reaching round
    onto the end faces, gold trims along the edges with rivets on the lid's,
    a diamond lock plate under a hasp, and a ring handle on each end.
    """
    ornate = not (mimic or toy)
    start = set(bpy.data.objects)
    if mimic:
        # Rougher and with a weaker rim than the golem's own stone, as the
        # chest's broad smooth faces would otherwise shine pale grey.
        wood = material('Mimic basalt', (0.08, 0.08, 0.10), 0.05, 0.75,
                        rim=(0.55, 0.65, 0.85), rim_strength=0.5)
        gold = material('Mimic slate bands', (0.20, 0.19, 0.22), 0.05, 0.65,
                        rim=(0.65, 0.70, 0.90), rim_strength=0.5)
        gem = material('Mimic amber rune', (1.0, 0.6, 0.1), emission=(1.0, 0.55, 0.08),
                       strength=6.0)
        # The eyes glow but light nothing, and the black inside reflects no
        # light either, so it stays black instead of a grainy grey.
        gem.cycles.emission_sampling = 'NONE'
        dark = material('Mimic black inside', (0.0, 0.0, 0.005), roughness=1.0)
        dark.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 0.0
        block('Mimic black inside', (x, y, 0.47), (0.86, 0.54, 0.06), dark, 0.02)
        # Two round amber lights peering out from the dark, set toward the
        # front so they show under the lid's raised edge.
        for side in (-1, 1):
            sphere('Mimic glowing eye', (x + side * 0.15, y - 0.16, 0.53), (0.05, 0.035, 0.035),
                   gem, 16)
    elif toy:
        # Painted tin: a metal under a glossy coat of paint.
        wood = material('Toy chest red painted tin', (0.80, 0.07, 0.03), 0.0, 0.35,
                        rim=(1.0, 0.55, 0.4), rim_strength=0.3, metallic=0.6, coat=0.6)
        gold = material('Toy chest yellow painted tin', (1.0, 0.60, 0.07), 0.0, 0.35,
                        rim=(1.0, 0.85, 0.45), rim_strength=0.25, metallic=0.6, coat=0.6)
        # A softer glow that does not light the painted tin around it, which
        # it otherwise lit too brightly.
        light = material('Toy chest glow', (1.0, 0.8, 0.3), emission=(1.0, 0.72, 0.2),
                         strength=1.0)
        light.cycles.emission_sampling = 'NONE'
        gem = material('Toy chest red button', (0.9, 0.04, 0.05), 0.0, 0.25,
                       emission=(1.0, 0.1, 0.1), strength=0.4, coat=0.6)
        face = material('Toy coin face', (1.0, 0.78, 0.22), 0.0, 0.3, coat=0.3)
        block('Toy chest glow', (x, y, 0.47), (0.86, 0.54, 0.06), light, 0.02)
        # Chunky plastic coins, each with a raised lighter face.
        for i, (dx, dy) in enumerate(((-0.24, -0.08), (0.02, 0.10), (0.25, -0.03),
                                      (-0.06, -0.15), (0.16, 0.12))):
            tilt = (0.3 * (i - 2), 0.2 * (i - 1), 0)
            for radius, depth, z, mat, name in ((0.085, 0.05, 0.52, gold, 'Toy coin'),
                                                (0.06, 0.012, 0.548, face, 'Toy coin face')):
                bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=radius, depth=depth,
                                                    location=(x + dx, y + dy, z),
                                                    rotation=tilt)
                coin = finish(bpy.context.object, mat, True, name)
                bevel = coin.modifiers.new('Rounded rim', 'BEVEL')
                bevel.width = 0.012
                bevel.segments = 2
    else:
        wood = gilded_bronze('Chest gilded bronze')
        gold = material('Chest antique gold', (0.88, 0.60, 0.22), roughness=0.3, metallic=1.0)
        light = material('Chest treasure glow', (1.0, 0.8, 0.3), emission=(1.0, 0.72, 0.2),
                         strength=3.0)
        gem = material('Chest ruby', (1.0, 0.08, 0.12), 0.8, 0.02,
                       emission=(1.0, 0.1, 0.1), strength=1.5, coat=1.0)
        # Gold glow inside the unlocked chest, with a few coins on the pile.
        block('Chest treasure glow', (x, y, 0.47), (0.86, 0.54, 0.06), light, 0.02)
        for i, (dx, dy) in enumerate(((-0.22, -0.08), (0.05, 0.10), (0.24, -0.04),
                                      (-0.04, -0.14))):
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.07, depth=0.02,
                                                location=(x + dx, y + dy, 0.515),
                                                rotation=(0.3 * (i - 1.5), 0.2 * i, 0))
            finish(bpy.context.object, gold, True, 'Chest gold coin')
    block('Chest box', (x, y, 0.27), (1.0, 0.66, 0.46), wood, 0.05)
    # Rounded lid: a half cylinder along the box, flat underneath, so it
    # stays a half circle seen from the side when tilted open.
    def half_cylinder(name, dx, radius, length, mat):
        segments, verts = 24, []
        for end in (-0.5, 0.5):
            for k in range(segments + 1):
                a = math.pi * k / segments
                verts.append((x + dx + end * length, y + radius * math.cos(a),
                              0.50 + 0.75 * radius * math.sin(a)))
        n = segments + 1
        faces = [(k, k + 1, n + k + 1, n + k) for k in range(segments)]
        faces += [tuple(reversed(range(n))), tuple(range(n, 2 * n)), (0, n, 2 * n - 1, n - 1)]
        return mesh_object(name, verts, faces, mat, True)

    lid = half_cylinder('Chest rounded lid', 0, 0.33, 0.98, wood)
    bevel = lid.modifiers.new('Soft lid rims', 'BEVEL')
    bevel.width = 0.03
    bevel.segments = 3
    # Bands wrap only the outside: a hollow half ring over the lid, and a
    # plate on the box's front and back, so none crosses the opening.
    def band_arc(name, dx, inner, outer, width, mat):
        segments, verts = 24, []
        for k in range(segments + 1):
            a = math.pi * k / segments
            for r in (outer, inner):
                for end in (-0.5, 0.5):
                    verts.append((x + dx + end * width, y + r * math.cos(a),
                                  0.50 + 0.75 * r * math.sin(a)))
        faces = []
        for k in range(segments):
            o0, i0, o1, i1 = 4 * k, 4 * k + 2, 4 * k + 4, 4 * k + 6
            faces += [(o0, o0 + 1, o1 + 1, o1), (i0, i1, i1 + 1, i0 + 1),
                      (o0, o1, i1, i0), (o0 + 1, i0 + 1, i1 + 1, o1 + 1)]
        last = 4 * segments
        faces += [(0, 2, 3, 1), (last, last + 1, last + 3, last + 2)]
        arc = mesh_object(name, verts, faces, mat, True)
        # Flat plates: smooth only along the curve, sharp at the edges.
        auto_smooth(arc.data, math.radians(30))
        return arc

    lid_parts = [lid]
    # Wide flat straps, two at the ends reaching the end faces and two
    # between, with the middle left open for the lock.
    bands, band_width = (-0.43, -0.18, 0.18, 0.43), 0.14
    plate = 0.015
    for dx in bands:
        lid_parts.append(band_arc('Chest lid band', dx, 0.35 - plate * 0.83, 0.35, band_width,
                                  gold))
        # End straps on the box run on round the corner onto the end face.
        end = abs(dx) > 0.4
        box_dx, box_width = (dx + math.copysign(0.015, dx), band_width + 0.03) if end else (dx, band_width)
        for side in (-1, 1):
            block('Chest box band', (x + box_dx, y + side * (0.35 - plate / 2), 0.27),
                  (box_width, plate, 0.47), gold, plate / 2)
            if end:
                block('Chest box band', (x + math.copysign(0.5 + plate / 2, dx), y + side * 0.28,
                                         0.27), (plate, 0.14, 0.47), gold, plate / 2)
    # The end straps continue as a flat half ring over each end face.
    for dx in (-0.497, 0.497):
        lid_parts.append(band_arc('Chest lid end plate', dx, 0.20, 0.35, 0.007, gold))
    if not mimic:
        lid_parts.append(block('Chest hasp', (x, y - 0.345, 0.47), (0.07, 0.025, 0.14), gold,
                               0.01))
    if ornate:
        def rivet(pos, flat):
            return sphere('Chest rivet', pos, tuple(0.012 if i == flat else 0.024
                                                    for i in range(3)), gold, 16)
        # Lid: rivets along the end plates and a trim along the front edge.
        for dx in (-0.497, 0.497):
            for a in (0.15, 0.3, 0.5, 0.7, 0.85):
                a *= math.pi
                lid_parts.append(sphere('Chest rivet', (x + dx * 1.02, y + 0.275 * math.cos(a),
                                                        0.50 + 0.75 * 0.275 * math.sin(a)),
                                        (0.012, 0.022, 0.022), gold, 16))
        lid_parts.append(block('Chest lid edge trim', (x, y - 0.33, 0.515),
                               (0.98, 0.04, 0.035), gold, 0.01))
        for dx in (-0.305, 0.305):
            lid_parts.append(rivet((x + dx, y - 0.352, 0.515), 1))
        # Box: trims along the top and bottom edges of every face, and a ring
        # handle on each end.
        for side in (-1, 1):
            for z in (0.075, 0.475):
                block('Chest rim trim', (x, y + side * (0.33 + plate / 2), z), (1.0, plate, 0.05),
                      gold, plate / 2)
                block('Chest rim trim', (x + side * (0.5 + plate / 2), y, z), (plate, 0.66, 0.05),
                      gold, plate / 2)
            block('Chest handle mount', (x + side * 0.53, y, 0.36), (0.02, 0.07, 0.05), gold, 0.008)
            bpy.ops.mesh.primitive_torus_add(major_radius=0.075, minor_radius=0.014,
                                             location=(x + side * 0.545, y, 0.29),
                                             rotation=(0, math.pi / 2, 0))
            finish(bpy.context.object, gold, True, 'Chest ring handle')
    bpy.context.view_layer.update()
    hinge = Matrix.Translation((x, y + 0.33, 0.50))
    # Both lids are open only a little, on the treasure's glow or the
    # mimic's black inside.
    opening = hinge @ Matrix.Rotation(-0.50, 4, 'X') @ hinge.inverted()
    for part in lid_parts:
        part.matrix_world = opening @ part.matrix_world
    if not mimic:  # the mimic has no lock
        block('Chest lock plate', (x, y - 0.345, 0.32), (0.15, 0.03, 0.15), gold, 0.02,
              (0, math.pi / 4, 0))
        sphere('Chest ruby', (x, y - 0.367, 0.32), (0.05, 0.03, 0.05), gem, 16, False)
    if mimic:
        # Raised on four legs like a starfish's arms: thick where they grow
        # from the box's bottom corners, arching out and down to sharp tips.
        lift = 0.06
        bpy.context.view_layer.update()  # matrix_world of the newest parts
        for obj in set(bpy.data.objects) - start:
            obj.matrix_world = Matrix.Translation((0, 0, lift)) @ obj.matrix_world
        for sx in (-1, 1):
            for sy in (-1, 1):
                root = Vector((x + sx * 0.42, y + sy * 0.26, 0.10))
                tube('Mimic starfish leg',
                     [tuple(root + Vector((sx * dx, sy * dy, dz)))
                      for dx, dy, dz in ((0, 0, 0), (0.06, 0.05, -0.01), (0.11, 0.09, -0.045),
                                         (0.145, 0.12, -0.08), (0.17, 0.14, -0.10))],
                     [0.06, 0.048, 0.033, 0.015, 0], wood, sides=16, smooth=True, flat=0.6)
        # A small newt's hand on each end, where the chest has its ring: a
        # short arm, a palm and three splayed fingers with round tips.
        for sx in (-1, 1):
            palm = Vector((x + sx * 0.66, y - 0.03, lift + 0.21))
            tube('Mimic arm', [(x + sx * 0.49, y, lift + 0.31), tuple(palm)], [0.055, 0.045],
                 wood, sides=12, smooth=True)
            sphere('Mimic palm', tuple(palm), (0.07, 0.07, 0.04), wood, 16)
            for k in (-1, 0, 1):
                tip = palm + Vector((sx * 0.12, k * 0.09, -0.05 + 0.015 * abs(k)))
                tube('Mimic finger', [tuple(palm), tuple(tip)], [0.026, 0.02], wood, sides=10,
                     smooth=True)
                sphere('Mimic finger pad', tuple(tip), (0.032, 0.032, 0.024), wood, 12)


def great_dragon(x, y, fire=False):
    if fire:
        # Fire drake: crimson scales, molten belly, glowing orange wings,
        # obsidian horns and talons, and embers in the open jaw.
        scales = material('Drake crimson scales', (0.80, 0.08, 0.03), 0.45, 0.2,
                          rim=(1.0, 0.55, 0.2), rim_strength=1.6, coat=0.8)
        belly = material('Drake molten belly', (1.0, 0.55, 0.08), 0.3, 0.2,
                         emission=(1.0, 0.4, 0.05), strength=0.4,
                         rim=(1.0, 0.8, 0.4), rim_strength=0.8)
        wing = material('Drake wing membrane', (0.95, 0.22, 0.03), 0.7, 0.2,
                        emission=(1.0, 0.25, 0.02), strength=0.3,
                        rim=(1.0, 0.75, 0.3), rim_strength=1.2)
        gold = material('Drake obsidian horns', (0.02, 0.02, 0.025), roughness=0.15,
                        coat=1.0, rim=(1.0, 0.45, 0.1), rim_strength=1.5)
        eye = material('Drake yellow eyes', (1.0, 0.9, 0.2), emission=(1.0, 0.85, 0.2),
                       strength=6.0)
        ember = material('Drake jaw embers', (1.0, 0.6, 0.1), emission=(1.0, 0.5, 0.05),
                         strength=4.0)
        sphere('Drake jaw ember', (x, y - 0.86, 0.73), (0.04, 0.06, 0.025), ember, 16)
    else:
        # Komodo-dragon olive-bronze hide, apart from the fairies' green.
        scales = material('Dragon olive-bronze scales', (0.15, 0.14, 0.07), 0.25, 0.3,
                          rim=(0.65, 0.60, 0.40), rim_strength=1.0, coat=0.8)
        belly = material('Dragon dusky ochre belly', (0.46, 0.38, 0.22), 0.25, 0.3,
                         rim=(0.85, 0.75, 0.5), rim_strength=0.6)
        wing = material('Dragon wing membrane', (0.30, 0.22, 0.09), 0.6, 0.3,
                        emission=(0.35, 0.18, 0.04), strength=0.15,
                        rim=(0.80, 0.65, 0.35), rim_strength=0.9)
        gold = material('Dragon gold horns', (1.0, 0.72, 0.22), roughness=0.2, metallic=1.0)
        eye = material('Dragon fire eyes', (1.0, 0.35, 0.05), emission=(1.0, 0.35, 0.05),
                       strength=6.0)
    # Raised neck and head, heavy chest, tail curling behind.
    spine = [(0.00, -0.98, 0.78), (0.00, -0.86, 0.84), (0.00, -0.70, 0.86), (0.00, -0.55, 0.74),
             (0.00, -0.38, 0.58), (0.00, -0.15, 0.52), (0.00, 0.12, 0.50), (0.04, 0.36, 0.42),
             (0.16, 0.56, 0.32), (0.30, 0.72, 0.24), (0.26, 0.92, 0.18), (0.06, 1.00, 0.14),
             (-0.12, 0.96, 0.12)]
    radii = [(0.07, 0.05), (0.15, 0.10), (0.18, 0.13), (0.13, 0.12), (0.18, 0.16), (0.32, 0.24),
             (0.30, 0.22), (0.22, 0.17), (0.15, 0.12), (0.10, 0.08), (0.07, 0.05), (0.04, 0.03), 0]
    tube('Dragon body', [(x + px, y + py, pz) for px, py, pz in spine], radii, scales,
         sides=8, twist=math.pi / 8)
    # Lower jaw, slightly open.
    tube('Dragon jaw', [(x, y - 0.66, 0.74), (x, y - 0.84, 0.70), (x, y - 0.97, 0.66)],
         [(0.13, 0.05), (0.11, 0.04), 0], belly, sides=6)
    for side in (-1, 1):
        sphere('Dragon eye', (x + side * 0.12, y - 0.82, 0.92), (0.045, 0.04, 0.03), eye, 16)
        tube('Dragon swept horn', [(x + side * 0.10, y - 0.72, 0.96), (x + side * 0.18, y - 0.58, 1.06),
                                   (x + side * 0.24, y - 0.42, 1.10), (x + side * 0.27, y - 0.30, 1.06)],
             [0.05, 0.04, 0.025, 0], gold, sides=6, smooth=True)
        # Wing: arm bone, three finger bones, scalloped membrane between them.
        shoulder = Vector((x + side * 0.22, y - 0.18, 0.66))
        # Raised wings keep the sprite narrow enough for the tall game cells.
        wrist = Vector((x + side * 0.56, y - 0.04, 1.12))
        tips = [Vector((x + side * 0.92, y + 0.12, 1.40)),
                Vector((x + side * 0.98, y + 0.44, 1.02)),
                Vector((x + side * 0.74, y + 0.64, 0.62))]
        root = Vector((x + side * 0.12, y + 0.40, 0.50))
        tube('Dragon wing arm', [shoulder, wrist], [0.06, 0.04], scales, sides=6)
        for tip in tips:
            tube('Dragon wing finger', [wrist, tip], [0.03, 0], scales, sides=5)
        cone('Dragon wing claw', wrist, wrist + Vector((side * 0.05, -0.10, 0.10)),
             0.03, 0, gold, 5, False)
        outline = [shoulder, wrist, tips[0]]
        for a, b in zip(tips, tips[1:] + [root]):
            sag = (a + b) / 2
            sag = wrist + (sag - wrist) * 0.78
            outline += [sag, b]
        verts = [tuple(v) for v in outline]
        faces = [(1, i, i + 1) for i in range(2, len(verts) - 1)] + [(0, 1, len(verts) - 1)]
        membrane = mesh_object('Dragon wing membrane', verts, faces, wing, True)
        solid = membrane.modifiers.new('Membrane thickness', 'SOLIDIFY')
        solid.thickness = 0.02
        solid.offset = 0
        for dy, back in ((-0.22, -0.12), (0.30, 0.10)):
            hip = (x + side * 0.24, y + dy, 0.48)
            knee = (x + side * 0.46, y + dy + back * 0.3, 0.36)
            foot = (x + side * 0.48, y + dy + back - 0.04, 0.08)
            tube('Dragon leg', [hip, knee, foot], [0.13, 0.10, 0.08], scales, sides=6)
            for spread in (-0.05, 0, 0.05):
                cone('Dragon talon', (foot[0] + spread, foot[1] - 0.04, 0.06),
                     (foot[0] + spread * 1.6, foot[1] - 0.16, 0.03), 0.025, 0, gold, 4, False)
    # Dorsal spikes from the neck to the tail.
    for i in range(3, 10):
        (px, py, pz), (_, rz) = spine[i], radii[i]
        h = 0.16 if 4 <= i <= 7 else 0.10
        base = Vector((x + px, y + py, pz + rz * 0.8))
        cone('Dragon dorsal spike', base, base + Vector((0, 0.07, h)), 0.05, 0, gold, 4, False)



def wyrm(x, y, dread=False):
    """Wyrm (w) and Dread Wyrm (W): lean two-legged reptiles whose forelimbs
    are huge wings, folded at rest into an M seen from the front: the wrists
    peak high above the shoulders and four finger bones each fall outward
    and down, with see-through membranes.

    The wyrm has sapphire scales, pale blue wings and silver horns, apart
    from the dragon's green and the fire drake's red; the Dread Wyrm, the
    Stage 3 boss, is built larger with black scales, dark red wings and
    glowing eyes.
    """
    if dread:
        scales = material('Dread wyrm black scales', (0.02, 0.02, 0.03), 0.2, 0.2,
                          rim=(1.0, 0.3, 0.2), rim_strength=1.6, coat=0.8)
        belly = material('Dread wyrm ash belly', (0.20, 0.17, 0.17), 0.2, 0.3,
                         rim=(1.0, 0.5, 0.4), rim_strength=0.6)
        wing = material('Dread wyrm blood membrane', (0.45, 0.03, 0.04), 0.7, 0.25,
                        emission=(0.6, 0.04, 0.03), strength=0.3,
                        rim=(1.0, 0.35, 0.25), rim_strength=1.2)
        horn = material('Dread wyrm bone horns', (0.80, 0.76, 0.66), roughness=0.3,
                        rim=(1.0, 0.9, 0.8), rim_strength=0.6)
        eye = material('Dread wyrm burning eyes', (1.0, 0.75, 0.15), emission=(1.0, 0.7, 0.1),
                       strength=8.0)
    else:
        scales = material('Wyrm sapphire scales', (0.02, 0.07, 0.35), 0.35, 0.2,
                          rim=(0.5, 0.75, 1.0), rim_strength=1.5, coat=0.8)
        belly = material('Wyrm pale belly', (0.55, 0.70, 0.90), 0.3, 0.25,
                         rim=(0.8, 0.9, 1.0), rim_strength=0.6)
        wing = material('Wyrm wing membrane', (0.35, 0.60, 0.95), 0.75, 0.2,
                        emission=(0.2, 0.4, 0.9), strength=0.3,
                        rim=(0.7, 0.9, 1.0), rim_strength=1.2)
        horn = material('Wyrm silver horns', (0.80, 0.82, 0.88), roughness=0.25, metallic=0.9)
        eye = material('Wyrm amber eyes', (1.0, 0.6, 0.1), emission=(1.0, 0.55, 0.08),
                       strength=6.0)
    start, LEG = set(bpy.data.objects), 0.8
    # Long raised neck, lean upright body on two legs, tail curling behind;
    # unlike the dragon, no spikes along the back.
    spine = [(0.00, -0.92, 0.92), (0.00, -0.80, 0.98), (0.00, -0.64, 0.98), (0.00, -0.50, 0.86),
             (0.00, -0.36, 0.70), (0.00, -0.18, 0.58), (0.00, 0.06, 0.52), (0.04, 0.30, 0.42),
             (0.16, 0.52, 0.30), (0.30, 0.70, 0.20), (0.26, 0.90, 0.14), (0.06, 1.00, 0.11),
             (-0.14, 0.96, 0.09)]
    radii = [(0.06, 0.045), (0.13, 0.09), (0.14, 0.11), (0.10, 0.10), (0.13, 0.12), (0.24, 0.19),
             (0.22, 0.18), (0.16, 0.13), (0.11, 0.09), (0.08, 0.06), (0.05, 0.04), (0.03, 0.025), 0]

    def rotate_x(v, pivot, degrees):
        a = math.radians(degrees)
        dy, dz = v.y - pivot.y, v.z - pivot.z
        return Vector((v.x, pivot.y + dy * math.cos(a) - dz * math.sin(a),
                       pivot.z + dy * math.sin(a) + dz * math.cos(a)))

    # Stand upright like an old picture of a T. rex: everything in front of
    # the hips swings up by 55 degrees while the tail stays on the floor,
    # and the head tips back down at the neck to look ahead.
    hips, lean, nod = Vector((x, y + 0.06, 0.52)), -55, 45
    neck = rotate_x(Vector((x, y - 0.50, 0.86)), hips, lean)

    def raised(px, py, pz, head=False):
        v = Vector((x + px, y + py, pz))
        if py >= 0.06:
            return v
        v = rotate_x(v, hips, lean)
        return rotate_x(v, neck, nod) if head else v

    tube('Wyrm body', [raised(*p, head=i < 3) for i, p in enumerate(spine)], radii, scales,
         sides=8, twist=math.pi / 8)
    tube('Wyrm jaw', [raised(0, -0.62, 0.88, True), raised(0, -0.78, 0.85, True),
                      raised(0, -0.91, 0.82, True)],
         [(0.11, 0.04), (0.09, 0.035), 0], belly, sides=6)
    for side in (-1, 1):
        sphere('Wyrm eye', tuple(raised(side * 0.10, -0.78, 1.04, True)), (0.04, 0.035, 0.028),
               eye, 16)
        # Nearly straight horns, angled back and up.
        tube('Wyrm horn', [raised(side * 0.08, -0.68, 1.06, True),
                           raised(side * 0.12, -0.56, 1.16, True),
                           raised(side * 0.15, -0.45, 1.25, True)], [0.04, 0.025, 0], horn,
             sides=6, smooth=True)
        # Huge folded wing, an M from the front: the arm bone climbs from the
        # shoulder to the wrist, a peak high above the shoulder, and four
        # finger bones fold from it outward and down like a resting bat's,
        # with the membrane scalloped deeply between them.
        shoulder = raised(side * 0.18, -0.16, 0.66)
        # Folded but still large: a tall peak and long fingers reaching down
        # to the floor, rather than a wide span.
        # The arm bone, from the shoulder to the claw at the wrist, is kept
        # at 0.8 of its first length; the finger tips stay where they were.
        wrist = shoulder + (Vector((x + side * 0.44, y - 0.02, 1.90)) - shoulder) * 0.8
        tips = [Vector((x + side * 0.78, y + 0.06, 0.62)),
                Vector((x + side * 0.76, y + 0.26, 0.24)),
                Vector((x + side * 0.62, y + 0.44, 0.08)),
                Vector((x + side * 0.42, y + 0.54, 0.08))]
        root = Vector((x + side * 0.12, y + 0.36, 0.46))
        tube('Wyrm wing arm', [shoulder, (shoulder + wrist) / 2 + Vector((0, 0, 0.06)), wrist],
             [0.06, 0.05, 0.04], scales, sides=6, smooth=True)
        for tip in tips:
            tube('Wyrm wing finger', [wrist, tip], [0.04, 0.012], scales, sides=6)
        cone('Wyrm wing claw', wrist, wrist + Vector((side * 0.04, -0.12, 0.12)),
             0.035, 0, horn, 5, False)
        outline = [shoulder, wrist, tips[0]]
        for a, b in zip(tips, tips[1:] + [root]):
            sag = wrist + ((a + b) / 2 - wrist) * 0.72
            outline += [sag, b]
        verts = [tuple(v) for v in outline]
        faces = [(1, i, i + 1) for i in range(2, len(verts) - 1)] + [(0, 1, len(verts) - 1)]
        membrane = mesh_object('Wyrm wing membrane', verts, faces, wing, True)
        solid = membrane.modifiers.new('Membrane thickness', 'SOLIDIFY')
        solid.thickness = 0.02
        solid.offset = 0
        # Two hind legs only; the wings are the forelimbs.
        # Legs at 0.8 of their first length; the whole wyrm is lowered at
        # the end to put the talons back on the floor.
        hip = Vector((x + side * 0.15, y + 0.04, 0.46))
        knee = hip + (Vector((x + side * 0.22, y - 0.08, 0.30)) - hip) * LEG
        foot = hip + (Vector((x + side * 0.18, y - 0.04, 0.07)) - hip) * LEG
        tube('Wyrm leg', [hip, knee, foot], [0.11, 0.08, 0.06], scales, sides=6)
        for spread in (-0.05, 0, 0.05):
            cone('Wyrm talon', (foot.x + spread, foot.y - 0.04, foot.z - 0.02),
                 (foot.x + spread * 1.6, foot.y - 0.15, foot.z - 0.05), 0.022, 0, horn, 4,
                 False)
    # A barbed tip on the tail.
    tail = Vector((x - 0.14, y + 0.96, 0.09))
    cone('Wyrm tail barb', tail + Vector((0.04, 0.02, 0)), tail + Vector((-0.12, -0.04, 0.02)),
         0.06, 0, horn, 4, False)
    transform_new(start, Matrix.Translation((0, 0, -0.39 * (1 - LEG))))


def transform_new(start, matrix):
    """Apply `matrix` to every object created since the `start` object set."""
    bpy.context.view_layer.update()
    for obj in set(bpy.data.objects) - start:
        obj.matrix_world = matrix @ obj.matrix_world


def nomicon(x, y):
    leather = fairy_green('Nomicon green resin cover')
    green = fairy_green('Nomicon deep green corners', 0.5, trim=True)
    # Aged parchment without a glow, and dimmer runes: the open pages face
    # the camera, and white glowing paper made the tome glare beside the
    # other fairies.
    page = material('Nomicon paper pages', (0.56, 0.53, 0.44), 0.1, 0.6)
    rune = material('Nomicon cyan runes', (0.1, 0.75, 1.0), emission=(0.1, 0.7, 1.0),
                    strength=1.0)
    ribbon = material('Nomicon crimson ribbon', (0.75, 0.04, 0.08), 0.1, 0.4)
    start = set(bpy.data.objects)
    # An open tome built lying flat (spine along Y), then tilted toward the
    # camera and lifted so it floats above its cell.
    for side in (-1, 1):
        half = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(side * -0.20, 4, 'Y')
        parts = [block('Nomicon cover', (side * 0.36, 0, 0.0), (0.70, 0.98, 0.05), leather, 0.02),
                 block('Nomicon page stack', (side * 0.33, 0, 0.055), (0.60, 0.88, 0.07),
                       page, 0.015)]
        for corner in (-1, 1):
            parts.append(block('Nomicon green corner', (side * 0.66, corner * 0.44, 0.0),
                               (0.12, 0.12, 0.07), green, 0.02))
        # Rune lines written across each page.
        # The lines next to the middle one stand a little apart to clear its eyes.
        for dy, length in zip((0.30, 0.17, 0.0, -0.17, -0.30), (0.42, 0.42, 0.38, 0.42, 0.42)):
            dx = side * (0.10 + length / 2)
            parts.append(block('Nomicon rune line', (dx, dy, 0.095),
                               (length, 0.06, 0.02), rune, 0.008))
        # The third line swells near the spine on both pages: a pair of eyes.
        # Each eye is a puffed, slightly narrow diamond: a domed outline whose
        # corners point up, down and sideways, the outer corner tilted up.
        cx, ring, verts = side * 0.25, 32, []
        tilt = side * math.radians(8)
        for level in range(6):
            shrink = 1 - level / 6
            z = 0.09 + 0.035 * math.sqrt(1 - shrink * shrink)
            for k in range(ring):
                a = 2 * math.pi * k / ring
                c, s_ = math.cos(a), math.sin(a)
                ex = 0.16 * shrink * math.copysign(abs(c) ** 1.35, c)
                ey = 0.10 * shrink * math.copysign(abs(s_) ** 1.35, s_)
                verts.append((cx + ex * math.cos(tilt) - ey * math.sin(tilt),
                              ex * math.sin(tilt) + ey * math.cos(tilt), z))
        verts.append((cx, 0, 0.125))
        faces = [tuple(reversed(range(ring)))]
        faces += [(l * ring + k, l * ring + (k + 1) % ring, (l + 1) * ring + (k + 1) % ring,
                   (l + 1) * ring + k) for l in range(5) for k in range(ring)]
        faces += [(5 * ring + k, 5 * ring + (k + 1) % ring, 6 * ring) for k in range(ring)]
        parts.append(mesh_object('Nomicon rune eye', verts, faces, rune, True))
        bpy.context.view_layer.update()
        for obj in parts:
            obj.matrix_world = half @ obj.matrix_world
    tube('Nomicon spine', [(x, y - 0.49, -0.01), (x, y + 0.49, -0.01)], [0.06, 0.06], leather,
         sides=8, smooth=True)
    tube('Nomicon ribbon', [(x, y + 0.40, 0.11), (x + 0.03, y + 0.58, 0.02),
                            (x + 0.06, y + 0.66, -0.20)], [(0.035, 0.008)] * 3, ribbon, sides=4)
    tilt = Matrix.Translation((x, y, 0.62)) @ Matrix.Rotation(math.radians(12), 4, 'X') \
        @ Matrix.Translation((-x, -y, 0))
    transform_new(start, tilt)


def ocular(x, y):
    """Ocular fairy (o): a floating eyeball framed by the outline of a
    left eye in a deep green ring floating just in front of it: an almond,
    rounded at the inner corner (the viewer's left) and pointed and lifted
    at the outer corner, where the ring's fin flicks up and out. The whole
    ball still shows.
    A clear, glossy cornea bulges over a recessed amber iris; the
    iris is patterned like a gear's outline (a gear outline drawn in glowing
    cyan lines round the pupil on the one-coloured iris, a dark limbal ring at its edge) so the eye looks
    real yet made, a crafted thing."""
    sclera = material('Ocular pearl sclera', (0.95, 0.96, 1.0), 0.35, 0.12,
                      rim=(0.7, 0.9, 1.0), rim_strength=1.0, coat=1.0)
    # The light orange the iris had before the cornea: behind the cornea the
    # first colour turned redder and a yellower amber looked too yellow.
    iris = material('Ocular amber iris', (1.0, 0.40, 0.03), 0.2, 0.15,
                    emission=(1.0, 0.40, 0.03), strength=0.6, coat=0.6)
    # The gear's lines glow the fairies' cyan (as the Nomicon's eyes).
    # Weaker than the Nomicon's: stronger glow burned out to white here.
    gear_line = material('Ocular cyan gear lines', (0.0, 0.5, 1.0), emission=(0.0, 0.55, 1.0),
                         strength=0.9)
    limbus = material('Ocular dark limbal ring', (0.22, 0.06, 0.01), roughness=0.5)
    cornea = material('Ocular clear cornea', (1.0, 1.0, 1.0), 1.0, 0.02, coat=1.0)
    # Halfway between the fairies' deep trim green (too dim beside the
    # others) and their bright resin green (too bright for these lines).
    green = material('Ocular mid green rings', (0.115, 0.55, 0.25), 0.45, 0.15,
                     emission=(0.11, 0.625, 0.25), strength=0.55, rim=(0.45, 1.0, 0.6),
                     rim_strength=1.0, coat=0.8)
    pupil = material('Ocular matte pupil', (0.0, 0.0, 0.0), roughness=0.9)
    center = Vector((x, y, 0.62))
    # The eye looks straight at the camera, i.e. at the player.
    look = Vector((0, -math.cos(math.radians(60)), math.sin(math.radians(60))))
    across, up = Vector((1, 0, 0)), look.cross(Vector((1, 0, 0)))
    radius = 0.36
    # The cornea: a smaller sphere set forward along the gaze, kept where it
    # stands out of the eyeball. It meets the eyeball at `depth` along the
    # gaze, `iris_r` from the axis; the sclera is opened there for the iris.
    bulge_r, bulge_at = 0.28, 0.11
    depth = (radius ** 2 - bulge_r ** 2 + bulge_at ** 2) / (2 * bulge_at)
    iris_r = math.sqrt(radius ** 2 - depth ** 2)
    # A human eye's outline drawn on the ball (u across, v up): an almond
    # rounded at the inner corner (u < 0, the viewer's left: the left eye of
    # someone facing the player) and pointed and lifted at the outer one,
    # its upper lid arching highest a little toward the inner corner. It is
    # about 1.31 times as wide and 2.42 times as tall as the narrow almond first
    # drawn, for a taller, anime-like eye, and moved up or down so that its
    # middle (halfway between its top and bottom) is the ball's centre.
    wide, tall = 1.2 * 1.3 * 0.8 * 1.05, 1.8 * 1.5 * 0.95 * 0.9 * 1.05
    half_w, inner_v, outer_v = 0.33 * wide, -0.015, 0.05

    def almond_v(u, upper):
        t = max(-1.0, min(1.0, u / half_w))
        base = inner_v + (outer_v - inner_v) * (t + 1) / 2
        if upper:
            return tall * (base + 0.15 * (1 - t * t) ** (0.55 if t < 0 else 0.9) * (1 - 0.15 * t))
        return tall * (base - 0.10 * (1 - t * t) ** 0.7 * (1 + 0.15 * t))

    samples = [-half_w + 2 * half_w * k / 200 for k in range(201)]
    middle = (max(almond_v(u, True) for u in samples)
              + min(almond_v(u, False) for u in samples)) / 2

    def lid_v(u, upper):
        return almond_v(u, upper) - middle

    def eye_outline(n=64):
        """The outline, clockwise from the inner corner."""
        upper = [-half_w + 2 * half_w * k / n for k in range(n + 1)]
        return ([(u, lid_v(u, True)) for u in upper]
                + [(u, lid_v(u, False)) for u in reversed(upper[1:-1])])

    before = set(bpy.data.objects)
    ball = sphere('Ocular eyeball', tuple(center), (radius, radius, radius), sclera, 48)
    mesh = bmesh.new()
    mesh.from_mesh(ball.data)
    # Cut by a plane, not face by face, for a clean round opening.
    bmesh.ops.bisect_plane(mesh, geom=mesh.verts[:] + mesh.edges[:] + mesh.faces[:],
                           plane_co=tuple(look * (depth / radius)), plane_no=tuple(look),
                           clear_outer=True)
    mesh.to_mesh(ball.data)
    mesh.free()
    # The iris sits just behind the opening, a little recessed.
    plane = depth - 0.012

    def on_iris(r, a, ahead=0.0):
        return center + look * (plane + ahead) + (across * math.cos(a) + up * math.sin(a)) * r

    cone('Ocular iris', center + look * (plane - 0.02), center + look * plane,
         iris_r + 0.01, iris_r, iris, 48)
    # A gear outline of twelve trapezoid teeth, drawn only as a line on the
    # one-coloured iris (a lighter fill inside made two irises).
    gear = []
    teeth, root, tip = 12, 0.125, 0.165
    for k in range(teeth):
        a = 2 * math.pi * k / teeth
        step = 2 * math.pi / teeth
        for frac, r in ((0.0, root), (0.18, tip), (0.47, tip), (0.65, root)):
            gear.append(on_iris(r, a + frac * step, 0.002))
    tube('Ocular iris gear edge', gear + gear[:1], [0.009] * (len(gear) + 1), gear_line,
         sides=6, smooth=True)
    tube('Ocular limbal ring', [on_iris(iris_r - 0.012, 2 * math.pi * k / 48, 0.002)
                                for k in range(49)], [0.01] * 49, limbus, sides=6,
         smooth=True)
    cone('Ocular pupil', on_iris(0, 0, 0.003), on_iris(0, 0, 0.008), 0.07, 0.065, pupil, 32)
    # The clear cornea over it all.
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=bulge_r,
                                         location=tuple(center + look * bulge_at))
    lens = bpy.context.object
    mesh = bmesh.new()
    mesh.from_mesh(lens.data)
    # Tucked a little into the eyeball so no gap shows at the rim.
    edge = depth - bulge_at - 0.01
    bmesh.ops.bisect_plane(mesh, geom=mesh.verts[:] + mesh.edges[:] + mesh.faces[:],
                           plane_co=tuple(look * edge), plane_no=tuple(look),
                           clear_inner=True)
    mesh.to_mesh(lens.data)
    mesh.free()
    finish(lens, cornea, True, 'Ocular cornea')
    lens.modifiers.new('Cornea thickness', 'SOLIDIFY').thickness = 0.008
    # The eyeball is shrunk to 0.85 times about its centre, so the green line
    # mostly runs round it clear of its outline (when the line ran close beside the
    # outline, crossing it at a shallow angle, the two seemed to waver).
    bpy.context.view_layer.update()
    shrink = (Matrix.Translation(center) @ Matrix.Scale(0.85, 4)
              @ Matrix.Translation(-center))
    for obj in set(bpy.data.objects) - before:
        obj.matrix_world = shrink @ obj.matrix_world
    # The green lines: the equator ring of its gyroscope-like first form,
    # now following the outline on a flat face floating a little in front
    # of the ball (on the ball itself, the line ran round its sides and
    # looked thinner or doubled there), and one of its fins, now flicking
    # up and out from the outer corner like a winged eyeliner.
    # Far enough forward along the gaze to clear the ball wherever the line
    # passes over it (the iris and cornea lie well inside the outline).
    ring_ahead = 0.24
    # The frame is turned 5 degrees anticlockwise on screen about the ball's
    # centre.
    turn = math.radians(5)
    frame_across = across * math.cos(turn) + up * math.sin(turn)
    frame_up = up * math.cos(turn) - across * math.sin(turn)

    def on_ring(u, v, ahead=0.0):
        return center + frame_across * u + frame_up * v + look * (ring_ahead + ahead)

    rim = [on_ring(u, v) for u, v in eye_outline()]
    # 1.2 times the first ring's thickness (0.03). Its cross-sections are
    # turned by the frame's face, not the vertical, so they keep the same
    # turn all the way round (turned by the vertical, the eight-sided line
    # seemed to waver in width and shine).
    tube('Ocular equator ring', rim + rim[:1], [0.036] * len(rim + rim[:1]), green, sides=16,
         smooth=True, up=tuple(look))
    outer = on_ring(half_w, lid_v(half_w, True))
    cone('Ocular ring fin', outer - frame_across * 0.02,
         outer + frame_across * 0.17 + frame_up * 0.09 - look * 0.03, 0.06, 0, green, 4, False)


def loop_spiral(x, y):
    """Loop fairy: a calm whirl of time, the Vortex's upturned funnel
    without its menace, like a party popper's streamers without the popper.
    Twenty-four short, smooth ribbons of green fairy resin in two
    greens follow one another up and out in four spiral arms wound
    round the funnel, so the whirl still reads as one when small (rather
    than as rings like the Ocular's eye). A simplified form of the
    Vortex's lightning, three short kinked bolts of bright cyan light,
    crackles out from the middle. The ribbons are long flat strips with
    square-cut ends. No smoke, pebbles, jagged edges or dark colours."""
    greens = [fairy_green('Loop green resin ribbon'),
              fairy_green('Loop deep green resin ribbon', 0.5, trim=True)]
    glow = material('Loop cyan lightning', (0.1, 0.75, 1.0), emission=(0.2, 0.85, 1.0),
                    strength=4.0)
    # The funnel is back at its first height (it was lowered to 0.6 times
    # this, but a low funnel looked round from above, like the Ocular's eye
    # when small); its narrowing toward the tip makes the outline a whirl.
    base, height = 0.14, 0.82

    def funnel(t, a, reach):
        r = (0.04 + 0.40 * t) * reach
        return Vector((x + r * math.cos(a), y + r * math.sin(a), base + height * t))

    # Like the streamers of a party popper without its cone, short ribbons
    # curl up and out; they follow one another in four spiral arms, each
    # winding round the axis as it climbs, so the whirl reads as a spiral
    # rather than as rings. Along an arm the ribbons overlap a little and
    # alternate the two greens, so the strips still show. They lie on the
    # outer wall, slightly inside it toward the tip. The positions follow
    # these rules, not random numbers.
    arms, per_arm, span = 4, 6, 0.24
    arm_turns = 0.42
    ribbons = []
    for arm in range(arms):
        for k in range(per_arm):
            t0 = k * (1 - span) / (per_arm - 1)
            start = 360 * arm / arms + 360 * arm_turns * t0
            turns = arm_turns * span * 1.1
            reach = 0.85 + 0.15 * t0
            ribbons.append((t0, span, reach, start + 360 * turns, turns))
    steps = 24
    for i, (t0, span, reach, end, turns) in enumerate(ribbons):
        a0 = math.radians(end) - 2 * math.pi * turns
        points, radii, slopes = [], [], []
        for k in range(steps + 1):
            u = k / steps
            t = t0 + span * u
            a = a0 + 2 * math.pi * turns * u
            points.append(funnel(t, a, reach))
            # Its width runs up the funnel's slope (from the tip toward the
            # mouth), so the strip lies along the funnel wall, wrapping round
            # the axis, rather than standing upright.
            slopes.append(funnel(t + 0.01, a, reach) - funnel(t, a, reach))
            # A long flat strip, thin across and wide up the funnel wall, of
            # even width with square-cut ends (a four-sided tube turned 45
            # degrees, its corners at the strip's edges).
            radii.append((0.014 * math.sqrt(2), 0.075 * math.sqrt(2)))
        strip = tube('Loop time ribbon', points, radii, greens[i % 2], sides=4,
                     twist=math.pi / 4, up=slopes)
        soften(strip, 0.006)
    # A simple form of the Vortex's lightning from the middle of the funnel:
    # three short bolts with one kink each, laid nearly flat so their shape
    # shows from above.
    centre_z = base + height * 0.88
    for start_angle in (0.5, 2.6, 4.4):
        along = Vector((math.cos(start_angle), math.sin(start_angle), 0))
        side = Vector((-along.y, along.x, 0))
        centre = Vector((x, y, centre_z))
        bolt = [centre, centre + along * 0.11 + side * 0.045 - Vector((0, 0, 0.02)),
                centre + along * 0.20 - side * 0.01 - Vector((0, 0, 0.04))]
        tube('Loop cyan lightning', bolt, [0.027, 0.023, 0], glow, sides=6)

def metaball_mesh(name, elements, mat, resolution=0.01, stiffness=None):
    """Melt (position, radius) metaballs into one smooth mesh object.

    The surface lies at roughly 0.6 of each element's radius. A `stiffness`
    above Blender's default 2 melts the elements less, keeping each one's
    round bulge.
    """
    meta = bpy.data.metaballs.new(name)
    meta.resolution = meta.render_resolution = resolution
    for co, radius in elements:
        element = meta.elements.new()
        element.co = co
        element.radius = radius
        if stiffness is not None:
            element.stiffness = stiffness
    obj = bpy.data.objects.new(name, meta)
    bpy.context.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target='MESH')
    return finish(bpy.context.object, mat, True, name)


def erebus(x, y, rare):
    """Erebus: a hooded body of dark smoke whose slanted eyes are pure light.

    The rare Erebus (E) is larger and darker, crowned with obsidian horns,
    with longer, larger red eyes that spill past the hood, long clawed arms
    and a cracked gold halo it drains; the Erebus (e) is small and round,
    with short arms. The face looks up at the 60-degree camera.
    """
    if rare:
        smoke = material('Rare Erebus black smoke', (0.015, 0.015, 0.03), 0.25, 0.4,
                         rim=(0.6, 0.8, 1.0), rim_strength=2.2)
        light, strength = (1.0, 0.12, 0.05), 14.0
    else:
        smoke = material('Erebus indigo smoke', (0.04, 0.05, 0.14), 0.5, 0.4,
                         rim=(0.6, 0.8, 1.0), rim_strength=2.0)
        light, strength = (0.2, 0.85, 1.0), 4.0
    shade = material('Erebus hood shadow', (0.0, 0.0, 0.005), roughness=0.9)
    glow = material('Erebus eye light', light, emission=light, strength=strength)
    # Hood and body, flowing back into a smoke tail along the floor.
    body = [((0, 0, 0.62), 0.46), ((0, 0.03, 0.42), 0.50), ((0, 0.07, 0.24), 0.42),
            ((0.04, 0.20, 0.12), 0.28), ((0.10, 0.33, 0.07), 0.18), ((0.18, 0.42, 0.05), 0.11)]
    if rare:
        # Tall pointed hood and a ragged hem with extra tails.
        body += [((0, 0.06, 0.84), 0.28), ((0, 0.10, 0.98), 0.16), ((0, 0.13, 1.07), 0.08),
                 ((-0.20, 0.22, 0.08), 0.20), ((-0.30, 0.34, 0.05), 0.11),
                 ((0.24, 0.14, 0.08), 0.18), ((0.36, 0.20, 0.05), 0.10)]
        arm = [(0.22, -0.10, 0.44, 0.17), (0.28, -0.24, 0.42, 0.13), (0.24, -0.38, 0.40, 0.10)]
    else:
        body += [((0, 0.12, 0.78), 0.26)]
        arm = [(0.22, -0.12, 0.40, 0.15), (0.17, -0.25, 0.38, 0.11)]
    for side in (-1, 1):
        body += [((side * ax, ay, az), r) for ax, ay, az, r in arm]
    shape = metaball_mesh('Erebus E body' if rare else 'Erebus e body',
                          [((x + px, y + py, pz), r) for (px, py, pz), r in body], smoke, 0.015)
    wobble = shape.modifiers.new('Smoke wobble', 'DISPLACE')
    texture = bpy.data.textures.new('Smoke wobble', 'CLOUDS')
    texture.noise_scale = 0.18
    wobble.texture = texture
    wobble.strength = 0.06
    # Dark opening of the hood on its upper front, facing the camera, with
    # the eyes of light set in it; the rare one's eyes spill past the hood.
    facing = Vector((0, -math.cos(math.radians(60)), math.sin(math.radians(60))))
    upward = Vector((0, math.sin(math.radians(60)), math.cos(math.radians(60))))
    face = Vector((x, y, 0.62)) + facing * 0.25
    opening = sphere('Erebus hood opening', tuple(face), (0.19, 0.16, 0.05), shade, 32)
    opening.rotation_euler = (math.radians(30), 0, 0)
    reach, rise, thick = (0.343, 0.10, 0.06) if rare else (0.25, 0.08, 0.05)
    for side in (-1, 1):
        inner = face + facing * 0.035 + Vector((side * 0.035, 0, 0)) - upward * 0.02
        outer = face + facing * 0.035 + Vector((side * reach, 0, 0)) + upward * rise
        mid = inner + (outer - inner) * 0.4
        tube('Erebus slanted eye', [inner, mid, outer], [(0.01, 0.01), (thick, thick * 0.55), 0],
             glow, sides=10, smooth=True)
    if rare:
        horn = material('Rare Erebus obsidian horns', (0.01, 0.01, 0.015), roughness=0.15,
                        coat=1.0, rim=(0.7, 0.85, 1.0), rim_strength=1.5)
        for dx, tilt in ((-0.16, -0.12), (0.0, 0.0), (0.16, 0.12)):
            base = Vector((x + dx, y + 0.06, 0.92 if dx else 1.02))
            cone('Rare Erebus crown horn', base, base + Vector((tilt, 0.04, 0.24 if dx else 0.18)),
                 0.05, 0, horn, 5, False)
        for side in (-1, 1):
            hand = Vector((x + side * 0.24, y - 0.44, 0.40))
            for spread in (-0.05, 0.05):
                cone('Rare Erebus claw', hand, hand + Vector((-side * 0.08, -0.07, spread)),
                     0.025, 0, horn, 4, False)
        # A cracked gold halo held between the hands, with drifting shards.
        # It is large so the rare Erebus reads apart from the Erebus (e).
        gold = material('Stolen halo gold', (1.0, 0.72, 0.22), roughness=0.2, metallic=1.0,
                        emission=(1.0, 0.6, 0.15), strength=0.6)
        center = Vector((x, y - 0.52, 0.44))
        radius = 0.24
        for a0, a1 in ((20, 160), (195, 330)):
            arc = [center + Vector((radius * math.cos(math.radians(a)),
                                    radius * 0.5 * math.sin(math.radians(a)),
                                    radius * 0.85 * math.sin(math.radians(a))))
                   for a in range(a0, a1 + 1, 10)]
            tube('Stolen halo arc', arc, [0.032] * len(arc), gold, sides=8, smooth=True)
        for dx, dz in ((-0.30, 0.70), (0.28, 0.74), (0.06, 0.82)):
            base = Vector((x + dx, y - 0.46, dz))
            cone('Halo shard', base, base + Vector((0.02, 0, 0.06)), 0.03, 0, gold, 4, False)



def cloud_volume(name, color, emission_color):
    # As on the Cobra, a noisy density field fades into empty space before
    # it meets the mesh boundary. The cloud also scatters the studio light.
    cloud = bpy.data.materials.new(name)
    cloud.use_nodes = True
    cloud.cycles.emission_sampling = 'NONE'
    nodes, links = cloud.node_tree.nodes, cloud.node_tree.links
    nodes.clear()
    coords = nodes.new('ShaderNodeTexCoord')
    offset = nodes.new('ShaderNodeVectorMath')
    offset.operation = 'SUBTRACT'
    offset.inputs[1].default_value = (0.5, 0.5, 0.5)
    links.new(coords.outputs['Generated'], offset.inputs[0])
    radius = nodes.new('ShaderNodeVectorMath')
    radius.operation = 'LENGTH'
    links.new(offset.outputs['Vector'], radius.inputs[0])
    position = nodes.new('ShaderNodeNewGeometry')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 13
    noise.inputs['Detail'].default_value = 3
    links.new(position.outputs['Position'], noise.inputs['Vector'])
    texture = nodes.new('ShaderNodeMath')
    texture.operation = 'MULTIPLY_ADD'
    texture.inputs[1].default_value = 0.27
    texture.inputs[2].default_value = -0.135
    links.new(noise.outputs['Fac'], texture.inputs[0])
    edge = nodes.new('ShaderNodeMath')
    edge.operation = 'ADD'
    links.new(radius.outputs['Value'], edge.inputs[0])
    links.new(texture.outputs[0], edge.inputs[1])

    density = nodes.new('ShaderNodeMapRange')
    density.interpolation_type = 'SMOOTHERSTEP'
    density.inputs['From Min'].default_value = 0.13
    density.inputs['From Max'].default_value = 0.43
    density.inputs['To Min'].default_value = 6
    density.inputs['To Max'].default_value = 0
    links.new(edge.outputs[0], density.inputs['Value'])
    emission = nodes.new('ShaderNodeMath')
    emission.operation = 'MULTIPLY'
    emission.inputs[1].default_value = 0.20
    links.new(density.outputs['Result'], emission.inputs[0])
    volume = nodes.new('ShaderNodeVolumePrincipled')
    volume.inputs['Color'].default_value = (*color, 1)
    volume.inputs['Emission Color'].default_value = (*emission_color, 1)
    links.new(density.outputs['Result'], volume.inputs['Density'])
    links.new(emission.outputs[0], volume.inputs['Emission Strength'])
    output = nodes.new('ShaderNodeOutputMaterial')
    links.new(volume.outputs[0], output.inputs['Volume'])
    return cloud


def cloud_wisp(name, location, scale, cloud):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.scale = scale
    obj['preserve_texture_space'] = True
    finish(obj, cloud, False, name)
    robot_iris.no_ink(obj.data)
    return obj


def vortex(x, y):
    """Vortex (V): a whirlwind seen like a typhoon from above. Two strands of
    smoke in slightly different greys spiral up and out into a widening
    funnel, each thin at its foot, swelling midway and tapering to its tip,
    with pebbles caught in it and lightning crackling out from the centre.

    The smoky rim-lit look follows the Erebus; grey rather than its indigo,
    so the two read apart.
    """
    smokes = [material('Vortex grey smoke', (0.07, 0.08, 0.11), 0.5, 0.4,
                       rim=(0.7, 0.9, 1.0), rim_strength=1.5),
              material('Vortex blue-grey smoke', (0.28, 0.34, 0.45), 0.5, 0.4,
                       rim=(0.75, 0.92, 1.0), rim_strength=1.5)]
    stone = material('Vortex caught pebbles', (0.16, 0.15, 0.14), 0.0, 0.6,
                     rim=(0.7, 0.8, 1.0), rim_strength=0.6)
    glow = material('Vortex lightning', (1.0, 0.75, 0.25), emission=(1.0, 0.62, 0.12),
                    strength=4.0)
    steps = 80
    mist = cloud_volume('Vortex mist', (0.48, 0.60, 0.78), (0.32, 0.46, 0.68))
    for strand, smoke in zip((0, math.pi), smokes):
        points, radii = [], []
        for i in range(steps + 1):
            t = i / steps
            r, a = 0.06 + 0.40 * t ** 1.3, strand + 2 * 2 * math.pi * t
            points.append((x + r * math.cos(a), y + r * math.sin(a), 0.06 + 1.0 * t))
            radii.append(0.012 + 0.08 * math.sin(math.pi * t) ** 0.8)
        radii[-1] = 0
        strand_obj = tube('Vortex smoke strand', points, radii, smoke, sides=16, smooth=True)
        wobble = strand_obj.modifiers.new('Smoke wobble', 'DISPLACE')
        texture = bpy.data.textures.new('Vortex smoke wobble', 'CLOUDS')
        texture.noise_scale = 0.12
        wobble.texture = texture
        wobble.strength = 0.025
        # Stretch the mist along each spiral, thinning it towards the tips.
        for i in range(12, steps, 6):
            tangent = Vector(points[i + 1]) - Vector(points[i - 1])
            width = 0.10 + 2.4 * radii[i]
            wisp = cloud_wisp('Vortex wisp', points[i], (width, width, width + 6 * tangent.length), mist)
            wisp.rotation_euler = tangent.to_track_quat('Z', 'Y').to_euler()
    # Jagged lightning crackling out from the eye of the storm, laid nearly
    # flat so its zigzag shows from above.
    for start_angle, length in ((0.5, 0.30), (2.6, 0.26), (4.4, 0.33)):
        along = Vector((math.cos(start_angle), math.sin(start_angle), 0))
        side = Vector((-along.y, along.x, 0))
        bolt = [Vector((x, y, 0.90))]
        for k, swing in enumerate((0.05, -0.06, 0.05, -0.04)):
            f = (k + 1) / 4
            bolt.append(Vector((x, y, 0.90 - 0.10 * f)) + along * (length * f) + side * swing)
        tube('Vortex lightning', bolt, [0.022, 0.02, 0.017, 0.012, 0], glow, sides=6)
    # Pebbles whirled round the funnel.
    for a, r, z, size in ((0.4, 0.42, 0.35, 0.05), (2.1, 0.50, 0.62, 0.045),
                          (3.6, 0.38, 0.22, 0.04), (4.9, 0.58, 0.85, 0.05),
                          (5.8, 0.52, 0.50, 0.035)):
        block('Vortex pebble', (x + r * math.cos(a), y + r * math.sin(a), z),
              (size * 1.4, size, size), stone, size * 0.4, (a, a * 0.7, a * 1.3))

ELF_STRETCH = 1.3
# The Stage 5 members are built at different sizes, but all their heads
# are drawn the size of the Dungeon Explorer's and the Guardian's (the
# Knight's helm is brought to it by KNIGHT_HEAD_SCALE), scaled about the neck.
MEMBER_HEAD_SIZE = 1.49


def member_head_scale(job):
    return MEMBER_HEAD_SIZE / MEMBER_SIZES[job]


def elf_figure(x, y, prefix, robe, skin, eye, body, head, skirt=(0.25, 0.19, 0.14), torso=None,
               skirt_z=(0.02, 0.30, 0.58), girth=1.0, ears=True, body_radii=None,
               head_scale=1.0, stretch=ELF_STRETCH, yaw=0.0):
    """Shared elf build: about three heads tall, slimmer and taller than the
    player, in a long robe, with pointed ears; `body(x, y)` and `head(x, y)`
    add each elf's own parts, and `torso` can dress the upper body apart
    from the robe. `skirt_z` raises the robe's hem (for a seated elf),
    `girth` widens the upper body, `body_radii` replaces its four (x, y)
    radii from the waist to the neck, `ears=False` leaves out the pointed
    ears, `head_scale` scales the head and all on it about the neck, and
    `stretch` replaces the body's upward stretch (lower for a squat build),
    and `yaw` turns the whole figure about its vertical axis (radians,
    counter-clockwise from facing the camera) before the head is tilted
    back, so a figure turned aside still lifts its head toward the camera
    rather than leaning it sideways.

    Heights shrink to half in the 60-degree view, so the body is stretched
    upward and the head tilted back for the face to look at the camera.
    """
    body_start = set(bpy.data.objects)
    # Long robe flaring to the floor and the slim body above it. Some
    # characters, such as the trouser-wearing Explorer, omit the robe skirt.
    if skirt is not None:
        tube(prefix + ' robe skirt', [(x, y, z) for z in skirt_z], list(skirt),
             robe, sides=32, smooth=True)
    tube(prefix + ' robe body', [(x, y, 0.56), (x, y, 0.72), (x, y, 0.86), (x, y, 0.90)],
         body_radii or [(rx * girth, ry * girth) for rx, ry in
                        ((0.16, 0.13), (0.19, 0.15), (0.17, 0.13), (0.08, 0.07))],
         torso or robe, sides=32,
         smooth=True)
    body(x, y)
    head_start = set(bpy.data.objects)
    for side in (-1, 1):
        if ears:
            cone(prefix + ' ear', (x + side * 0.12, y + 0.01, 1.04), (x + side * 0.27, y + 0.05, 1.13),
                 0.04, 0, skin, 10, True)
        sphere(prefix + ' eye', (x + side * 0.05, y - 0.135, 1.04), (0.022, 0.012, 0.028), eye, 12)
    sphere(prefix + ' head', (x, y, 1.03), (0.14, 0.14, 0.155), skin, 32)
    head(x, y)
    bpy.context.view_layer.update()
    neck = Vector((x, y, 0.90))
    turn = (Matrix.Translation((x, y, 0)) @ Matrix.Rotation(yaw, 4, 'Z')
            @ Matrix.Translation((-x, -y, 0)))
    for obj in head_start - body_start:
        obj.matrix_world = (turn @ Matrix.Translation((x, y, 0))
                            @ Matrix.Diagonal((1, 1, stretch, 1))
                            @ Matrix.Translation((-x, -y, 0)) @ obj.matrix_world)
    lift = Matrix.Translation((0, 0, neck.z * (stretch - 1)))
    tilt = (Matrix.Translation(neck) @ Matrix.Rotation(-0.6, 4, 'X')
            @ Matrix.Scale(head_scale, 4) @ Matrix.Translation(-neck))
    for obj in set(bpy.data.objects) - head_start:
        obj.matrix_world = lift @ tilt @ turn @ obj.matrix_world


def high_elf(x, y):
    """High Elf: a noble in a long royal blue robe with a gold belt, a white
    mantle trailing behind, a gold crown over long platinum hair, and the
    glowing protective amulet on the chest above clasped hands.
    """
    robe = material('High elf royal blue robe', (0.05, 0.12, 0.55), 0.2, 0.3,
                    rim=(0.5, 0.7, 1.0), rim_strength=1.2, coat=0.5)
    mantle = material('High elf white mantle', (0.90, 0.91, 0.95), 0.2, 0.35,
                      rim=(0.85, 0.9, 1.0), rim_strength=0.8)
    gold = material('High elf gold', (1.0, 0.72, 0.22), roughness=0.25, metallic=0.8,
                    emission=(1.0, 0.62, 0.15), strength=0.4)
    skin = material('High elf skin', (0.95, 0.80, 0.68), 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    hair = material('High elf platinum hair', (0.95, 0.92, 0.80), 0.3, 0.3,
                    rim=(1.0, 1.0, 0.9), rim_strength=1.0, coat=0.5)
    gem = material('High elf amulet light', (0.35, 0.8, 1.0), emission=(0.3, 0.75, 1.0),
                   strength=6.0)
    eye = material('High elf eyes', (0.05, 0.12, 0.25), roughness=0.2, coat=1.0)

    def body(x, y):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.155, minor_radius=0.025, location=(x, y, 0.58))
        finish(bpy.context.object, gold, True, 'High elf belt')
        # Mantle hanging from the shoulders and trailing back along the floor.
        columns, rows = 21, 8
        vertices = []
        for row in range(rows):
            t = row / (rows - 1)
            for col in range(columns):
                u = col / (columns - 1) * 2 - 1
                angle = u * math.radians(105)
                radius = 0.20 + 0.22 * t
                vertices.append((x + radius * math.sin(angle),
                                 y + radius * math.cos(angle) + 0.22 * t * t,
                                 0.88 - 0.85 * t))
        faces = [(r * columns + c, r * columns + c + 1, (r + 1) * columns + c + 1, (r + 1) * columns + c)
                 for r in range(rows - 1) for c in range(columns - 1)]
        cloak = mesh_object('High elf mantle', vertices, faces, mantle, True)
        cloak.modifiers.new('Smooth drape', 'SUBSURF').levels = 2
        solid = cloak.modifiers.new('Fabric thickness', 'SOLIDIFY')
        solid.thickness = 0.03
        solid.offset = 0
        hem = [vertices[(rows - 1) * columns + c] for c in range(columns)]
        tube('High elf mantle hem', hem, [0.018] * columns, gold, sides=6, smooth=True)
        for side in (-1, 1):
            sphere('High elf mantle clasp', (x + side * 0.15, y - 0.10, 0.86), (0.04, 0.03, 0.04), gold, 16)
            # Sleeves from the shoulders to hands clasped in front of the waist.
            tube('High elf sleeve', [(x + side * 0.19, y, 0.84), (x + side * 0.22, y - 0.06, 0.70),
                                     (x + side * 0.10, y - 0.18, 0.64)], [0.06, 0.06, 0.07], robe,
                 sides=12, smooth=True)
            sphere('High elf hand', (x + side * 0.05, y - 0.21, 0.64), (0.05, 0.045, 0.045), skin, 16)
        # The protective amulet, glowing on the chest.
        sphere('High elf amulet', (x, y - 0.185, 0.76), (0.05, 0.03, 0.06), gem, 16)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.055, minor_radius=0.012, location=(x, y - 0.19, 0.76),
                                         rotation=(math.pi / 2, 0, 0))
        finish(bpy.context.object, gold, True, 'High elf amulet frame')

    def head(x, y):
        # Long hair: a cap over the back of the head, leaving the face clear, and
        # locks down the back.
        sphere('High elf hair cap', (x, y + 0.06, 1.08), (0.15, 0.13, 0.14), hair, 32)
        for dx in (-0.09, -0.03, 0.03, 0.09):
            tube('High elf hair lock', [(x + dx, y + 0.08, 1.04), (x + dx * 1.3, y + 0.16, 0.86),
                                        (x + dx * 1.4, y + 0.19, 0.66)], [0.05, 0.045, 0], hair,
                 sides=8, smooth=True)
        # Crown: a gold band with five points, the middle one tallest with a gem.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.14, minor_radius=0.022, location=(x, y + 0.01, 1.16))
        finish(bpy.context.object, gold, True, 'High elf crown band')
        for angle in (-60, -30, 0, 30, 60):
            a = math.radians(angle - 90)
            base = Vector((x + 0.14 * math.cos(a), y + 0.01 + 0.14 * math.sin(a), 1.16))
            cone('High elf crown point', base, base + Vector((0, 0, 0.16 if angle == 0 else 0.10)),
                 0.03, 0, gold, 6, False)
        sphere('High elf crown gem', (x, y - 0.13, 1.20), (0.03, 0.02, 0.035), gem, 12)

    elf_figure(x, y, 'High elf', robe, skin, eye, body, head)


def isolated_elf(x, y):
    """Isolated Elf: an old hermit long apart from the world, stooped with a
    rounded back, in a coarse undyed homespun robe with a patch, a shaggy cape of dried grass and moss over the shoulders and back,
    a rope belt with a dried gourd, long white hair, the only beard among the
    elves, bushy brows, a gnarled staff and an old scroll of elf history.
    """
    # Matte, coarse cloth rather than resin: no coat, a fine rough bump.
    robe = material('Isolated elf homespun robe', (0.30, 0.23, 0.15), 0.0, 0.9,
                    rim=(0.9, 0.8, 0.6), rim_strength=0.35)
    nodes, links = robe.node_tree.nodes, robe.node_tree.links
    robe_bsdf = nodes['Principled BSDF']
    robe_bsdf.inputs['Specular IOR Level'].default_value = 0.2
    robe_bsdf.inputs['Sheen Weight'].default_value = 0.2
    robe_bsdf.inputs['Sheen Tint'].default_value = (0.45, 0.36, 0.24, 1)
    weave = nodes.new('ShaderNodeTexNoise')
    weave.inputs['Scale'].default_value = 140
    weave.inputs['Detail'].default_value = 4
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.3
    links.new(weave.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], robe_bsdf.inputs['Normal'])
    patch = material('Isolated elf patch', (0.22, 0.17, 0.11), 0.0, 0.9)
    straw = material('Isolated elf dried grass', (0.50, 0.40, 0.18), 0.0, 0.8,
                     rim=(1.0, 0.9, 0.6), rim_strength=0.6)
    moss = material('Isolated elf moss', (0.14, 0.24, 0.08), 0.0, 0.85,
                    rim=(0.7, 0.9, 0.5), rim_strength=0.8)
    gourd = material('Isolated elf dried gourd', (0.62, 0.45, 0.20), 0.0, 0.5,
                     rim=(1.0, 0.85, 0.6), rim_strength=0.6)
    rope = material('Isolated elf rope', (0.45, 0.32, 0.16), 0.0, 0.7)
    wood = material('Isolated elf staff wood', (0.28, 0.16, 0.07), 0.0, 0.6,
                    rim=(0.9, 0.7, 0.5), rim_strength=0.6)
    parchment = material('Isolated elf scroll', (0.85, 0.74, 0.50), 0.1, 0.5,
                         rim=(1.0, 0.9, 0.7), rim_strength=0.6)
    skin = material('Isolated elf aged skin', (0.88, 0.74, 0.62), 0.2, 0.45,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    white = material('Isolated elf white hair', (0.93, 0.93, 0.92), 0.25, 0.4,
                     rim=(1.0, 1.0, 1.0), rim_strength=1.0, coat=0.3)
    eye = material('Isolated elf eyes', (0.10, 0.08, 0.05), roughness=0.3, coat=1.0)

    def body(x, y):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.155, minor_radius=0.02, location=(x, y, 0.58))
        finish(bpy.context.object, rope, True, 'Isolated elf rope belt')
        tube('Isolated elf rope end', [(x + 0.06, y - 0.15, 0.58), (x + 0.08, y - 0.17, 0.46),
                                       (x + 0.07, y - 0.18, 0.38)], [0.018, 0.016, 0.014], rope,
             sides=6, smooth=True)
        # A dried gourd hanging from the belt on its own cord.
        tube('Isolated elf gourd cord', [(x + 0.13, y - 0.09, 0.58), (x + 0.16, y - 0.11, 0.50)],
             [0.008, 0.008], rope, sides=6)
        sphere('Isolated elf gourd', (x + 0.17, y - 0.12, 0.42), (0.055, 0.05, 0.06), gourd, 20)
        sphere('Isolated elf gourd neck', (x + 0.165, y - 0.115, 0.49), (0.035, 0.032, 0.035), gourd, 16)
        # A darker patch sewn on the front of the robe.
        block('Isolated elf patch', (x - 0.07, y - 0.195, 0.30), (0.08, 0.012, 0.07), patch, 0.004,
              rotation=(-0.2, 0, 0.25))
        # A rounded, stooped back.
        sphere('Isolated elf hunched back', (x, y + 0.10, 0.84), (0.19, 0.15, 0.13), moss, 32)
        # A shaggy cape of dried grass and moss covering the shoulders and
        # the back: strands hanging from rings round the neck, parted in
        # front only for the beard.
        for row, (z0, r0, z1, r1, count) in enumerate(((0.98, 0.10, 0.74, 0.25, 26),
                                                        (0.90, 0.16, 0.62, 0.28, 24))):
            for k in range(count):
                a = math.radians(-70 + 320 * (k + 0.5 * row) / count)
                out = Vector((math.cos(a), math.sin(a), 0))
                back = Vector((0, 0.04, 0))
                cone('Isolated elf cape strand', Vector((x, y, z0)) + back + out * r0,
                     Vector((x, y, z1 - 0.04 * (k % 3))) + back + out * r1, 0.05, 0,
                     moss if (k + row) % 3 else straw, 4, False)
        # Right hand (screen left) on a gnarled staff taller than the elf.
        tube('Isolated elf staff', [(x - 0.30, y - 0.10, 0.0), (x - 0.31, y - 0.11, 0.45),
                                    (x - 0.29, y - 0.12, 0.85), (x - 0.31, y - 0.12, 1.05)],
             [0.028, 0.026, 0.024, 0.03], wood, sides=8, smooth=True)
        sphere('Isolated elf staff knot', (x - 0.32, y - 0.12, 1.08), (0.055, 0.055, 0.05), wood, 12,
               False)
        # Wide, frayed sleeves.
        tube('Isolated elf right sleeve', [(x - 0.17, y, 0.84), (x - 0.24, y - 0.06, 0.74),
                                           (x - 0.29, y - 0.11, 0.70)], [0.06, 0.07, 0.09], robe,
             sides=12, smooth=True)
        sphere('Isolated elf right hand', (x - 0.30, y - 0.12, 0.70), (0.05, 0.05, 0.05), skin, 16)
        # Left hand (screen right) holding an old scroll before the body.
        tube('Isolated elf left sleeve', [(x + 0.17, y, 0.84), (x + 0.22, y - 0.08, 0.70),
                                          (x + 0.14, y - 0.20, 0.62)], [0.06, 0.07, 0.09], robe,
             sides=12, smooth=True)
        sphere('Isolated elf left hand', (x + 0.12, y - 0.22, 0.62), (0.05, 0.045, 0.045), skin, 16)
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.045, depth=0.26,
                                            location=(x + 0.10, y - 0.25, 0.64),
                                            rotation=(0, math.pi / 2, 0.3))
        finish(bpy.context.object, parchment, True, 'Isolated elf scroll')

    def head(x, y):
        # Long white hair down the back, bushy brows and a long beard.
        sphere('Isolated elf hair cap', (x, y + 0.06, 1.08), (0.15, 0.13, 0.14), white, 32)
        for dx in (-0.09, -0.03, 0.03, 0.09):
            tube('Isolated elf hair lock', [(x + dx, y + 0.08, 1.04), (x + dx * 1.3, y + 0.15, 0.88),
                                            (x + dx * 1.4, y + 0.17, 0.74)], [0.05, 0.045, 0],
                 white, sides=8, smooth=True)
        for side in (-1, 1):
            sphere('Isolated elf brow', (x + side * 0.055, y - 0.13, 1.085), (0.05, 0.025, 0.022),
                   white, 12)
        # The beard starts closed inside the chin; its rings keep their wide
        # axis across the face (a fixed `up`), as the path turning downward
        # would otherwise twist them into a pinched waist.
        tube('Isolated elf beard', [(x, y - 0.05, 1.00), (x, y - 0.12, 0.96), (x, y - 0.17, 0.89),
                                    (x, y - 0.19, 0.78), (x, y - 0.18, 0.66)],
             [0, (0.11, 0.06), (0.10, 0.06), (0.07, 0.04), 0],
             white, sides=12, smooth=True, up=(0, 1, 0))

    elf_figure(x, y, 'Isolated elf', robe, skin, eye, body, head)


def javelin_elf(x, y):
    """Javelin Elf: a youth eager to become a warrior, lightly clad: a
    sleeveless leather jerkin with bare arms and leather bracers over a long
    mustard tunic, with a leather belt, a strap across the chest and a pouch,
    short chestnut hair tied back, one hand on the hip and the other holding
    a slightly oversized javelin upright, its leaf-shaped iron head well above.
    """
    robe = material('Javelin elf mustard tunic', (0.60, 0.38, 0.07), 0.05, 0.6,
                    rim=(1.0, 0.85, 0.5), rim_strength=0.8)
    leather = material('Javelin elf leather', (0.22, 0.11, 0.05), 0.0, 0.5,
                       rim=(0.9, 0.6, 0.4), rim_strength=0.6)
    wood = material('Javelin elf ash shaft', (0.60, 0.44, 0.26), 0.0, 0.5,
                    rim=(1.0, 0.85, 0.6), rim_strength=0.6)
    iron = material('Javelin elf iron head', (0.62, 0.63, 0.66), roughness=0.35, metallic=0.55,
                    rim=(0.85, 0.9, 1.0), rim_strength=1.0)
    skin = material('Javelin elf skin', (0.96, 0.80, 0.66), 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    hair = material('Javelin elf chestnut hair', (0.35, 0.14, 0.05), 0.15, 0.4,
                    rim=(1.0, 0.7, 0.5), rim_strength=0.8, coat=0.3)
    eye = material('Javelin elf eyes', (0.05, 0.15, 0.10), roughness=0.2, coat=1.0)

    def body(x, y):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.155, minor_radius=0.025, location=(x, y, 0.58))
        finish(bpy.context.object, leather, True, 'Javelin elf belt')
        block('Javelin elf pouch', (x + 0.12, y - 0.13, 0.52), (0.09, 0.05, 0.09), leather, 0.02)
        # A strap across the chest from the left shoulder to the right hip.
        tube('Javelin elf chest strap', [(x + 0.15, y - 0.06, 0.86), (x + 0.02, y - 0.17, 0.74),
                                         (x - 0.13, y - 0.13, 0.60)], [0.022] * 3, leather,
             sides=6, smooth=True)
        # Right hand (screen left) holding the javelin upright.
        shaft = (x - 0.30, y - 0.12)
        tube('Javelin elf shaft', [(shaft[0], shaft[1], 0.0), (shaft[0], shaft[1], 0.70),
                                   (shaft[0], shaft[1], 1.36)], [0.022, 0.022, 0.02], wood,
             sides=8, smooth=True)
        tube('Javelin elf head', [(shaft[0], shaft[1], 1.34), (shaft[0], shaft[1], 1.44),
                                  (shaft[0], shaft[1], 1.58)], [(0.06, 0.015), (0.055, 0.014), 0],
             iron, sides=4)
        # Bare arms with leather bracers on the forearms.
        tube('Javelin elf right arm', [(x - 0.17, y, 0.84), (x - 0.25, y - 0.06, 0.74),
                                       (x - 0.29, y - 0.11, 0.70)], [0.045, 0.04, 0.04], skin,
             sides=12, smooth=True)
        tube('Javelin elf right bracer', [(x - 0.25, y - 0.06, 0.745), (x - 0.285, y - 0.105, 0.705)],
             [0.05, 0.05], leather, sides=12, smooth=True)
        sphere('Javelin elf shoulder guard', (x - 0.17, y, 0.85), (0.07, 0.07, 0.04), leather, 16)
        sphere('Javelin elf right hand', (x - 0.30, y - 0.12, 0.70), (0.05, 0.05, 0.05), skin, 16)
        # Left hand on the hip, elbow out.
        tube('Javelin elf left arm', [(x + 0.17, y, 0.84), (x + 0.28, y + 0.02, 0.70),
                                      (x + 0.18, y - 0.06, 0.60)], [0.045, 0.04, 0.04], skin,
             sides=12, smooth=True)
        tube('Javelin elf left bracer', [(x + 0.265, y + 0.01, 0.68), (x + 0.20, y - 0.05, 0.61)],
             [0.05, 0.05], leather, sides=12, smooth=True)
        sphere('Javelin elf left hand', (x + 0.16, y - 0.07, 0.59), (0.05, 0.045, 0.045), skin, 16)

    def head(x, y):
        # Short hair with a few spiky tufts, tied back in a small tail.
        sphere('Javelin elf hair cap', (x, y + 0.05, 1.09), (0.15, 0.13, 0.13), hair, 32)
        for dx, dy in ((-0.08, -0.04), (0.0, -0.07), (0.08, -0.04), (-0.04, 0.04), (0.05, 0.05)):
            base = Vector((x + dx, y + dy, 1.16))
            cone('Javelin elf hair tuft', base, base + Vector((dx * 0.6, dy * 0.6 - 0.02, 0.08)),
                 0.05, 0, hair, 6, False)
        tube('Javelin elf ponytail', [(x, y + 0.14, 1.08), (x, y + 0.22, 1.00), (x, y + 0.25, 0.90)],
             [0.035, 0.045, 0], hair, sides=8, smooth=True)

    jerkin = material('Javelin elf leather jerkin', (0.36, 0.20, 0.09), 0.0, 0.55,
                      rim=(1.0, 0.75, 0.5), rim_strength=0.8)
    elf_figure(x, y, 'Javelin elf', robe, skin, eye, body, head, skirt=(0.21, 0.17, 0.14),
               torso=jerkin)


def collector_elf(x, y):
    """Collector Elf: a plump, round-shouldered connoisseur who never leaves
    a light folding camp chair, in a deep teal robe, balding with side hair,
    with a watchmaker's loupe of stacked black-rimmed lenses over the left
    eye and hands folded on the belly (the rustless blade it gives is magic,
    not held), with a vase and a bundle of blades beside the chair. The robe
    is velvet with the High Elf's gold: a collar, buttons down the belly, and
    trimmed cuffs and trouser hems.
    """
    # Velvet rather than a glossy coat, which made the suit look like a
    # tracksuit.
    robe = material('Collector elf teal velvet robe', (0.02, 0.30, 0.30), 0.0, 0.6,
                    rim=(0.5, 1.0, 0.9), rim_strength=1.0)
    velvet = robe.node_tree.nodes['Principled BSDF']
    velvet.inputs['Sheen Weight'].default_value = 0.6
    velvet.inputs['Sheen Tint'].default_value = (0.45, 0.95, 0.85, 1)
    # The same gold as the High Elf's.
    gold = material('Collector elf gold', (1.0, 0.72, 0.22), roughness=0.25, metallic=0.8,
                    emission=(1.0, 0.62, 0.15), strength=0.4)
    dark = material('Collector elf blackened loupe', (0.03, 0.03, 0.035), roughness=0.3,
                    metallic=0.6, rim=(0.7, 0.8, 0.9), rim_strength=0.6)
    wood = material('Collector elf pale chair wood', (0.70, 0.52, 0.30), 0.0, 0.5,
                    rim=(1.0, 0.85, 0.6), rim_strength=0.6)
    canvas = material('Collector elf canvas', (0.85, 0.80, 0.66), 0.05, 0.8,
                      rim=(1.0, 0.95, 0.85), rim_strength=0.5)
    lens = material('Collector elf lens', (0.85, 0.95, 1.0), 0.9, 0.05, coat=1.0,
                    rim=(0.8, 0.95, 1.0), rim_strength=1.5)
    skin = material('Collector elf skin', (0.96, 0.78, 0.64), 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    hair = material('Collector elf brown hair', (0.30, 0.20, 0.12), 0.1, 0.5)
    shoe = material('Collector elf shoes', (0.12, 0.06, 0.03), roughness=0.3, coat=0.8)
    steel = material('Collector elf stored blades', (0.80, 0.85, 0.92), roughness=0.2, metallic=0.6,
                     emission=(0.7, 0.85, 1.0), strength=0.4)
    vase = material('Collector elf vase', (0.15, 0.30, 0.65), 0.1, 0.2, coat=1.0,
                    rim=(0.7, 0.85, 1.0), rim_strength=0.8)
    eye = material('Collector elf eyes', (0.10, 0.08, 0.05), roughness=0.3, coat=1.0)
    strap = material('Collector elf leather headband', (0.22, 0.12, 0.06), 0.0, 0.5)

    def body(x, y):
        # Light folding camp chair: crossed thin legs, a canvas seat and back.
        for side in (-1, 1):
            sx = x + side * 0.30
            for a, b in (((sx, y - 0.24, 0.0), (sx, y + 0.22, 0.32)),
                         ((sx, y + 0.22, 0.0), (sx, y - 0.24, 0.32))):
                tube('Collector elf chair leg', [a, b], [0.022, 0.022], wood, sides=8, smooth=True)
            tube('Collector elf back post', [(sx, y + 0.22, 0.32), (sx, y + 0.30, 0.95)],
                 [0.022, 0.02], wood, sides=8, smooth=True)
            tube('Collector elf armrest', [(sx + side * 0.04, y + 0.24, 0.50),
                                           (sx + side * 0.04, y - 0.22, 0.48)], [0.02, 0.02], wood,
                 sides=8, smooth=True)
            tube('Collector elf armrest post', [(sx + side * 0.04, y - 0.22, 0.48),
                                                (sx, y - 0.22, 0.30)], [0.018, 0.018], wood, sides=8,
                 smooth=True)
        for dy in (-0.22, 0.22):
            tube('Collector elf seat rail', [(x - 0.30, y + dy, 0.32), (x + 0.30, y + dy, 0.32)],
                 [0.022, 0.022], wood, sides=8, smooth=True)
        block('Collector elf canvas seat', (x, y, 0.31), (0.58, 0.46, 0.025), canvas, 0.01)
        block('Collector elf canvas back', (x, y + 0.27, 0.72), (0.58, 0.025, 0.36), canvas, 0.01,
              (-0.12, 0, 0))
        for side in (-1, 1):
            # Robed thighs forward over the seat, shins down, shoes in front.
            tube('Collector elf thigh', [(x + side * 0.12, y, 0.42), (x + side * 0.13, y - 0.26, 0.42)],
                 [0.11, 0.10], robe, sides=16, smooth=True)
            tube('Collector elf shin', [(x + side * 0.13, y - 0.28, 0.40), (x + side * 0.13, y - 0.30, 0.08)],
                 [0.08, 0.06], robe, sides=16, smooth=True)
            sphere('Collector elf shoe', (x + side * 0.13, y - 0.35, 0.05), (0.06, 0.09, 0.05), shoe, 16)
            # Arms from low, sloping shoulders round the belly, the hands
            # folded on top of it.
            tube('Collector elf sleeve', [(x + side * 0.14, y, 0.82), (x + side * 0.27, y - 0.10, 0.68),
                                          (x + side * 0.09, y - 0.28, 0.62)], [0.075, 0.08, 0.08], robe,
                 sides=12, smooth=True)
            sphere('Collector elf hand', (x + side * 0.04, y - 0.31, 0.62), (0.055, 0.05, 0.05), skin, 16)
        # A paunch sitting low and pushing forward.
        sphere('Collector elf belly', (x, y - 0.10, 0.60), (0.24, 0.20, 0.19), robe, 32)

        def on_belly(dx, z, lift=0.012):
            """A point just off the belly's front at `dx` across and height `z`."""
            depth = math.sqrt(max(0.0, 1 - (dx / 0.24) ** 2 - ((z - 0.60) / 0.19) ** 2))
            return (x + dx, y - 0.10 - 0.20 * depth - lift, z)

        # Gold buttons down the belly, above and below the folded hands (a
        # watch chain from them read as a stethoscope beside the cuffs).
        buttons = [(x, y - 0.15, 0.84)] + [on_belly(0, z) for z in (0.76, 0.70, 0.52)]
        for button in buttons:
            sphere('Collector elf gold button', button, (0.024, 0.014, 0.024), gold, 12)
        # A gold collar, and trimmed cuffs and trouser hems.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.085, minor_radius=0.018,
                                         location=(x, y, 0.88))
        finish(bpy.context.object, gold, True, 'Collector elf gold collar')
        for side in (-1, 1):
            wrist = Vector((x + side * 0.12, y - 0.25, 0.63))
            facing = Vector((-side * 0.18, -0.18, -0.06)).to_track_quat('Z', 'Y').to_euler()
            bpy.ops.mesh.primitive_torus_add(major_radius=0.078, minor_radius=0.016,
                                             location=wrist, rotation=facing)
            finish(bpy.context.object, gold, True, 'Collector elf gold cuff')
            bpy.ops.mesh.primitive_torus_add(major_radius=0.062, minor_radius=0.014,
                                             location=(x + side * 0.13, y - 0.30, 0.11))
            finish(bpy.context.object, gold, True, 'Collector elf gold trouser hem')
        # Collected pieces beside the chair: a vase and a bundle of blades.
        tube('Collector elf vase', [(x + 0.52, y - 0.05, 0.0), (x + 0.52, y - 0.05, 0.12),
                                    (x + 0.52, y - 0.05, 0.26), (x + 0.52, y - 0.05, 0.34)],
             [0.07, 0.11, 0.05, 0.06], vase, sides=20, smooth=True)
        for k, dx in enumerate((-0.04, 0.0, 0.04)):
            tube('Collector elf stored blade', [(x - 0.50 + dx, y - 0.10 + k * 0.03, 0.0),
                                                (x - 0.46 + dx * 2, y - 0.08 + k * 0.03, 0.46)],
                 [(0.025, 0.008), 0], steel, sides=4)

    def head(x, y):
        # Balding top with hair left at the sides and back.
        for side in (-1, 1):
            sphere('Collector elf side hair', (x + side * 0.11, y + 0.04, 1.00), (0.06, 0.09, 0.07), hair, 16)
        sphere('Collector elf back hair', (x, y + 0.11, 1.00), (0.12, 0.05, 0.07), hair, 16)
        sphere('Collector elf double chin', (x, y - 0.06, 0.92), (0.11, 0.09, 0.05), skin, 16)
        # A watchmaker's loupe over the left eye (screen right): a leather
        # headband, three black-rimmed lenses stacked into a short barrel
        # jutting forward, and a spare lens flipped up at the temple.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.145, minor_radius=0.014,
                                         location=(x, y, 1.08), rotation=(0.15, 0, 0))
        finish(bpy.context.object, strap, True, 'Collector elf loupe headband')
        facing = (math.pi / 2, 0, 0)
        for k, r in enumerate((0.042, 0.036, 0.030)):
            centre = (x + 0.05, y - 0.15 - 0.045 * k, 1.04)
            bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.009,
                                             location=centre, rotation=facing)
            finish(bpy.context.object, dark, True, 'Collector elf loupe rim')
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=r, depth=0.008,
                                                location=centre, rotation=facing)
            finish(bpy.context.object, lens, True, 'Collector elf loupe lens')
        tube('Collector elf loupe barrel', [(x + 0.05, y - 0.15, 1.04), (x + 0.05, y - 0.24, 1.04)],
             [0.040, 0.029], dark, sides=16, smooth=True)
        tube('Collector elf loupe arm', [(x + 0.14, y - 0.04, 1.08), (x + 0.12, y - 0.13, 1.14)],
             [0.007, 0.007], dark, sides=6)
        spare = (x + 0.12, y - 0.15, 1.15)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.026, minor_radius=0.007,
                                         location=spare, rotation=(0.4, 0, 0))
        finish(bpy.context.object, dark, True, 'Collector elf spare loupe rim')
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.026, depth=0.006,
                                            location=spare, rotation=(0.4, 0, 0))
        finish(bpy.context.object, lens, True, 'Collector elf spare loupe lens')

    # Fat but round-shouldered: the body widens steadily from narrow, sloping
    # shoulders to a heavy waist and hips, rather than bulging like a barrel.
    elf_figure(x, y, 'Collector elf', robe, skin, eye, body, head, skirt=(0.27, 0.29, 0.28),
               skirt_z=(0.34, 0.45, 0.60),
               body_radii=[(0.27, 0.22), (0.22, 0.18), (0.15, 0.12), (0.08, 0.07)])


def lifebringer_elf(x, y):
    """Lifebringer Elf: drawn as a spirit or god rather than an elf. It floats
    on a flat-bottomed cumulus that its slim robe sinks into, in softly glowing translucent
    ivory, with long white-gold hair, thick brows reaching past the face
    (no beard and no pointed ears), a gold
    halo behind the head, offering in both hands an orb of soft green light.
    """
    robe = material('Lifebringer champagne robe', (0.85, 0.70, 0.40), 0.3, 0.3,
                    emission=(1.0, 0.85, 0.5), strength=0.04,
                    rim=(1.0, 0.9, 0.6), rim_strength=1.2, coat=0.5)
    # Matte cloud, white on top and shaded blue-grey toward its underside
    # like a cumulus, so the melted puffs keep their relief without the
    # gloss that made them look like bubbles.
    cloud_core = material('Lifebringer cloud', (0.80, 0.84, 0.94), roughness=1.0,
                     rim=(1.0, 1.0, 1.0), rim_strength=0.3)
    nodes, links = cloud_core.node_tree.nodes, cloud_core.node_tree.links
    cloud_bsdf = nodes['Principled BSDF']
    cloud_bsdf.inputs['Specular IOR Level'].default_value = 0.1
    position = nodes.new('ShaderNodeNewGeometry')
    height = nodes.new('ShaderNodeSeparateXYZ')
    ramp = nodes.new('ShaderNodeMapRange')
    ramp.data_type = 'FLOAT_VECTOR'
    # World heights, after the model is scaled to its size.
    ramp.inputs[7].default_value = (0.03 * SIZES['L'],) * 3  # From Min (vector)
    ramp.inputs[8].default_value = (0.24 * SIZES['L'],) * 3  # From Max (vector)
    ramp.inputs[9].default_value = (0.42, 0.48, 0.66)   # To Min: underside
    ramp.inputs[10].default_value = (0.86, 0.89, 0.97)  # To Max: sunlit top
    combine = nodes.new('ShaderNodeCombineXYZ')
    links.new(position.outputs['Position'], height.inputs[0])
    for axis in 'XYZ':
        links.new(height.outputs['Z'], combine.inputs[axis])
    links.new(combine.outputs[0], ramp.inputs[6])
    links.new(ramp.outputs[1], cloud_bsdf.inputs['Base Color'])
    # Keep the core more opaque head-on and let the mist soften its edges.
    out = nodes['Material Output']
    surface = out.inputs['Surface'].links[0].from_socket
    facing = nodes.new('ShaderNodeLayerWeight')
    facing.inputs['Blend'].default_value = 0.5
    opacity = nodes.new('ShaderNodeMapRange')
    opacity.inputs['To Min'].default_value = 0.86
    opacity.inputs['To Max'].default_value = 0.67
    clear = nodes.new('ShaderNodeBsdfTransparent')
    veil = nodes.new('ShaderNodeMixShader')
    # Only the near surface counts; the far one would double the opacity.
    backface = nodes.new('ShaderNodeNewGeometry')
    front_only = nodes.new('ShaderNodeMix')
    front_only.inputs[3].default_value = 0.0  # B: back faces are clear
    links.new(facing.outputs['Facing'], opacity.inputs['Value'])
    links.new(backface.outputs['Backfacing'], front_only.inputs['Factor'])
    links.new(opacity.outputs['Result'], front_only.inputs[2])
    links.new(front_only.outputs[0], veil.inputs['Fac'])
    links.new(clear.outputs[0], veil.inputs[1])
    links.new(surface, veil.inputs[2])
    links.new(veil.outputs[0], out.inputs['Surface'])
    cloud = cloud_volume('Lifebringer cloud volume', (0.81, 0.87, 0.97), (0.66, 0.76, 0.96))
    gold = material('Lifebringer halo gold', (1.0, 0.75, 0.25), roughness=0.25, metallic=0.6,
                    emission=(1.0, 0.7, 0.2), strength=1.5)
    skin = material('Lifebringer skin', (0.96, 0.84, 0.72), 0.2, 0.4,
                    rim=(1.0, 0.95, 0.85), rim_strength=0.6)
    hair = material('Lifebringer white-gold hair', (0.95, 0.88, 0.62), 0.2, 0.3,
                    emission=(1.0, 0.9, 0.6), strength=0.03,
                    rim=(1.0, 0.95, 0.7), rim_strength=1.0)
    life = material('Lifebringer life light', (0.25, 0.9, 0.2), 0.3, 0.2,
                    emission=(0.3, 1.0, 0.25), strength=1.0)
    eye = material('Lifebringer eyes', (0.10, 0.20, 0.15), roughness=0.3, coat=1.0)

    def body(x, y):
        def cumulus(name, cx, cy, cz, puffs, scale):
            shape = metaball_mesh(name, [((x + cx + scale * px, y + cy + scale * py,
                                           cz + scale * pz + (1 - scale) * 0.10), scale * r / 0.6)
                                         for px, py, pz, r in puffs],
                                  cloud_core, 0.008, stiffness=4.0)
            robot_iris.no_ink(shape.data)
            for v in shape.data.vertices:  # flat bottom
                v.co.z = max(v.co.z, cz + 0.03 * scale)
            return shape

        cumulus('Lifebringer cloud', 0, 0, 0, (
            # Base: wide and low.
            (-0.24, 0.02, 0.10, 0.15), (0.24, 0.00, 0.10, 0.15), (0.0, -0.14, 0.10, 0.16),
            (0.0, 0.16, 0.10, 0.15), (-0.38, -0.06, 0.08, 0.10), (0.39, -0.08, 0.08, 0.10),
            (-0.16, -0.22, 0.08, 0.11), (0.17, -0.22, 0.08, 0.11),
            # Bumps on top, larger toward the middle.
            (0.0, 0.04, 0.20, 0.17), (-0.20, -0.10, 0.17, 0.12), (0.21, -0.11, 0.17, 0.12),
            (-0.30, 0.12, 0.16, 0.11), (0.30, 0.12, 0.16, 0.11), (0.0, -0.24, 0.14, 0.10),
            (-0.40, -0.12, 0.12, 0.07), (0.41, -0.13, 0.12, 0.07)), 0.87)
        cumulus('Lifebringer cloud wisp', -0.56, 0.06, 0.24, (
            (-0.06, 0, 0.05, 0.05), (0.03, 0, 0.07, 0.065), (0.11, 0, 0.04, 0.04)), 0.52)
        cumulus('Lifebringer cloud wisp', 0.54, -0.04, 0.30, (
            (-0.08, 0, 0.04, 0.04), (0.0, 0, 0.06, 0.06), (0.08, 0, 0.05, 0.05)), 0.52)
        # A low, broad base with staggered lobes that merge into its top.
        for cx, cy, z, width, depth, height in (
                (0.00, -0.05, 0.13, 1.15, 0.79, 0.31),
                (-0.26, -0.07, 0.19, 0.61, 0.57, 0.41),
                (0.23, -0.04, 0.19, 0.62, 0.59, 0.42),
                (-0.05, 0.09, 0.27, 0.58, 0.51, 0.47),
                (0.37, 0.07, 0.13, 0.43, 0.42, 0.24),
                (-0.55, 0.06, 0.31, 0.28, 0.21, 0.15),
                (0.54, -0.04, 0.38, 0.28, 0.20, 0.14)):
            cloud_wisp('Lifebringer cloud', (x + cx, y + cy, z), (width, depth, height), cloud)

        # Wide sleeves meeting before the chest, hands offering the orb.
        for side in (-1, 1):
            tube('Lifebringer sleeve', [(x + side * 0.18, y, 0.84), (x + side * 0.27, y - 0.10, 0.72),
                                        (x + side * 0.12, y - 0.24, 0.70)], [0.06, 0.08, 0.10], robe,
                 sides=14, smooth=True)
            sphere('Lifebringer hand', (x + side * 0.07, y - 0.27, 0.70), (0.05, 0.045, 0.04), skin, 16)
        sphere('Lifebringer life orb', (x, y - 0.34, 0.79), (0.095, 0.095, 0.095), life, 24)

    def head(x, y):
        # Long hair over the back of the head and down the back.
        sphere('Lifebringer hair cap', (x, y + 0.06, 1.08), (0.15, 0.13, 0.14), hair, 32)
        for dx in (-0.10, -0.035, 0.035, 0.10):
            tube('Lifebringer hair lock', [(x + dx, y + 0.08, 1.04), (x + dx * 1.4, y + 0.17, 0.84),
                                           (x + dx * 1.6, y + 0.20, 0.62)], [0.05, 0.05, 0], hair,
                 sides=8, smooth=True)
        # Thick white-gold brows reaching past the sides of the face, their
        # outer ends drooping a little for a gentle, not stern, look.
        for side in (-1, 1):
            tube('Lifebringer brow', [(x + side * 0.03, y - 0.14, 1.10),
                                      (x + side * 0.11, y - 0.135, 1.10),
                                      (x + side * 0.22, y - 0.11, 1.04)],
                 [(0.03, 0.022), (0.032, 0.024), (0.012, 0.01)], hair, sides=10, smooth=True)
        # A halo standing behind the head.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.22, minor_radius=0.018,
                                         location=(x, y + 0.14, 1.10))
        halo = finish(bpy.context.object, gold, True, 'Lifebringer halo')
        halo.rotation_euler = (math.pi / 2, 0, 0)

    elf_figure(x, y, 'Lifebringer', robe, skin, eye, body, head, skirt=(0.14, 0.16, 0.15),
               skirt_z=(0.26, 0.42, 0.58), ears=False)


def sylvan_elf(x, y):
    """Sylvan Elf: a farmer one step on the way to a harvest god, still an
    elf. A straw hat with a flower band, a spring green dress and a cream
    apron, sprouts curling up at the feet; for the spirit, friend of the
    fairies: a softly glowing veil over the hem, and a clay pot of
    flower nectar offered in both hands.
    """
    robe = material('Sylvan elf spring green dress', (0.20, 0.55, 0.12), 0.15, 0.45,
                    rim=(0.8, 1.0, 0.6), rim_strength=1.0, coat=0.3)
    apron = material('Sylvan elf cream apron', (0.88, 0.84, 0.70), 0.05, 0.7,
                     rim=(1.0, 1.0, 0.9), rim_strength=0.5)
    veil = material('Sylvan elf glowing veil', (0.55, 0.85, 0.50), 0.5, 0.25,
                    emission=(0.6, 1.0, 0.5), strength=0.12,
                    rim=(0.9, 1.0, 0.8), rim_strength=0.8)
    straw = material('Sylvan elf straw hat', (0.88, 0.70, 0.30), 0.0, 0.7,
                     rim=(1.0, 0.9, 0.6), rim_strength=0.6)
    flower = material('Sylvan elf flowers', (1.0, 0.55, 0.65), 0.1, 0.4)
    # Flower nectar: a clear, glossy, thick honey-amber liquid that glows
    # only faintly, rather than shining like gold.
    nectar = material('Sylvan elf flower nectar', (1.0, 0.70, 0.22), 0.6, 0.05,
                      emission=(1.0, 0.65, 0.2), strength=0.25, coat=1.0,
                      rim=(1.0, 0.9, 0.6), rim_strength=0.6)
    pot = material('Sylvan elf clay pot', (0.55, 0.30, 0.15), 0.0, 0.5, coat=0.5)
    leaf = material('Sylvan elf sprouts', (0.25, 0.70, 0.15), 0.2, 0.4)
    skin = material('Sylvan elf skin', (0.95, 0.78, 0.62), 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    hair = material('Sylvan elf honey hair', (0.70, 0.45, 0.15), 0.15, 0.4,
                    rim=(1.0, 0.85, 0.5), rim_strength=0.8)
    eye = material('Sylvan elf eyes', (0.10, 0.25, 0.08), roughness=0.2, coat=1.0)

    def body(x, y):
        # A softly glowing veil over the hem of the dress.
        tube('Sylvan elf veil', [(x, y, 0.01), (x, y, 0.10), (x, y, 0.20)], [0.27, 0.25, 0.22],
             veil, sides=32, smooth=True)
        block('Sylvan elf apron', (x, y - 0.17, 0.42), (0.26, 0.04, 0.40), apron, 0.03,
              (-0.12, 0, 0))
        tube('Sylvan elf apron string', [(x - 0.15, y - 0.10, 0.62), (x, y - 0.17, 0.62),
                                         (x + 0.15, y - 0.10, 0.62)], [0.018] * 3, apron, sides=6,
             smooth=True)
        # Hands offering a clay pot of glowing fairy nectar.
        for side in (-1, 1):
            tube('Sylvan elf sleeve', [(x + side * 0.18, y, 0.84), (x + side * 0.25, y - 0.08, 0.70),
                                       (x + side * 0.11, y - 0.24, 0.66)], [0.06, 0.06, 0.06], robe,
                 sides=12, smooth=True)
            sphere('Sylvan elf hand', (x + side * 0.08, y - 0.27, 0.66), (0.05, 0.045, 0.045), skin, 16)
        # An open pot, turned from its profile (radius, height): up the
        # outside, over the rim and down the inside to the bottom. (A tube
        # folded back at the rim would flip its rings and close the mouth.)
        profile = [(0, 0.60), (0.07, 0.60), (0.085, 0.66), (0.065, 0.73), (0.06, 0.738),
                   (0.054, 0.73), (0.052, 0.69), (0, 0.685)]
        sides, verts, rings = 20, [], []
        for r, z in profile:
            if r == 0:
                rings.append([len(verts)])
                verts.append((x, y - 0.31, z))
                continue
            rings.append(list(range(len(verts), len(verts) + sides)))
            verts += [(x + r * math.cos(2 * math.pi * k / sides),
                       y - 0.31 + r * math.sin(2 * math.pi * k / sides), z) for k in range(sides)]
        faces = []
        for a, b in zip(rings, rings[1:]):
            if len(a) == 1:
                faces += [(a[0], b[(k + 1) % sides], b[k]) for k in range(sides)]
            elif len(b) == 1:
                faces += [(a[k], a[(k + 1) % sides], b[0]) for k in range(sides)]
            else:
                faces += [(a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]) for k in range(sides)]
        mesh_object('Sylvan elf nectar pot', verts, faces, pot, True)
        # Nectar filling the pot to a little below the rim.
        sphere('Sylvan elf nectar', (x, y - 0.31, 0.718), (0.053, 0.053, 0.006), nectar, 20)
        # Sprouts at the feet, growing up and curling a little outward.
        for k in range(6):
            a = 2 * math.pi * k / 6 + 0.3
            out = Vector((math.cos(a), math.sin(a), 0))
            base = Vector((x, y, 0.0)) + out * 0.30
            tube('Sylvan elf sprout', [base, base + out * 0.02 + Vector((0, 0, 0.09)),
                                       base + out * 0.07 + Vector((0, 0, 0.16)),
                                       base + out * 0.12 + Vector((0, 0, 0.19))],
                 [0.03, 0.022, 0.014, 0], leaf, sides=5)

    def head(x, y):
        # Honey hair in a braid down the back, under a wide straw hat with
        # a band of small flowers.
        sphere('Sylvan elf hair cap', (x, y + 0.06, 1.07), (0.15, 0.13, 0.13), hair, 32)
        tube('Sylvan elf braid', [(x, y + 0.12, 1.02), (x + 0.02, y + 0.18, 0.86), (x, y + 0.19, 0.70)],
             [0.045, 0.04, 0], hair, sides=8, smooth=True)
        bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.24, depth=0.02,
                                            location=(x, y + 0.02, 1.17))
        finish(bpy.context.object, straw, True, 'Sylvan elf hat brim')
        tube('Sylvan elf hat crown', [(x, y + 0.02, 1.17), (x, y + 0.02, 1.25), (x, y + 0.02, 1.28)],
             [0.14, 0.13, 0.11], straw, sides=24, smooth=True)
        for k in range(5):
            a = math.radians(-150 + k * 30)
            sphere('Sylvan elf hat flower', (x + 0.145 * math.cos(a), y + 0.02 + 0.145 * math.sin(a), 1.20),
                   (0.035, 0.035, 0.03), flower, 12)

    elf_figure(x, y, 'Sylvan elf', robe, skin, eye, body, head)


# Stage 5 party members come in three skin tones on one shared build.
MEMBER_SKINS = {
    'light': (0.96, 0.80, 0.66),
    'medium': (0.66, 0.43, 0.26),
    'dark': (0.33, 0.19, 0.11),
}


def diamond_material(name, first, second, size, diamond=True, **kwargs):
    """`material()` whose base color is a harlequin pattern of `size`-wide
    diamonds in the two colors, set on the front (X-Z) faces; with
    `diamond=False`, a plain checkerboard of `size` squares."""
    mat = material(name, first, **kwargs)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coords = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    if diamond:
        mapping.inputs['Rotation'].default_value = (0, math.radians(45), 0)
    # Diamonds taller than wide, like a jester's motley.
    mapping.inputs['Scale'].default_value = (1 / size, 1 / size, (0.7 if diamond else 1) / size)
    checker = nodes.new('ShaderNodeTexChecker')
    checker.inputs['Scale'].default_value = 1.0
    checker.inputs['Color1'].default_value = (*first, 1)
    checker.inputs['Color2'].default_value = (*second, 1)
    links.new(coords.outputs['Object'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], checker.inputs['Vector'])
    links.new(checker.outputs['Color'], nodes['Principled BSDF'].inputs['Base Color'])
    return mat


def jester(x, y, tone):
    """Jester (J), a Stage 5 member: a court jester in wine-red and cream
    motley trimmed with gold, a two-pointed cap with gold bells, a pointed
    collar and an ivory masquerade mask, juggling three glowing gold balls
    (the experience it brings) over the cap while balanced on one leg, the
    other knee drawn up like an acrobat's. The mask
    leaves no mouth or beard, so it reads as neither man nor woman. No
    pointed ears, so it is not taken for an elf. `tone` picks one of
    `MEMBER_SKINS`.
    """
    red, cream = (0.50, 0.03, 0.06), (0.92, 0.84, 0.66)
    motley = diamond_material('Jester motley', red, cream, 0.11, transmission=0.05,
                              roughness=0.55, rim=(1.0, 0.85, 0.7), rim_strength=0.8)
    checks = diamond_material('Jester checkered shoes', (0.60, 0.03, 0.06), (0.95, 0.94, 0.92),
                              0.05, diamond=False, roughness=0.45, coat=0.3,
                              rim=(1.0, 0.9, 0.85), rim_strength=0.8)
    wine = material('Jester wine velvet', red, 0.05, 0.6, rim=(1.0, 0.6, 0.6), rim_strength=0.8)
    linen = material('Jester cream linen', cream, 0.05, 0.6, rim=(1.0, 0.95, 0.85),
                     rim_strength=0.6)
    gold = material('Jester gold', (1.0, 0.72, 0.22), roughness=0.25, metallic=0.9,
                    rim=(1.0, 0.9, 0.6), rim_strength=0.8)
    juggle = material('Jester juggling light', (1.0, 0.62, 0.08), 0.3, 0.15,
                      emission=(1.0, 0.6, 0.08), strength=0.8,
                      rim=(1.0, 0.85, 0.4), rim_strength=1.5)
    skin_color = MEMBER_SKINS[tone]
    skin = material('Jester skin ' + tone, skin_color, 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    # Ivory like porcelain, apart from the gold cap band above it.
    mask = material('Jester mask', (0.95, 0.93, 0.88), 0.1, 0.3, coat=0.4,
                    rim=(1.0, 1.0, 0.95), rim_strength=0.6)
    eye = material('Jester eyes', (0.03, 0.02, 0.02), roughness=0.2, coat=1.0)

    def body(x, y):
        # Legs in tights, one per color: the right (screen left) stands
        # nearly straight, the shin turned in a little; the left, in wine
        # to stand out, is bent with the knee turned out and the foot just
        # off the floor, toe pointing out, as in a juggler's caper. The shin
        # does not kick back, which the 60-degree view would show as a foot
        # flung upward. Large curled shoes in red and white checks, with bells.
        for leg, color, hip, knee, ankle, ahead in (
                ('right', linen, (-0.06, 0.0, 0.34), (-0.08, -0.01, 0.18), (-0.035, 0.0, 0.05),
                 (-0.6, -0.8)),
                ('left', wine, (0.07, 0.0, 0.36), (0.22, -0.14, 0.28), (0.10, -0.15, 0.11),
                 (0.8, -0.6))):
            # Baggy hose: puffed at the thigh and the calf, gathered at the
            # ankle above the shoe.
            hip_, knee_, ankle_ = (Vector((x + px, y + py, pz)) for px, py, pz in (hip, knee, ankle))
            points = [hip_, hip_.lerp(knee_, 0.5), knee_, knee_.lerp(ankle_, 0.5), ankle_]
            tube('Jester %s leg' % leg, points, [0.051, 0.063, 0.054, 0.057, 0.035], color,
                 sides=14, smooth=True)
            ax, ay, az = ankle
            fx, fy = ahead
            toe = [(x + ax - fx * 0.05, y + ay - fy * 0.05, az + 0.01),
                   (x + ax + fx * 0.09, y + ay + fy * 0.09, az - 0.01),
                   (x + ax + fx * 0.21, y + ay + fy * 0.21, az + 0.02),
                   (x + ax + fx * 0.25, y + ay + fy * 0.25, az + 0.10)]
            tube('Jester %s shoe' % leg, toe, [0.075, 0.07, 0.04, 0], checks, sides=12,
                 smooth=True)
            sphere('Jester shoe bell', toe[-1], (0.025, 0.025, 0.025), gold, 12)
        # Pointed collar: alternating wine and cream points round the neck,
        # with gold bells on the front ones.
        for k in range(10):
            a = 2 * math.pi * k / 10 - math.pi / 2
            base = Vector((x + 0.10 * math.cos(a), y + 0.09 * math.sin(a), 0.85))
            tip = Vector((x + 0.22 * math.cos(a), y + 0.20 * math.sin(a), 0.75))
            cone('Jester collar point', base, tip, 0.055, 0, wine if k % 2 else linen, 8, False)
            if math.sin(a) < -0.3:
                sphere('Jester collar bell', tuple(tip), (0.022, 0.022, 0.022), gold, 12)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.165, minor_radius=0.02, location=(x, y, 0.58))
        finish(bpy.context.object, gold, True, 'Jester belt')
        # Sleeves in opposite colors, both arms spread wide with the
        # forearms raised and the palms up. Loose and puffed, gathered at
        # the wrist.
        for side, sleeve in ((-1, linen), (1, wine)):
            shoulder = Vector((x + side * 0.17, y, 0.84))
            elbow = Vector((x + side * 0.38, y - 0.02, 0.74))
            wrist = Vector((x + side * 0.47, y - 0.06, 0.88))
            tube('Jester sleeve', [shoulder, shoulder.lerp(elbow, 0.5), elbow,
                                   elbow.lerp(wrist, 0.5), wrist],
                 [0.06, 0.085, 0.075, 0.08, 0.045], sleeve, sides=14, smooth=True)
            sphere('Jester hand', (x + side * 0.49, y - 0.07, 0.93), (0.05, 0.045, 0.03), skin, 16)
        # Five glowing balls in flight, arching from hand to hand high over
        # the cap, clear of its bells.
        for px, py, pz in ((-0.55, -0.08, 1.12), (-0.48, -0.05, 1.52), (0.0, -0.02, 1.86),
                           (0.48, -0.05, 1.52), (0.55, -0.08, 1.12)):
            sphere('Jester juggling ball', (x + px, y + py, pz), (0.06, 0.06, 0.06), juggle, 20)

    def head(x, y):
        # A masquerade mask: a flat ivory plate held off the face, covering
        # the eyes and the bridge of the nose, its upper corners swept out
        # past the head into pointed wings, edged in gold, with dark
        # almond eyeholes. It curves less than the face, so it does not
        # wrap round the head like a headband.
        half = [(0.0, 0.040), (0.06, 0.045), (0.12, 0.060), (0.215, 0.115), (0.20, 0.060),
                (0.16, 0.005), (0.12, -0.035), (0.07, -0.045), (0.03, -0.030), (0.0, -0.020)]
        # Narrower wings: squeeze everything outside the eyeholes inward.
        half = [(u if u <= 0.07 else 0.07 + (u - 0.07) * 0.75, v) for u, v in half]
        outline = half + [(-u, v) for u, v in reversed(half[1:-1])]

        def on_mask(u, v, ahead=0.0):
            return (x + u, y - 0.168 - ahead + 0.30 - math.sqrt(0.30 ** 2 - u * u), 1.035 + v)

        verts = [on_mask(0.0, 0.01)] + [on_mask(u, v) for u, v in outline]
        n = len(outline)
        plate = mesh_object('Jester mask', verts,
                            [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)], mask, True)
        plate.modifiers.new('Mask thickness', 'SOLIDIFY').thickness = 0.014
        tube('Jester mask trim', [on_mask(u, v, 0.004) for u, v in outline + outline[:1]],
             [0.008] * (n + 1), gold, sides=6, smooth=True)
        for side in (-1, 1):
            sphere('Jester mask eyehole', on_mask(side * 0.06, 0.005, 0.006),
                   (0.034, 0.006, 0.018), eye, 12)
        # A two-pointed cap: a crown over the head and two drooping horns of
        # wine and cream, each ending in a gold bell.
        sphere('Jester cap crown', (x, y + 0.03, 1.13), (0.155, 0.15, 0.10), motley, 32)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.15, minor_radius=0.022,
                                         location=(x, y + 0.02, 1.11))
        bpy.context.object.scale.y = 0.95
        finish(bpy.context.object, gold, True, 'Jester cap band')
        for side, color in ((-1, wine), (1, linen)):
            horn = [(x + side * 0.06, y + 0.02, 1.15), (x + side * 0.18, y + 0.04, 1.27),
                    (x + side * 0.31, y + 0.05, 1.27), (x + side * 0.38, y + 0.03, 1.15),
                    (x + side * 0.39, y + 0.0, 1.05)]
            tube('Jester cap horn', horn, [0.11, 0.095, 0.075, 0.05, 0.02], color, sides=14,
                 smooth=True)
            sphere('Jester cap bell', horn[-1], (0.04, 0.04, 0.04), gold, 16)

    elf_figure(x, y, 'Jester', motley, skin, eye, body, head, skirt=(0.21, 0.19, 0.16),
               skirt_z=(0.40, 0.49, 0.58), ears=False,
               head_scale=member_head_scale('jester'))


def healer(x, y, tone, gender='female'):
    """Healer (H), a Stage 5 member: a temple healer of no real-world faith,
    in a long cream robe with a turquoise stole and silver fittings (not the
    Lifebringer's white and gold), a lowered hood and a thin silver circlet,
    shoulder-length hair. One hand holds a staff topped by a silver ring
    with a floating pale aqua drop crystal; the other is raised before the
    chest, palm out, with a small healing light. The game's own emblem, a
    drop inside a ring, is on the chest. `tone` picks one of `MEMBER_SKINS`;
    `gender` 'female' has the shoulder-length hair, 'male' short hair
    parted in the middle and a little broader shoulders.
    """
    robe = material('Healer cream robe', (0.86, 0.82, 0.72), 0.05, 0.6,
                    rim=(1.0, 0.97, 0.9), rim_strength=0.7)
    stole = material('Healer turquoise stole', (0.05, 0.40, 0.45), 0.05, 0.5,
                     rim=(0.6, 0.95, 1.0), rim_strength=0.8)
    silver = material('Healer silver', (0.80, 0.83, 0.88), roughness=0.25, metallic=0.9,
                      rim=(0.85, 0.95, 1.0), rim_strength=0.8)
    wood = material('Healer pale wood', (0.62, 0.48, 0.32), 0.0, 0.5,
                    rim=(1.0, 0.9, 0.7), rim_strength=0.6)
    glow = material('Healer aqua light', (0.30, 0.85, 1.0), 0.4, 0.1,
                    emission=(0.20, 0.75, 1.0), strength=0.7,
                    rim=(0.8, 1.0, 1.0), rim_strength=1.5)
    skin = material('Healer skin ' + tone, MEMBER_SKINS[tone], 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    hair = material('Healer dark hair', (0.10, 0.06, 0.04), 0.1, 0.45,
                    rim=(0.8, 0.7, 0.6), rim_strength=0.6, coat=0.3)
    eye = material('Healer eyes', (0.03, 0.02, 0.02), roughness=0.2, coat=1.0)

    def emblem(name, center, radius, drop_mat):
        """The drop-in-a-ring emblem, facing the front (-Y)."""
        bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=radius * 0.16,
                                         location=center, rotation=(math.pi / 2, 0, 0))
        finish(bpy.context.object, silver, True, name + ' ring')
        cx, cy, cz = center
        sphere(name + ' drop', (cx, cy, cz - radius * 0.2), (radius * 0.42,) * 3, drop_mat, 20)
        cone(name + ' drop tip', (cx, cy, cz - radius * 0.05), (cx, cy, cz + radius * 0.62),
             radius * 0.36, 0, drop_mat, 20, True)

    def robe_sleeve(side, shoulder, elbow, wrist):
        # Wide robe sleeves hanging with gravity: toward the wrist each
        # section grows taller than wide and drops so its top stays along
        # the arm while the cloth below hangs down, rather than flaring
        # evenly all round.
        shoulder, elbow, wrist = Vector(shoulder), Vector(elbow), Vector(wrist)
        points = [shoulder, shoulder.lerp(elbow, 0.5), elbow, elbow.lerp(wrist, 0.55), wrist]
        widths = [0.055, 0.062, 0.072, 0.082, 0.09]
        heights = [0.055, 0.068, 0.095, 0.135, 0.17]
        tube('Healer %s sleeve' % side,
             [p - Vector((0, 0, 0.8 * (h - w))) for p, w, h in zip(points, widths, heights)],
             list(zip(widths, heights)), robe, sides=16, smooth=True,
             up=(0, 0, 1))

    def body(x, y):
        # The lowered hood lies behind the neck; the stole hangs from a band
        # round the neck down the front in two broad strips.
        sphere('Healer lowered hood', (x, y + 0.11, 0.86), (0.18, 0.10, 0.08), robe, 24)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.12, minor_radius=0.03, location=(x, y, 0.87))
        finish(bpy.context.object, stole, True, 'Healer stole collar')
        for side in (-1, 1):
            tube('Healer stole strip', [(x + side * 0.08, y - 0.11, 0.86),
                                        (x + side * 0.08, y - 0.17, 0.60),
                                        (x + side * 0.08, y - 0.24, 0.12)],
                 [(0.045, 0.012)] * 3, stole, sides=8, smooth=True)
        emblem('Healer chest emblem', (x, y - 0.175, 0.72), 0.05, silver)
        # Staff in the right hand (screen left), its silver ring holding a
        # floating drop crystal above the head.
        # Held a little out from the body so the right forearm runs sideways
        # and its hanging sleeve shows, as the left one does.
        shaft = (x - 0.36, y - 0.10)
        tube('Healer staff', [(shaft[0], shaft[1], 0.0), (shaft[0], shaft[1], 0.70),
                              (shaft[0], shaft[1], 1.40)], [0.024, 0.024, 0.022], wood,
             sides=8, smooth=True)
        emblem('Healer staff head', (shaft[0], shaft[1], 1.52), 0.12, glow)
        robe_sleeve('right', (x - 0.17, y, 0.84), (x - 0.24, y + 0.01, 0.70),
                    (x - 0.32, y - 0.08, 0.77))
        sphere('Healer right hand', (shaft[0], shaft[1], 0.77), (0.045, 0.045, 0.045), skin, 16)
        # Left hand raised before the chest, palm out, with a soft light.
        robe_sleeve('left', (x + 0.17, y, 0.84), (x + 0.28, y - 0.04, 0.70),
                    (x + 0.22, y - 0.18, 0.82))
        sphere('Healer left hand', (x + 0.21, y - 0.23, 0.86), (0.045, 0.02, 0.055), skin, 16)
        sphere('Healer healing light', (x + 0.21, y - 0.31, 0.90), (0.05, 0.05, 0.05), glow, 20)

    def head(x, y):
        if gender == 'male':
            short_hair(x, y)
        else:
            long_hair(x, y)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.152, minor_radius=0.012,
                                         location=(x, y + 0.01, 1.10))
        finish(bpy.context.object, silver, True, 'Healer circlet')
        sphere('Healer circlet stone', (x, y - 0.143, 1.10), (0.022, 0.012, 0.03), glow, 12)

    def short_hair(x, y):
        # Short hair parted in the middle: two even halves meeting in a
        # shallow groove down the centre of the crown, falling to each side
        # over the temples to about the middle of the ear, and a short back
        # over the nape.
        sphere('Healer hair cap', (x, y + 0.035, 1.08), (0.152, 0.142, 0.125), hair, 32)
        for side in (-1, 1):
            sphere('Healer hair half', (x + side * 0.055, y - 0.01, 1.135), (0.10, 0.135, 0.075),
                   hair, 24)
            tube('Healer hair side', [(x + side * 0.10, y - 0.07, 1.12),
                                      (x + side * 0.142, y - 0.04, 1.06),
                                      (x + side * 0.145, y - 0.01, 1.00)],
                 [0.045, 0.04, 0.025], hair, sides=10, smooth=True)
        sphere('Healer hair nape', (x, y + 0.085, 1.02), (0.13, 0.08, 0.08), hair, 24)

    def long_hair(x, y):
        # Shoulder-length hair under a thin silver circlet.
        sphere('Healer hair cap', (x, y + 0.03, 1.08), (0.155, 0.145, 0.13), hair, 32)
        for side in (-1, 1):
            tube('Healer hair side', [(x + side * 0.12, y - 0.02, 1.06), (x + side * 0.14, y + 0.02, 0.96),
                                      (x + side * 0.13, y + 0.04, 0.90)], [0.05, 0.05, 0.035], hair,
                 sides=10, smooth=True)
        tube('Healer hair back', [(x, y + 0.10, 1.06), (x, y + 0.14, 0.96), (x, y + 0.13, 0.90)],
             [0.11, 0.10, 0.07], hair, sides=12, smooth=True)

    elf_figure(x, y, 'Healer', robe, skin, eye, body, head, ears=False,
               girth=1.08 if gender == 'male' else 1.0,
               head_scale=member_head_scale('healer'))


def sphere_shell(name, center, scale, mat, keep, thickness=0.02, reshape=None):
    """A thin shell of a sphere keeping only the faces whose unit-sphere
    center passes `keep(center)`: hoods and cloths over the head.
    `reshape(co)` can then move each unit-sphere vertex, returning a Vector."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=center)
    obj = bpy.context.object
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.delete(mesh, geom=[face for face in mesh.faces
                                 if not keep(face.calc_center_median())], context='FACES')
    if reshape:
        for vert in mesh.verts:
            vert.co = reshape(vert.co.copy())
    mesh.to_mesh(obj.data)
    mesh.free()
    obj.scale = scale
    finish(obj, mat, True, name)
    obj.modifiers.new('Shell thickness', 'SOLIDIFY').thickness = thickness
    return obj


def rogue(x, y, tone):
    """Rogue (R), a Stage 5 member: a thief who gets by on sharp eyes and
    tricks rather than force, carrying only a knife for work and
    self-defence. An assassin-like
    charcoal robe in one piece: a hood of one cloth over the head hanging
    down both sides over the ears, open in front, its dark lining shading
    the uncovered face, folding into a cowl round the neck; wide sleeves
    and a rope belt.
    Crouched with the knees bent out and leaning a little forward, one hand
    holds the knife up at face height, its blade glowing the fairies'
    cyan as a magic tool that sees through traps; the other is held out
    to say "wait" (it stops the party before danger). A small coil of rope
    hangs at the hip. Reads as neither man nor woman. `tone` picks one of
    `MEMBER_SKINS`.
    """
    charcoal = material('Rogue charcoal cloth', (0.045, 0.05, 0.065), 0.05, 0.7,
                        rim=(0.55, 0.65, 0.85), rim_strength=0.8)
    leather = material('Rogue brown leather', (0.22, 0.12, 0.05), 0.0, 0.5,
                       rim=(1.0, 0.75, 0.5), rim_strength=0.8)
    trousers = material('Rogue dark trousers', (0.07, 0.065, 0.075), 0.0, 0.7,
                        rim=(0.55, 0.6, 0.75), rim_strength=0.7)
    lining = material('Rogue hood lining', (0.02, 0.02, 0.025), roughness=0.8)
    rope = material('Rogue hemp rope', (0.72, 0.56, 0.32), 0.0, 0.6,
                    rim=(1.0, 0.9, 0.7), rim_strength=0.6)
    brass = material('Rogue brass fittings', (1.0, 0.78, 0.35), roughness=0.18, metallic=0.8,
                     emission=(1.0, 0.65, 0.25), strength=0.16,
                     rim=(1.0, 0.9, 0.6), rim_strength=1.6)
    # The same cyan glow as the Nomicon's runes and the Loop's ring.
    blade = material('Rogue knife cyan blade', (0.55, 0.85, 1.0), roughness=0.15, metallic=0.4,
                     emission=(0.1, 0.7, 1.0), strength=1.2,
                     rim=(0.1, 0.75, 1.0), rim_strength=2.0)
    rune = material('Rogue knife cyan rune', (0.1, 0.75, 1.0), emission=(0.1, 0.7, 1.0),
                    strength=3.0)
    skin = material('Rogue skin ' + tone, MEMBER_SKINS[tone], 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    eye = material('Rogue eyes', (0.02, 0.02, 0.02), roughness=0.15, coat=1.0)
    legs, head_start = set(), set()

    def body(x, y):
        # A low crouch, knees bent out to the sides (bent forward, toward
        # the camera, they looked thin and twisted), the left foot a little
        # ahead; these stay upright while the rest of the figure leans.
        start = set(bpy.data.objects)
        for side, step in ((-1, 0.02), (1, -0.06)):
            hip, knee = (x + side * 0.08, y, 0.42), (x + side * 0.16, y - 0.05 + step, 0.25)
            ankle = (x + side * 0.11, y + step, 0.07)
            tube('Rogue leg', [hip, knee, ankle], [0.085, 0.078, 0.068], trousers, sides=12,
                 smooth=True)
            tube('Rogue boot', [(ankle[0], ankle[1] + 0.03, 0.08), (ankle[0], ankle[1] - 0.06, 0.04),
                                (ankle[0], ankle[1] - 0.11, 0.03)], [0.07, 0.065, 0.045], charcoal,
                 sides=10, smooth=True)
        legs.update(set(bpy.data.objects) - start)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.175, minor_radius=0.018, location=(x, y, 0.58))
        finish(bpy.context.object, rope, True, 'Rogue rope belt')
        for dx in (-0.02, 0.02):
            tube('Rogue belt end', [(x + dx, y - 0.17, 0.57), (x + dx * 2, y - 0.19, 0.46),
                                    (x + dx * 2.5, y - 0.20, 0.38)], [0.016, 0.015, 0.012], rope,
                 sides=6, smooth=True)
        # The hood folds into a cowl round the neck.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.14, minor_radius=0.055, location=(x, y + 0.01, 0.88))
        finish(bpy.context.object, charcoal, True, 'Rogue cowl')
        sphere('Rogue pouch', (x + 0.14, y - 0.10, 0.52), (0.06, 0.05, 0.06), leather, 16)
        sphere('Rogue pouch clasp', (x + 0.14, y - 0.151, 0.53), (0.018, 0.009, 0.018), brass, 12)
        # A small coil of rope against the side of the left hip, hanging in
        # tall ovals with its axis turned 75 degrees from the front, nearly
        # sideways (the rings stand up, so their local Y is the height).
        coil = Vector((x + 0.21, y - 0.03, 0.46))
        for k in range(3):
            bpy.ops.mesh.primitive_torus_add(major_radius=0.07 - 0.01 * k, minor_radius=0.018,
                                             location=coil + Vector((0.012 * k, -0.006 * k, 0)),
                                             rotation=(math.pi / 2, 0, math.radians(75)))
            ring = finish(bpy.context.object, rope, True, 'Rogue rope coil')
            ring.scale = (1.0, 1.6, 1.0)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.035, minor_radius=0.009,
                                         location=(x + 0.21, y - 0.07, 0.56),
                                         rotation=(math.pi / 2, 0, 0))
        finish(bpy.context.object, brass, True, 'Rogue rope clip')
        # Right hand (screen left) raised beside the face, holding the knife
        # point up and a little outward.
        tube('Rogue right sleeve', [(x - 0.17, y, 0.84), (x - 0.34, y - 0.02, 0.86),
                                    (x - 0.36, y - 0.10, 1.06)], [0.055, 0.065, 0.08], charcoal,
             sides=12, smooth=True)
        sphere('Rogue right hand', (x - 0.36, y - 0.12, 1.10), (0.045, 0.045, 0.045), skin, 16)
        # The blade leans out to screen left: upright, the 60-degree view
        # foreshortened it to a stub.
        ahead = Vector((-0.65, -0.05, 0.75)).normalized()
        across = Vector((0.75, 0, 0.65)).normalized()
        guard = Vector((x - 0.38, y - 0.13, 1.13))
        grip = guard - ahead * 0.12
        tube('Rogue knife grip', [grip, guard], [0.022, 0.022], leather, sides=8, smooth=True)
        sphere('Rogue knife pommel gem', tuple(grip - ahead * 0.015), (0.03, 0.03, 0.03), rune, 16)
        tube('Rogue knife guard', [guard - across * 0.05, guard + across * 0.05], [0.015, 0.015],
             brass, sides=8, smooth=True)
        # A broad working blade, flat toward the camera, with a glowing rune
        # line down the middle.
        tip = guard + ahead * 0.32
        tube('Rogue knife blade', [guard, guard + ahead * 0.22, tip],
             [(0.008, 0.036), (0.008, 0.034), 0], blade, sides=4)
        tube('Rogue knife rune line', [guard + ahead * 0.03 - Vector((0, 0.008, 0)),
                                       guard + ahead * 0.21 - Vector((0, 0.008, 0))],
             [0.007, 0.005], rune, sides=6)
        # Left hand held out to the side at shoulder height, palm out: "wait".
        tube('Rogue left sleeve', [(x + 0.17, y, 0.84), (x + 0.34, y - 0.04, 0.80),
                                   (x + 0.42, y - 0.10, 0.92)], [0.055, 0.065, 0.08], charcoal,
             sides=12, smooth=True)
        sphere('Rogue left hand', (x + 0.44, y - 0.12, 0.96), (0.035, 0.05, 0.065), skin, 16)
        head_start.update(bpy.data.objects)

    def head(x, y):
        # The hood is one cloth joined over the head and hanging straight
        # down on both sides over the ears to the shoulders, open all down
        # the front below a point on the brow; the crown comes to only a
        # slight point at the back.
        # A near-black lining shows at its edges and shades the face.
        # (A round shell read as a helmet, a hem flared to the shoulders as
        # long hair, and a tall point as a costume cone.)
        def drape(co):
            t = max(0.0, co.z - 0.2) / 0.8
            co.y += 0.12 * t * t
            co.z += 0.08 * t * t
            # Draw the cloth at the brow point a little forward.
            brow = max(0.0, 1 - abs(co.x) / 0.3) * max(0.0, 1 - abs(co.z - 0.45) / 0.35)
            if co.y < 0:
                co.y -= 0.12 * brow
            if co.z < 0:
                co.x *= 1 - 0.15 * co.z
                co.z *= 2.3
            return co

        def front_open(c):
            # The opening is a triangle pointing up to the middle of the
            # brow, so the hood's edge slants down from there to each side.
            return not (c.y < -0.3 and c.z < 0.48 - 0.7 * abs(c.x)) and c.z > -0.9

        sphere_shell('Rogue hood', (x, y + 0.03, 1.06), (0.205, 0.20, 0.20), charcoal,
                     front_open, reshape=drape)
        sphere_shell('Rogue hood lining', (x, y + 0.03, 1.06), (0.19, 0.185, 0.19), lining,
                     front_open, 0.005, reshape=drape)

    upper = set(bpy.data.objects)
    elf_figure(x, y, 'Rogue', charcoal, skin, eye, body, head, skirt=(0.23, 0.19, 0.16),
               skirt_z=(0.32, 0.46, 0.58), ears=False,
               head_scale=member_head_scale('rogue'))
    # Lean the body forward over the bent knees, tilting the head back as
    # much so the eyes still face the camera. (Turning the figure to show
    # the lean in profile made it look like it was diving.)
    bpy.context.view_layer.update()
    figure = set(bpy.data.objects) - upper
    hip = Vector((x, y, 0.42 * ELF_STRETCH))
    lean = Matrix.Translation(hip) @ Matrix.Rotation(0.18, 4, 'X') @ Matrix.Translation(-hip)
    neck = lean @ Vector((x, y, 0.90 * ELF_STRETCH))
    unlean = Matrix.Translation(neck) @ Matrix.Rotation(-0.18, 4, 'X') @ Matrix.Translation(-neck)
    for obj in figure:
        if obj not in legs:
            obj.matrix_world = lean @ obj.matrix_world
        if obj not in head_start:
            obj.matrix_world = unlean @ obj.matrix_world


# The Dungeon Explorer's scales by model tone: dark teal, leaning blue,
# midway or leaning green (the job's three variants in place of skin tones).
EXPLORER_SCALES = {
    'light': (0.020, 0.115, 0.175),
    'medium': (0.022, 0.135, 0.130),
    'dark': (0.032, 0.145, 0.088),
}
EXPLORER_HEAD_TURN = math.radians(25)
# How far the head is raised on its longer neck, and moved forward.
EXPLORER_NECK_RAISE = 0.08
EXPLORER_HEAD_FORWARD = 0.01


def dungeon_explorer(x, y, tone):
    """Dungeon Explorer (D), a Stage 5 member: a dragon in a body close to a
    human's, a calm scholar of the dungeon who knows its hidden routes. A
    angular dragon head with the Dragon's (D) swept horns in whitish bone, turned
    aside and looking ahead, with dark eyes behind round gold-rimmed
    glasses; a slim build but for a thick neck, in matte, finely scaled dark
    teal, wearing the old caver's fitted light grey long-sleeved shirt; loose
    brown trousers gathered at the ankle, bare clawed feet and a long tail lying
    along the floor. The caver's gear is kept light: a harness belt with a
    few carabiners and a coil of twisted hemp rope slung over the right
    shoulder and across the chest. Both arms hang easy at the sides, claws
    showing. No wings, so it does not read as the monster. `tone` picks the
    scales' shade from EXPLORER_SCALES.
    """
    # Fine Voronoi cells in the bump read as small scales.
    scales = textured(material('Dungeon Explorer scales ' + tone, EXPLORER_SCALES[tone], 0.0,
                               0.55, rim=(0.45, 0.95, 0.90), rim_strength=0.7, coat=0.15),
                      35, 0.4)
    shirt = material('Dungeon Explorer light grey shirt', (0.36, 0.37, 0.39), 0.0, 0.55,
                     rim=(0.85, 0.87, 0.92), rim_strength=0.45)
    plates = material('Dungeon Explorer pale jaw', (0.30, 0.36, 0.28), 0.0, 0.45,
                      rim=(0.85, 0.95, 0.85), rim_strength=0.5, coat=0.3)
    # Whitish bone horns like the Dread Wyrm's, apart from the gold glasses;
    # bone claws also stand out on the dark scales.
    horn = material('Dungeon Explorer bone horns', (0.80, 0.76, 0.66), roughness=0.3,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    bone = material('Dungeon Explorer horn and claw', (0.72, 0.66, 0.52), 0.0, 0.3,
                    rim=(1.0, 0.95, 0.85), rim_strength=0.4, coat=0.5)
    # Soft, muted brown cloth.
    trousers = material('Dungeon Explorer brown trousers', (0.17, 0.11, 0.065), 0.0, 0.8,
                        rim=(0.90, 0.75, 0.60), rim_strength=0.45)
    webbing = material('Dungeon Explorer harness webbing', (0.06, 0.06, 0.07), 0.0, 0.5,
                       rim=(0.6, 0.6, 0.65), rim_strength=0.4)
    # Matte hemp; a bright yellow, smooth rope read as nylon.
    rope = material('Dungeon Explorer hemp rope', (0.50, 0.37, 0.19), 0.0, 0.85,
                    rim=(0.95, 0.85, 0.65), rim_strength=0.3)
    steel = material('Dungeon Explorer steel', (0.62, 0.63, 0.66), roughness=0.3,
                     metallic=0.8, rim=(0.95, 0.95, 1.0), rim_strength=0.6)
    gold = material('Dungeon Explorer gold glasses', (1.0, 0.74, 0.25), roughness=0.2,
                    metallic=1.0, rim=(1.0, 0.9, 0.6), rim_strength=0.8)
    lens = material('Dungeon Explorer glass lenses', (0.9, 0.95, 1.0), 1.0, 0.0)
    # Plain dark eyes like the human members', not the Dragon's glowing ones.
    eye = material('Dungeon Explorer eyes', (0.025, 0.02, 0.015), roughness=0.2, coat=1.0)
    dark = material('Dungeon Explorer nostrils', (0.01, 0.01, 0.01), roughness=0.6)

    def claws(base, direction, spread, length=0.05, radius=0.014):
        # Three bone claws from `base`, fanned along `spread`.
        for k in (-1, 0, 1):
            root = base + spread * (0.025 * k)
            cone('Dungeon Explorer claw', tuple(root),
                 tuple(root + (direction + spread * (0.25 * k)).normalized() * length),
                 radius, 0, bone, 8, True)

    def body(x, y):
        # The thick scaled neck rises out of the shirt's collar, broad at
        # its root and leaning a little forward; rounded shoulders slope from
        # the collar to the arms.
        tube('Dungeon Explorer neck', [(x, y, 0.82), (x, y - 0.012, 0.89), (x, y - 0.03, 0.97)],
             [(0.12, 0.105), (0.105, 0.092), (0.092, 0.085)], scales, sides=24, smooth=True)
        # The shirt over the upper back slopes up into the back of the neck.
        sphere('Dungeon Explorer upper back', (x, y + 0.03, 0.855), (0.15, 0.075, 0.065),
               shirt, 24)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.105, minor_radius=0.012,
                                         location=(x, y - 0.012, 0.89),
                                         rotation=(math.radians(-8), 0, 0))
        collar = finish(bpy.context.object, shirt, True, 'Dungeon Explorer collar')
        collar.scale.y = 0.9
        for side in (-1, 1):
            sphere('Dungeon Explorer shoulder', (x + side * 0.145, y - 0.005, 0.835),
                   (0.075, 0.07, 0.06), shirt, 24)
        # Loose trousers: a full seat and wide legs, gathered at the ankle
        # over bare clawed feet.
        tube('Dungeon Explorer hips', [(x, y, 0.34), (x, y, 0.46), (x, y, 0.58)],
             [(0.175, 0.14), (0.18, 0.145), (0.165, 0.135)], trousers, sides=24, smooth=True)
        for side in (-1, 1):
            hip, knee = (x + side * 0.09, y, 0.40), (x + side * 0.11, y - 0.01, 0.24)
            ankle = (x + side * 0.12, y, 0.10)
            tube('Dungeon Explorer leg', [hip, knee, (ankle[0], ankle[1], 0.13), ankle],
                 [0.10, 0.098, 0.092, 0.06], trousers, sides=16, smooth=True)
            tube('Dungeon Explorer ankle', [(ankle[0], ankle[1], 0.11), (ankle[0], ankle[1], 0.05)],
                 [0.048, 0.052], scales, sides=12, smooth=True)
            foot = Vector((ankle[0] + side * 0.01, ankle[1] - 0.06, 0.04))
            sphere('Dungeon Explorer foot', tuple(foot), (0.065, 0.095, 0.04), scales, 16)
            claws(foot + Vector((0, -0.08, 0.0)), Vector((side * 0.1, -1, -0.3)),
                  Vector((1, 0, 0)), 0.055, 0.015)
        # The harness belt, with carabiners on the left hip.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.175, minor_radius=0.02,
                                         location=(x, y, 0.53))
        belt = finish(bpy.context.object, webbing, True, 'Dungeon Explorer harness belt')
        belt.scale.y = 0.82
        for k in range(3):
            bpy.ops.mesh.primitive_torus_add(major_radius=0.03, minor_radius=0.007,
                                             location=(x + 0.05 + 0.045 * k, y - 0.15 + 0.02 * k,
                                                       0.47),
                                             rotation=(math.pi / 2, 0, math.radians(15 * k)))
            ring = finish(bpy.context.object, steel, True, 'Dungeon Explorer carabiner')
            ring.scale = (0.75, 1.3, 1.0)

        # The long tail: from the small of the back it sweeps out behind
        # and lies along the floor round to the left side (screen right),
        # the tip curling forward, with a row of small bone spikes.
        # Its run along the floor is 0.8 times as long as first built.
        tail = [Vector((x + 0.02 + (px - 0.02) * 0.8, y + 0.10 + (py - 0.10) * 0.8, pz))
                for px, py, pz in (
            (0.02, 0.10, 0.46), (0.10, 0.22, 0.34), (0.22, 0.30, 0.20), (0.38, 0.30, 0.10),
            (0.52, 0.22, 0.06), (0.60, 0.10, 0.05), (0.62, -0.02, 0.05), (0.60, -0.10, 0.05))]
        tail_radii = [(0.095, 0.085), (0.085, 0.075), (0.07, 0.062), (0.058, 0.05), (0.045, 0.038),
                      (0.034, 0.028), (0.022, 0.018), 0]
        tube('Dungeon Explorer tail', tail, tail_radii, scales, sides=16, smooth=True)
        for i in range(1, 6):
            rz = tail_radii[i][1]
            base = tail[i] + Vector((0, 0, rz * 0.8))
            ahead = (tail[i + 1] - tail[i - 1]).normalized()
            cone('Dungeon Explorer tail spike', tuple(base),
                 tuple(base + Vector((0, 0, 0.05 - 0.005 * i)) + ahead * 0.03),
                 0.03 - 0.003 * i, 0, bone, 6, False)

        # A coil of rope over the right shoulder (screen left), crossing the
        # chest to the left hip. Three strands make it read as a coil rather
        # than a sash. Each strand is three plies twisted round each other,
        # so it reads as a laid rope.
        center = Vector((x + 0.01, y, 0.69))
        along = Vector((0.165, 0, -0.19))
        across = along.cross(Vector((0, 1, 0))).normalized()
        steps, pitch = 240, 0.06
        for k in (-1, 0, 1):
            points = []
            for step in range(steps + 1):
                t = 2 * math.pi * step / steps
                points.append(center + along * math.cos(t)
                              + Vector((0, -(0.195 + 0.006 * k) * math.sin(t), 0))
                              + across * (0.026 * k))
            length = 0.0
            frames = []
            for i, point in enumerate(points):
                if i:
                    length += (point - points[i - 1]).length
                ahead = (points[min(i + 1, steps)] - points[max(i - 1, 0)]).normalized()
                side = ahead.cross(Vector((0, 0, 1))).normalized()
                frames.append((length, side, side.cross(ahead)))
            for ply in range(3):
                strands = []
                for point, (s, side, up) in zip(points, frames):
                    a = 2 * math.pi * (s / pitch + ply / 3)
                    strands.append(point + (side * math.cos(a) + up * math.sin(a)) * 0.008)
                tube('Dungeon Explorer rope ply', strands, [0.012] * len(strands), rope,
                     sides=6, smooth=True)

        # Both arms hang easy in the shirt's sleeves, a little away from the
        # body, the clawed hands open beside the hips.
        for side in (-1, 1):
            shoulder = Vector((x + side * 0.155, y - 0.01, 0.83))
            elbow = Vector((x + side * 0.225, y + 0.01, 0.67))
            wrist = Vector((x + side * 0.235, y - 0.04, 0.53))
            tube('Dungeon Explorer upper sleeve', [shoulder, elbow], [0.054, 0.048],
                 shirt, sides=16, smooth=True)
            sphere('Dungeon Explorer elbow', tuple(elbow), (0.048, 0.048, 0.048), shirt, 16)
            tube('Dungeon Explorer lower sleeve', [elbow, wrist], [0.048, 0.042],
                 shirt, sides=16, smooth=True)
            hand = wrist + Vector((0, -0.01, -0.04))
            sphere('Dungeon Explorer hand', tuple(hand), (0.045, 0.04, 0.05), scales, 16)
            claws(hand + Vector((0, -0.02, -0.04)), Vector((0, -0.25, -1)), Vector((1, 0, 0)),
                  0.045, 0.012)

    def head(x, y):
        # The Dragon's head (great_dragon), scaled to this head's size: one
        # wedge of flat-shaded facets from the skull to a short snout, a
        # lower jaw just open, eyes high on the sides and swept gold horns.
        # Built level: unlike the human members' faces it is turned aside,
        # so it is not tipped up to look at the camera (see the end).
        # elf_figure's round head sphere, just made, is narrowed into the
        # back of the skull.
        cranium = bpy.context.object
        cranium.scale = (0.115, 0.075, 0.12)
        # elf_figure's human eyes would be left behind when the head is
        # raised; this head has its own.
        for obj in [obj for obj in bpy.data.objects if obj.name.startswith('Dungeon Explorer eye')]:
            bpy.data.objects.remove(obj)
        cranium.location.y -= 0.05
        start = set(bpy.data.objects)
        tube('Dungeon Explorer skull',
             [(x, y - 0.02, 1.02), (x, y - 0.06, 1.04), (x, y - 0.17, 1.03),
              (x, y - 0.27, 1.0), (x, y - 0.30, 0.99)],
             [(0.10, 0.10), (0.12, 0.095), (0.10, 0.075), (0.06, 0.045), 0],
             scales, sides=8, twist=math.pi / 8)
        tube('Dungeon Explorer jaw', [(x, y - 0.02, 0.955), (x, y - 0.18, 0.93),
                                      (x, y - 0.28, 0.91)],
             [(0.09, 0.035), (0.075, 0.03), 0], plates, sides=6)
        for side in (-1, 1):
            sphere('Dungeon Explorer nostril', (x + side * 0.025, y - 0.28, 1.02),
                   (0.011, 0.009, 0.007), dark, 10)
            eye_at = Vector((x + side * 0.09, y - 0.12, 1.11))
            sphere('Dungeon Explorer dragon eye', tuple(eye_at), (0.03, 0.026, 0.028), eye, 16)
            # Small round gold rims standing upright in front of the eyes,
            # square to the level gaze, with lenses and temples.
            lens_at = eye_at + Vector((0, -0.04, 0.01))
            tip = Matrix.Rotation(math.radians(90), 4, 'X')
            bpy.ops.mesh.primitive_torus_add(major_radius=0.036, minor_radius=0.01,
                                             major_segments=32, minor_segments=10,
                                             location=tuple(lens_at))
            rim = finish(bpy.context.object, gold, True, 'Dungeon Explorer glasses rim')
            rim.rotation_euler = tip.to_euler()
            bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.033, depth=0.004,
                                                location=tuple(lens_at))
            glass = finish(bpy.context.object, lens, True, 'Dungeon Explorer glasses lens')
            glass.rotation_euler = tip.to_euler()
            tube('Dungeon Explorer glasses temple',
                 [lens_at + Vector((side * 0.036, 0.0, 0.0)), (x + side * 0.13, y - 0.12, 1.115),
                  (x + side * 0.125, y - 0.02, 1.09)], [0.007] * 3, gold, sides=6, smooth=True)
            # The Dragon's swept horns, at 0.8 times their length.
            root = Vector((x + side * 0.084, y - 0.057, 1.124))
            tube('Dungeon Explorer horn',
                 [root + (Vector(p) - root) * 0.8 for p in (
                     root, (x + side * 0.15, y + 0.06, 1.21), (x + side * 0.20, y + 0.195, 1.24),
                     (x + side * 0.227, y + 0.296, 1.208))],
                 [0.042, 0.034, 0.021, 0], horn, sides=6, smooth=True)
        # A short arched bridge between the inner edges of the rims.
        tube('Dungeon Explorer glasses bridge',
             [(x - 0.056, y - 0.16, 1.125), (x, y - 0.16, 1.14), (x + 0.056, y - 0.16, 1.125)],
             [0.008] * 3, gold, sides=6, smooth=True)
        # The head sits higher and a little forward on a longer neck, which
        # leans forward into the underside of the back of the skull.
        bpy.context.view_layer.update()
        parts = (set(bpy.data.objects) - start) | {cranium}
        raise_head = Matrix.Translation((0, -EXPLORER_HEAD_FORWARD, EXPLORER_NECK_RAISE))
        for obj in parts:
            obj.matrix_world = raise_head @ obj.matrix_world
        tube('Dungeon Explorer upper neck',
             [(x, y - 0.025, 0.86), (x, y - 0.03, 0.95),
              (x, y - 0.035 - EXPLORER_HEAD_FORWARD, 0.95 + EXPLORER_NECK_RAISE)],
             [(0.095, 0.09), (0.088, 0.083), (0.085, 0.08)], scales, sides=24, smooth=True)
        # The body faces front like the human members', but the head turns
        # 25 degrees to screen left, so the snout shows a little in profile, and
        # elf_figure's backward tilt is undone first, so it looks ahead.
        bpy.context.view_layer.update()
        parts = (set(bpy.data.objects) - start) | {cranium}
        neck = Vector((x, y, 0.90))
        turn = (Matrix.Translation(neck) @ Matrix.Rotation(0.6, 4, 'X')
                @ Matrix.Rotation(-EXPLORER_HEAD_TURN, 4, 'Z') @ Matrix.Translation(-neck))
        for obj in parts:
            obj.matrix_world = turn @ obj.matrix_world

    # A slimmer torso than elf_figure's own, narrowing to the shirt's collar.
    elf_figure(x, y, 'Dungeon Explorer', shirt, scales, eye, body, head, skirt=None, ears=False,
               torso=shirt, body_radii=[(0.15, 0.12), (0.17, 0.135), (0.155, 0.12), (0.10, 0.09)],
               head_scale=1.15)


def heavy_armor_materials(tone):
    """Materials shared by the Knight and the Guardian, so the two read as
    one order: plate and shield in a plain iron grey, lighter than the
    player's bluish steel, darker steel trim and boots, and red accents in
    place of any emblem. Nothing glows, so neither blade nor shield is
    mistaken for the player's blessed sword."""
    # Only partly metallic: fully metallic plate mirrored the dark studio and
    # the pink rim light; a near-white plate looked too white for iron.
    plate = material('Heavy armor iron plate', (0.62, 0.61, 0.59), roughness=0.32,
                     metallic=0.6, rim=(0.95, 0.95, 0.92), rim_strength=0.7)
    trim = material('Heavy armor steel trim', (0.20, 0.20, 0.22), roughness=0.3, metallic=0.9,
                    rim=(0.85, 0.85, 0.9), rim_strength=0.5)
    red = material('Heavy armor red accent', (0.48, 0.02, 0.03), 0.0, 0.45,
                   rim=(1.0, 0.5, 0.45), rim_strength=0.7, coat=0.3)
    skin = material('Heavy armor skin ' + tone, MEMBER_SKINS[tone], 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    eye = material('Heavy armor eyes', (0.03, 0.02, 0.02), roughness=0.2, coat=1.0)
    return plate, trim, red, skin, eye


def arm_plate(name, start, end, width, depth, mat):
    """An oval arm plate, full near the joint and tapered toward the end."""
    start, end = Vector(start), Vector(end)
    profile = ((0, 0.83, 0.85), (0.10, 0.93, 0.94), (0.40, 1, 1),
               (0.86, 0.82, 0.86), (1, 0.72, 0.76))
    return tube(name, [start.lerp(end, t) for t, _, _ in profile],
                [(width * w / 2, depth * d / 2) for _, w, d in profile],
                mat, sides=16, smooth=True)


def bone_rig(name, bones):
    """An armature from `bones`: bone name -> (head, tail, parent name or None)."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.collection.objects.link(rig)
    bpy.ops.object.select_all(action='DESELECT')
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    for bone_name, (head, tail, parent) in bones.items():
        bone = rig.data.edit_bones.new(bone_name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = rig.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    for pose_bone in rig.pose.bones:
        pose_bone.rotation_mode = 'QUATERNION'
    return rig


def tag_bone(start, bone):
    """Mark the objects made since the `start` object set to follow `bone`
    (see pose_parts()); those already marked keep their bone."""
    for obj in set(bpy.data.objects) - start:
        if 'rig_bone' not in obj:
            obj['rig_bone'] = bone


def pose_parts(rig, parts, turns):
    """Fix each part to the bone named by its 'rig_bone' mark, as the
    player's armor is (the meshes themselves do not bend), turn the joints,
    and leave the parts where the pose puts them, without the rig.

    `turns` gives per bone a list of (axis, degrees), the axis in the
    figure's own frame (X toward its left, -Y ahead, Z up) at rest, so a
    joint turns the same way wherever its parents have turned it: for a
    shin, positive about X bends the knee. In place of the list, a bone
    can be given ('aim', direction): it then points that way in the
    figure's frame after its parents have turned (give parents first).
    """
    bpy.context.view_layer.update()
    for obj in parts:
        world = obj.matrix_world.copy()
        obj.parent, obj.parent_type, obj.parent_bone = rig, 'BONE', obj['rig_bone']
        bpy.context.view_layer.update()
        obj.matrix_world = world
    for bone_name, axis_angles in turns.items():
        pose_bone = rig.pose.bones[bone_name]
        if axis_angles[0] == 'aim':
            bpy.context.view_layer.update()
            posed = pose_bone.matrix.copy()
            now = posed.col[1].to_3d()
            turn = now.rotation_difference(Vector(axis_angles[1])).to_matrix().to_4x4()
            head = posed.translation.copy()
            pose_bone.matrix = Matrix.Translation(head) @ turn @ Matrix.Translation(-head) @ posed
            continue
        rest = pose_bone.bone.matrix_local.to_3x3()
        for axis, degrees in axis_angles:
            turn = Quaternion(axis, math.radians(degrees)).to_matrix()
            pose_bone.rotation_quaternion = ((rest.inverted() @ turn @ rest).to_quaternion()
                                             @ pose_bone.rotation_quaternion)
    bpy.context.view_layer.update()
    for obj in parts:
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = world
        del obj['rig_bone']
    bpy.data.objects.remove(rig)


def heavy_armor_figure(x, y, prefix, mats, legs, body, head, girth=1.0, boot=1.0,
                       head_scale=1.0, pose=None, eyes_closed=False,
                       pauldron_edges=True, pauldron_height=0.07):
    """The armored members' figure, first modelled on an earlier player:
    legs from the given (hip, knee, ankle) per side ending in round boots
    (`boot` scales them), a fitted breastplate over a flared hip plate,
    a red belt, round pauldrons edged in red, and the player's block helm, here
    open in front so the face shows. No cloak and no visor fins, which are
    the player's. `body(x, y, radius)` adds the arms and anything held;
    `head(x, y)` adds to the helm, and `head_scale` scales the helm and
    head about the neck. Returns nothing; like the player, the body is
    stretched upward and the head tilted back.

    With `pose` (bone name -> list of (axis, degrees), see pose_parts()),
    the figure is built on a skeleton like the player's instead and posed,
    neither stretched nor tilted; then `body` returns the arms' joints,
    {'L': (shoulder, elbow, hand), 'R': ...}, and marks its parts with
    tag_bone() (unmarked ones follow the chest). The legs are then two
    plates each, with a round knee between them, so the knee can bend.
    `eyes_closed` draws each eye as a short dark line bowed downward;
    `pauldron_edges=False` leaves out the pauldrons' red edges, and
    `pauldron_height` is their half height (half width 0.14).
    """
    plate, trim, red, skin, eye = mats
    body_start = set(bpy.data.objects)
    for side, (hip, knee, ankle) in zip('RL', legs):
        start = set(bpy.data.objects)
        if pose is None:
            tube(prefix + ' leg', [hip, knee, ankle], [0.085, 0.078, 0.07], plate, sides=16,
                 smooth=True)
        else:
            tube(prefix + ' thigh', [hip, knee], [0.085, 0.078], plate, sides=16, smooth=True)
            tag_bone(start, 'thigh.' + side)
            start = set(bpy.data.objects)
            sphere(prefix + ' knee', knee, (0.078,) * 3, plate, 20)
            tube(prefix + ' shin', [knee, ankle], [0.078, 0.07], plate, sides=16, smooth=True)
            tag_bone(start, 'shin.' + side)
            start = set(bpy.data.objects)
        sphere(prefix + ' boot', (ankle[0], ankle[1] - 0.03, 0.04),
               (0.075 * boot, 0.09 * boot, 0.045 * boot), trim, 20)
        tag_bone(start, 'foot.' + side)
    radius = 0.24 * girth
    pelvis_start = set(bpy.data.objects)

    def torso_plate(name, sections, mat):
        # Half-width and half-depth are relative to the shoulder span.
        return tube(prefix + ' ' + name, [(x, y, z) for z, _, _ in sections],
                    [(radius * width, radius * depth) for _, width, depth in sections],
                    mat, sides=12, smooth=True)

    torso_plate('breastplate', [(0.371, 0.67, 0.47), (0.41, 0.73, 0.54),
                               (0.50, 0.94, 0.69), (0.58, 1.02, 0.76),
                               (0.63, 0.94, 0.65), (0.66, 0.77, 0.50)], plate)
    torso_plate('hip plate', [(0.30, 0.91, 0.60), (0.32, 0.89, 0.59),
                              (0.36, 0.70, 0.47), (0.38, 0.66, 0.46)], trim)
    torso_plate('red waist belt', [(0.353, 0.71, 0.50), (0.361, 0.73, 0.52),
                                   (0.383, 0.72, 0.51), (0.391, 0.71, 0.50)], red)
    block(prefix + ' belt buckle', (x, y - radius * 0.51, 0.372),
          (0.073, 0.026, 0.039), plate, 0.008)
    # The breastplate reaches below the belt; it still moves with the chest.
    for obj in set(bpy.data.objects) - pelvis_start:
        obj['rig_bone'] = 'chest' if obj.name == prefix + ' breastplate' else 'pelvis'
    for side in (-1, 1):
        shoulder = (x + side * (radius + 0.03), y - 0.05, 0.63)
        # Darker than the plate, like the player's iron pauldrons.
        sphere(prefix + ' pauldron', shoulder, (0.14, 0.14, pauldron_height), trim, 24)
        if pauldron_edges:
            bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.016,
                                             location=(shoulder[0], shoulder[1], 0.605))
            finish(bpy.context.object, red, True, prefix + ' pauldron red edge')
    arms = body(x, y, radius)
    bpy.context.view_layer.update()
    start = set(bpy.data.objects)
    if pose is None:
        for obj in start - body_start:
            obj.matrix_world = (Matrix.Translation((x, y, 0))
                                @ Matrix.Diagonal((1, 1, ELF_STRETCH, 1))
                                @ Matrix.Translation((-x, -y, 0)) @ obj.matrix_world)
    else:
        tag_bone(body_start, 'chest')
    # The player's helm with the faceplate left out and an opening cut into
    # its front, its inner walls dark steel; a round head, like the other
    # characters', sits inside with its face just behind the helm's front,
    # so the opening's edges shade it. (A face pressed onto the helm's flat
    # front looked flat.)
    helm = block(prefix + ' helm', (x, y - 0.04, 0.83), (0.34, 0.32, 0.34), plate, 0.10)
    # Round the helm's edges first; beveled after the cut, the narrow frame
    # beside the opening clamped the rounding away.
    bpy.context.view_layer.objects.active = helm
    bpy.ops.object.modifier_apply(modifier='Rounded edges')
    # The opening stops just above the eyes, so the helm covers the brow.
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y - 0.14, 0.765))
    cutter = bpy.context.object
    cutter.scale = (0.29, 0.16, 0.18)
    cutter.data.materials.append(trim)
    cut = helm.modifiers.new('Face opening', 'BOOLEAN')
    cut.object = cutter
    cut.solver = 'EXACT'
    cut.material_mode = 'TRANSFER'
    bpy.context.view_layer.objects.active = helm
    bpy.ops.object.modifier_move_to_index(modifier=cut.name, index=0)
    bpy.ops.object.modifier_apply(modifier=cut.name)
    bpy.data.objects.remove(cutter)
    sphere(prefix + ' head', (x, y - 0.04, 0.80), (0.15, 0.15, 0.15), skin, 32)
    for side in (-1, 1):
        if not eyes_closed:
            sphere(prefix + ' eye', (x + side * 0.06, y - 0.175, 0.815),
                   (0.025, 0.012, 0.032), eye, 12)
            continue
        # The closed lid: a line on the face, lowest in the middle.
        centre = Vector((x, y - 0.04, 0.80))
        line = []
        for dx, dz in ((-0.028, 0.012), (-0.014, 0.003), (0, 0), (0.014, 0.003), (0.028, 0.012)):
            dx += side * 0.06
            dz += 0.002
            depth = math.sqrt(0.15 ** 2 - dx * dx - dz * dz) + 0.004
            line.append(centre + Vector((dx, -depth, dz)))
        tube(prefix + ' closed eye', line, [0.005, 0.007, 0.007, 0.007, 0.005], eye, sides=8,
             smooth=True)
    head(x, y)
    neck = Vector((x, y, 0.66))
    if pose is None:
        transform_new(start, Matrix.Translation((0, 0, neck.z * (ELF_STRETCH - 1)))
                      @ Matrix.Translation(neck) @ Matrix.Rotation(-0.6, 4, 'X')
                      @ Matrix.Scale(head_scale, 4) @ Matrix.Translation(-neck))
        return
    transform_new(start, Matrix.Translation(neck) @ Matrix.Scale(head_scale, 4)
                  @ Matrix.Translation(-neck))
    tag_bone(start, 'head')
    # The skeleton: bones run from each joint to the next, as in the player's.
    pelvis = Vector((x, y, 0.36))
    bones = {'pelvis': (pelvis, pelvis + Vector((0, 0, 0.10)), None),
             'chest': (pelvis + Vector((0, 0, 0.10)), neck, 'pelvis'),
             'head': (neck, neck + Vector((0, 0, 0.25)), 'chest')}
    for side, (hip, knee, ankle) in zip('RL', legs):
        ankle = Vector(ankle)
        bones.update({'thigh.' + side: (Vector(hip), Vector(knee), 'pelvis'),
                      'shin.' + side: (Vector(knee), ankle, 'thigh.' + side),
                      'foot.' + side: (ankle, ankle + Vector((0, -0.10, -0.02)), 'shin.' + side)})
    for side, (shoulder, elbow, hand) in arms.items():
        shoulder, elbow, hand = Vector(shoulder), Vector(elbow), Vector(hand)
        bones.update({'upper_arm.' + side: (shoulder, elbow, 'chest'),
                      'forearm.' + side: (elbow, hand, 'upper_arm.' + side),
                      'hand.' + side: (hand, hand + (hand - elbow).normalized() * 0.08,
                                       'forearm.' + side)})
    parts = set(bpy.data.objects) - body_start
    pose_parts(bone_rig(prefix + ' rig', bones), parts, pose)


# The Knight is built larger than the player and the Guardian; its helm is
# brought back to their size so only the body reads as larger.
KNIGHT_HEAD_SCALE = 1.42 / 1.70


def armor_collar(x, y, prefix, plate, red, trim, girth=1.05):
    """A large plate collar (gorget) over the top of the breastplate of the
    Knight and the Guardian, after a suit of armour the user showed: it
    closes round the neck and flares out over the chest and shoulders,
    dipping to a blunt point in front and rising a little at the back, with
    a dark lame line across it and a red edge at the bottom. Its flare is
    sized for the Knight's `girth` (heavy_armor_figure()) and widens with it;
    the neck stays one size."""
    # (height, half-width, half-depth, extra dip in front)
    widen = girth / 1.05
    rings = [(0.575, 0.27 * widen, 0.205 * widen, 0.05), (0.62, 0.255 * widen, 0.195 * widen, 0.03),
             (0.665, 0.205 * widen, 0.155 * widen, 0.01), (0.70, 0.135, 0.118, 0.0),
             (0.73, 0.12, 0.105, 0.0)]
    count = 32

    def point(z, rx, ry, dip, k):
        a = 2 * math.pi * k / count
        front = max(0.0, -math.sin(a))
        # Shorter and closer in at the back, so it does not stand out
        # behind the breastplate (the wounded Knight lies on its back).
        back = max(0.0, math.sin(a)) ** 2 * dip / 0.05
        return Vector((x + rx * math.cos(a), y + (ry - 0.02 * back) * math.sin(a),
                       z - dip * front * front + 0.05 * back))

    vertices = [point(*ring, k) for ring in rings for k in range(count)]
    faces = [(r * count + k, r * count + (k + 1) % count, (r + 1) * count + (k + 1) % count,
              (r + 1) * count + k) for r in range(len(rings) - 1) for k in range(count)]
    collar = mesh_object(prefix + ' collar', vertices, faces, plate, True)
    solid = collar.modifiers.new('Plate thickness', 'SOLIDIFY')
    solid.thickness = 0.012
    collar.modifiers.new('Smooth plate', 'SUBSURF').levels = 1
    for ring, mat, radius in ((rings[0], red, 0.014), (rings[2], trim, 0.008)):
        z, rx, ry, dip = ring
        edge = [point(z, rx + 0.004, ry + 0.004, dip, k) for k in range(count + 1)]
        tube(prefix + ' collar edge', edge, [radius] * len(edge), mat, sides=8, smooth=True)


# The wounded Knight of Stage 9, lying on its back (see knight()): per bone,
# turns as (axis, degrees) in the standing figure's frame (pose_parts()).
KNIGHT_WOUNDED_POSE = {
    'chest': [((1, 0, 0), 0)],
    'head': [((0, 0, 1), -25), ((1, 0, 0), 15)],
    # The right knee drawn up, the left leg out and a little bent, both
    # boots on the floor: the hips lie high on the thick body, so the thighs
    # turn toward the back (the floor) for the feet to reach it.
    'thigh.R': [((1, 0, 0), 5), ((0, 1, 0), 10)],
    'shin.R': [((1, 0, 0), 100)],
    'foot.R': [((1, 0, 0), 5)],
    'thigh.L': [((1, 0, 0), 20), ((0, 1, 0), -12)],
    'shin.L': [((1, 0, 0), 25)],
    'foot.L': [((1, 0, 0), 25)],
    # Both hands on the wound: the right arm down along the side, its
    # forearm across the belly (the body is too thick for the arm to lie
    # on the floor: from the shoulder it could only prop the body up), the
    # left hand pressed to the side.
    'upper_arm.R': ('aim', (-0.25, 0.15, -0.95)),
    'forearm.R': ('aim', (0.80, -0.58, -0.15)),
    # The left elbow down toward the floor, below the fist.
    'upper_arm.L': ('aim', (0.25, 0.25, -0.93)),
    'forearm.L': ('aim', (-0.63, -0.71, -0.31)),
}
# The lying figure is turned so its head points this way on the floor
# (degrees from screen up, clockwise).
KNIGHT_WOUNDED_HEADING = 112


def knight(x, y, tone, pose=None):
    """Knight (K), a Stage 5 member who adds its level, from 50 up, to the
    player's attack. A tall, proud veteran in heavy iron plate, built like
    the player but with no cloak and no shield: one great sword held
    straight up in the right hand (screen left), the left fist on the hip. The
    helm is open in front and carries a short red plume. Red accents (plume,
    belt, the collar's edge, grip) are shared with the Guardian in place of
    an emblem. `tone` picks one of `MEMBER_SKINS`.

    `pose='wounded'` builds it on its skeleton instead (heavy_armor_figure())
    in KNIGHT_WOUNDED_POSE and lays it on its back on the floor, centred on
    (x, y), for Stage 9's wounded Knights: without its sword, eyes closed.
    Like the Guardian, it wears a plate collar (armor_collar()), whose red
    edge replaces the pauldrons', and full (not flat) pauldrons. The
    wounded Knight's right gauntlet is smaller.
    """
    mats = heavy_armor_materials(tone)
    plate, trim, red = mats[:3]
    figure_start = set(bpy.data.objects)
    blade = material('Knight great sword blade', (0.70, 0.71, 0.73), roughness=0.25,
                     metallic=0.6, rim=(0.95, 0.97, 1.0), rim_strength=1.0)

    def body(x, y, radius):
        # Right arm (screen left) out to the side, the forearm up, holding
        # the great sword straight up.
        hand = Vector((x - 0.44, y - 0.12, 0.84))
        elbow = (x - 0.44, y - 0.08, 0.62)
        right_shoulder = (x - radius - 0.03, y - 0.05, 0.60)
        start = set(bpy.data.objects)
        arm_plate('Knight right upper arm', right_shoulder, elbow, 0.17, 0.18, plate)
        tag_bone(start, 'upper_arm.R')
        start = set(bpy.data.objects)
        if pose is not None:
            # Fills the elbow when it turns; hidden inside the plates at rest.
            sphere('Knight right elbow', elbow, (0.06,) * 3, plate, 16)
        arm_plate('Knight right forearm', elbow, hand, 0.16, 0.17, plate)
        tag_bone(start, 'forearm.R')
        start = set(bpy.data.objects)
        # Smaller when wounded: at the end of the outstretched arm it looked
        # larger than the left one, half hidden at the side.
        sphere('Knight right gauntlet', tuple(hand), (0.08 if pose is None else 0.065,) * 3,
               trim, 16)
        tag_bone(start, 'hand.R')
        armor_collar(x, y, 'Knight', plate, red, trim)
        sword_start = set(bpy.data.objects)
        ahead = Vector((0, 0, 1))
        across = Vector((1, 0, 0))
        guard = hand + ahead * 0.07
        tube('Knight sword grip', [hand - ahead * 0.09, guard], [0.022, 0.022], red, sides=8)
        sphere('Knight sword pommel', tuple(hand - ahead * 0.12), (0.035,) * 3, trim, 12)
        tube('Knight sword guard', [guard + across * 0.13, guard - across * 0.13],
             [0.025, 0.025], trim, sides=6)
        # Thin across the view, broad facing the camera.
        tube('Knight sword blade', [guard + ahead * 0.02, guard + ahead * 0.72,
                                    guard + ahead * 0.85],
             [(0.06, 0.014), (0.052, 0.014), 0], blade, sides=4)
        transform_new(sword_start, Matrix.Translation(hand) @ Matrix.Scale(0.90, 4, ahead)
                      @ Matrix.Translation(-hand))
        tag_bone(sword_start, 'hand.R')
        if pose is not None:
            # The wounded Knight has lost its sword.
            for obj in set(bpy.data.objects) - sword_start:
                bpy.data.objects.remove(obj)
        # Left fist on the hip, the elbow out.
        left_shoulder = (x + radius + 0.03, y - 0.05, 0.60)
        left_elbow = (x + 0.42, y - 0.02, 0.48)
        left_hand = (x + radius + 0.01, y - 0.10, 0.40)
        start = set(bpy.data.objects)
        arm_plate('Knight left upper arm', left_shoulder, left_elbow, 0.17, 0.18, plate)
        tag_bone(start, 'upper_arm.L')
        start = set(bpy.data.objects)
        if pose is not None:
            sphere('Knight left elbow', left_elbow, (0.06,) * 3, plate, 16)
        arm_plate('Knight left forearm', left_elbow, left_hand, 0.16, 0.17, plate)
        tag_bone(start, 'forearm.L')
        start = set(bpy.data.objects)
        sphere('Knight left gauntlet', (x + radius, y - 0.11, 0.39), (0.08, 0.075, 0.08), trim, 16)
        tag_bone(start, 'hand.L')
        return {'R': (right_shoulder, elbow, hand), 'L': (left_shoulder, left_elbow, left_hand)}

    def head(x, y):
        # A short red plume from a steel socket on the crown, arcing back
        # and falling toward screen right.
        block('Knight plume socket', (x, y - 0.06, 1.005), (0.06, 0.10, 0.04), trim, 0.012)
        root = Vector((x, y - 0.08, 1.02))
        tube('Knight red plume', [root + Vector(offset) for offset in (
            (0, 0, 0), (0.01, 0.07, 0.06), (0.05, 0.15, 0.05), (0.11, 0.20, -0.03),
            (0.15, 0.21, -0.13), (0.165, 0.20, -0.22))],
             [0.035, 0.06, 0.07, 0.065, 0.05, 0], red, sides=12, smooth=True, flat=0.8)

    heavy_armor_figure(x, y, 'Knight', mats, [
        ((x + side * 0.10, y, 0.36), (x + side * 0.11, y - 0.01, 0.18),
         (x + side * 0.12, y - 0.01, 0.06)) for side in (-1, 1)], body, head, girth=1.05,
        head_scale=KNIGHT_HEAD_SCALE,
        pose=None if pose is None else {'wounded': KNIGHT_WOUNDED_POSE}[pose],
        eyes_closed=pose is not None, pauldron_edges=False, pauldron_height=0.10)
    if pose is None:
        return
    # Lay the figure on its back (its front up), head toward the heading,
    # resting on the floor and centred on (x, y).
    parts = [obj for obj in set(bpy.data.objects) - figure_start if obj.type == 'MESH']
    transform_new(figure_start, Matrix.Rotation(-math.radians(KNIGHT_WOUNDED_HEADING), 4, 'Z')
                  @ Matrix.Rotation(-math.pi / 2, 4, 'X') @ Matrix.Translation((-x, -y, -0.36)))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in parts:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        points += [evaluated.matrix_world @ v.co for v in mesh.vertices]
        evaluated.to_mesh_clear()
    low = Vector([min(p[k] for p in points) for k in range(3)])
    high = Vector([max(p[k] for p in points) for k in range(3)])
    transform_new(figure_start, Matrix.Translation(
        (x - (low.x + high.x) / 2, y - (low.y + high.y) / 2, -low.z)))


def guardian(x, y, tone):
    """Guardian (G), a Stage 5 member who halves the barriers' extra damage
    and cuts caltrop damage to a third. Pictured as one shield of a Roman
    testudo: built like the player in the Knight's iron plate and open helm
    (without the plume), broad and low, crouched with the knees out behind a
    great shield held in both hands. The shield is a flat board, wider than
    the body, whose two ends bend back a little toward the body, like the
    bracket "〔" seen from above; straight edges and corners so shields would
    join without gaps. No weapon and no cloak. Heavy steel boots (proof
    against caltrops). The Knight's plate collar and full pauldrons.
    `tone` picks one of `MEMBER_SKINS`.
    """
    mats = heavy_armor_materials(tone)
    plate, trim, red = mats[:3]

    def body(x, y, radius):
        armor_collar(x, y, 'Guardian', plate, red, trim, girth=1.15)
        # Both arms reach forward to the shield's grips.
        for side in (-1, 1):
            elbow = (x + side * (radius + 0.06), y - 0.18, 0.46)
            arm_plate('Guardian upper arm', (x + side * (radius + 0.03), y - 0.05, 0.60), elbow,
                      0.18, 0.19, plate)
            arm_plate('Guardian forearm', elbow, (x + side * 0.16, y - 0.30, 0.44), 0.17, 0.18, plate)

    heavy_armor_figure(x, y, 'Guardian', mats, [
        ((x + side * 0.11, y, 0.36), (x + side * 0.19, y - 0.04, 0.20),
         (x + side * 0.15, y, 0.06)) for side in (-1, 1)], body, lambda x, y: None,
        girth=1.15, boot=1.4, pauldron_edges=False, pauldron_height=0.10)
    # The shield is built after the stretch, so it stays broad. Seen from
    # above it is a flat board with both ends bent back toward the body;
    # it faces straight ahead, leaned back a little toward the camera. Seen
    # from the front it is a shogi piece upside down, kept squarish: a
    # straight top, upright sides of even width, then two shallow slopes to
    # a blunt point. It is a little wider than the arms' span, so it sticks
    # out on both sides, and sits a little toward the left hand (screen right).
    half_flat, end, bend, height = 0.36 * 0.96, 0.14 * 0.96, math.radians(40), 0.74
    profile = [(-half_flat - end * math.cos(bend), end * math.sin(bend)), (-half_flat, 0.0),
               (half_flat, 0.0), (half_flat + end * math.cos(bend), end * math.sin(bend))]
    lengths = [(Vector(b) - Vector(a)).length for a, b in zip(profile, profile[1:])]
    total = sum(lengths)
    shield_center = Vector((x + 0.08, y - 0.40, 0.50))
    place = Matrix.Translation(shield_center) @ Matrix.Rotation(-0.15, 4, 'X')

    def point(s, z, front=0.0):
        """The point `s` along the profile from the right (screen left) end,
        at height `z`, moved `front` out of the board's front face."""
        for (a, b), length in zip(zip(profile, profile[1:]), lengths):
            if s <= length + 1e-9 or b == profile[-1]:
                a, b = Vector(a), Vector(b)
                along = (b - a).normalized()
                normal = Vector((along.y, -along.x))
                flat_point = a + along * min(s, length) + normal * front
                return place @ Vector((flat_point.x, flat_point.y, z))
            s -= length

    # The outline as (s, z) on the unbent board.
    top, middle = height / 2, total / 2
    point_height = middle * math.tan(0.22)
    outline = [(0.0, top), (total, top), (total, -top + point_height), (middle, -top),
               (0.0, -top + point_height)]
    corners = [sum(lengths[:k]) for k in range(len(profile))]

    def clip(polygon, low, high):
        """The part of a convex (s, z) polygon between s = `low` and `high`."""
        for keep, edge in ((lambda p: p[0] >= low, low), (lambda p: p[0] <= high, high)):
            kept = []
            for p, q in zip(polygon, polygon[1:] + polygon[:1]):
                if keep(p):
                    kept.append(p)
                if keep(p) != keep(q):
                    t = (edge - p[0]) / (q[0] - p[0])
                    kept.append((edge, p[1] + t * (q[1] - p[1])))
            polygon = kept
        return polygon

    def surface(name, polygons, mat, front):
        """Flat faces for convex (s, z) polygons, split at the bends so each
        piece lies on one flat part of the board."""
        vertices, faces, index = [], [], {}
        for polygon in polygons:
            for low, high in zip(corners, corners[1:]):
                face = []
                for s, z in clip(polygon, low, high):
                    key = (round(s, 6), round(z, 6))
                    if key not in index:
                        index[key] = len(vertices)
                        vertices.append(tuple(point(s, z, front)))
                    if index[key] not in face:
                        face.append(index[key])
                if len(face) >= 3:
                    faces.append(tuple(face))
        return mesh_object(name, vertices, faces, mat, False)

    def inset(polygon, distance):
        """A convex (s, z) polygon moved in by `distance` on every side."""
        area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(polygon, polygon[1:] + polygon[:1]))
        sign = 1 if area > 0 else -1
        lines = []
        for p, q in zip(polygon, polygon[1:] + polygon[:1]):
            ds, dz = q[0] - p[0], q[1] - p[1]
            length = math.hypot(ds, dz)
            lines.append(((p[0] - dz / length * sign * distance,
                           p[1] + ds / length * sign * distance), (ds, dz)))
        moved = []
        for (p1, d1), (p2, d2) in zip(lines[-1:] + lines[:-1], lines):
            t = (((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0])
                 / (d1[0] * d2[1] - d1[1] * d2[0]))
            moved.append((p1[0] + t * d1[0], p1[1] + t * d1[1]))
        return moved

    shield_start = set(bpy.data.objects)
    board = surface('Guardian shield board', [outline], plate, 0.0)
    solid = board.modifiers.new('Shield thickness', 'SOLIDIFY')
    solid.thickness = 0.04
    # Steel rim round the edge, following the bends.
    rim = []
    for p, q in zip(outline, outline[1:] + outline[:1]):
        rim.append(p)
        crossings = sorted((s for s in corners if min(p[0], q[0]) < s < max(p[0], q[0])),
                           reverse=q[0] < p[0])
        rim += [(s, p[1] + (s - p[0]) / (q[0] - p[0]) * (q[1] - p[1])) for s in crossings]
    rim.append(outline[0])
    tube('Guardian shield rim', [point(s, z) for s, z in rim], [0.03] * len(rim), trim, sides=6)
    # A broad flat red band inside the rim, all the way round.
    outer, inner = inset(outline, 0.035), inset(outline, 0.155)
    count = len(outline)
    surface('Guardian shield red band',
            [[outer[k], outer[(k + 1) % count], inner[(k + 1) % count], inner[k]]
             for k in range(count)], red, 0.012)
    transform_new(shield_start, Matrix.Translation(shield_center)
                  @ Matrix.Scale(0.95, 4, Vector((1, 0, 0)))
                  @ Matrix.Translation(-shield_center))


def pegasus(x, y):
    """Pegasus fairy: a small, slender fairy horse of glowing pearl,
    hovering with legs tucked under, on wide feathered wings large for its
    body, with a full mane and green resin hooves.
    """
    # Opaque, with a softer rim and a light coat: thin parts (the lower legs,
    # the neck) looked like glass when the pearl let light through or its
    # coat mirrored the dark studio.
    pearl = material('Pegasus fairy pearl', (0.78, 0.84, 0.95), 0.0, 0.4,
                     emission=(0.75, 0.9, 1.0), strength=0.04,
                     rim=(0.6, 0.95, 1.0), rim_strength=0.8, coat=0.2)
    wisp = fairy_green('Pegasus deep green mane', 0.5, trim=True)
    feather = material('Pegasus flight feathers', (0.56, 0.90, 0.76), roughness=0.78,
                       emission=(0.5, 1.0, 0.65), strength=0.06)
    covert = material('Pegasus coverts', (0.23, 0.68, 0.46), roughness=0.75)
    eye = material('Pegasus eyes', (0.02, 0.03, 0.06), roughness=0.2, coat=1.0)
    green = fairy_green('Pegasus deep green hooves', 0.5, trim=True)
    # Slender body, neck and head melted into one shape; head toward -Y with
    # a short muzzle.
    body = [((0, -0.12, 0.58), 0.25), ((0, 0.02, 0.56), 0.26), ((0, 0.16, 0.55), 0.25),
            ((0, 0.30, 0.56), 0.23), ((0, -0.22, 0.70), 0.17), ((0, -0.28, 0.84), 0.16),
            ((0, -0.35, 0.95), 0.21), ((0, -0.47, 0.92), 0.15)]
    # Horse legs stretched fore and aft as if galloping through the air, so
    # the green hooves show past the body from above: from the body down,
    # a muscular forearm (thigh behind), the knee (hock), a long slim cannon,
    # the round fetlock, a short sloping pastern and a flared hoof. Forelegs
    # reach forward past the chest and draw back a little below the knee;
    # hind legs angle back at the hock.
    legs = [  # (point, radius) from the body; the last point is the hoof's top
        [((0.075, -0.15, 0.47), 0.10), ((0.08, -0.24, 0.40), 0.08), ((0.085, -0.32, 0.33), 0.062),
         ((0.085, -0.33, 0.26), 0.045), ((0.085, -0.32, 0.19), 0.056),
         ((0.085, -0.35, 0.14), 0.04)],
        [((0.09, 0.28, 0.47), 0.11), ((0.09, 0.38, 0.41), 0.08), ((0.09, 0.46, 0.36), 0.06),
         ((0.09, 0.54, 0.33), 0.045), ((0.09, 0.61, 0.31), 0.056),
         ((0.09, 0.66, 0.27), 0.04)]]
    for side in (-1, 1):
        for leg in legs:
            # The top sits inside the body (a joint melts it in), so the leg
            # flows out of it without a gap.
            (hx, hy, hz), _ = leg[0]
            body.append(((side * hx, hy, hz + 0.03), 0.15))
    metaball_mesh('Pegasus body', [((x + px, y + py, pz), r) for (px, py, pz), r in body],
                  pearl, 0.012)
    for side in (-1, 1):
        for leg in legs:
            points = [(x + side * px, y + py, pz) for (px, py, pz), _ in leg]
            # One ring orientation all along, as the cannons run nearly
            # vertical; the default switches there and twists the leg.
            tube('Pegasus leg', points, [r for _, r in leg], pearl, sides=12, smooth=True,
                 up=(1, 0, 0))
            # The hoof continues the pastern's slope, widening to the sole.
            top, pastern = Vector(points[-1]), Vector(points[-1]) - Vector(points[-2])
            cone('Pegasus green hoof', top, top + pastern.normalized() * 0.065, 0.045, 0.06,
                 green, 16)
    for side in (-1, 1):
        sphere('Pegasus eye', (x + side * 0.08, y - 0.40, 0.98), (0.03, 0.03, 0.035), eye, 12)
        cone('Pegasus ear', (x + side * 0.055, y - 0.31, 1.04), (x + side * 0.075, y - 0.27, 1.15),
             0.035, 0, pearl, 6, False)
    # A full mane of glowing wisps from the forelock down the neck, lifted as
    # it flows back, and a long tail.
    for k, dx in enumerate((-0.06, -0.03, 0.0, 0.03, 0.06)):
        tube('Pegasus mane', [(x + dx * 0.5, y - 0.36, 1.10), (x + dx, y - 0.24, 1.06 - abs(dx)),
                              (x + dx * 1.5, y - 0.10, 0.92 - abs(dx)), (x + dx * 2, y + 0.04, 0.80)],
             [0.05, 0.075, 0.06, 0], wisp, sides=8, smooth=True)
    tube('Pegasus forelock', [(x, y - 0.36, 1.10), (x, y - 0.45, 1.06), (x, y - 0.50, 0.99)],
         [0.05, 0.04, 0], wisp, sides=8, smooth=True)
    tube('Pegasus tail', [(x, y + 0.42, 0.60), (x + 0.04, y + 0.58, 0.56), (x + 0.02, y + 0.72, 0.44),
                          (x - 0.04, y + 0.82, 0.28)], [0.07, 0.09, 0.07, 0], wisp, sides=10,
         smooth=True)
    # Lay the feathers out in the raised wing plane, from shoulder to tip.
    for side in (-1, 1):
        shoulder = Vector((x + side * 0.08, y + 0.02, 0.74))
        out, up = Vector((side, 0, 0)), Vector((0, 0.8, 0.6))
        normal = out.cross(up) * side

        def add_feather(root, tip, width, lift, mat):
            # A shallow ridge along the shaft, with the vane sweeping back
            # to a point. Stagger the shafts so adjacent vanes overlap.
            base = shoulder + out * root[0] + up * root[1] + normal * lift
            span = out * (tip[0] - root[0]) + up * (tip[1] - root[1])
            bend = normal.cross(span) * side
            points = [base + span * t - bend * (0.64 * t * (1 - t))
                      for t in (0, 0.22, 0.46, 0.70, 0.88, 1)]
            tube('Pegasus feather', points, [width * w for w in (0.36, 0.88, 1, 0.76, 0.35, 0)],
                 mat, sides=4, flat=0.13, up=normal)

        # The outer flight feathers fan from the wrist. The inner ones
        # form a continuous trailing edge back to the body.
        for i, (root, tip) in enumerate((
                ((0.01, 0.00), (0.04, 0.36)),
                ((0.08, 0.02), (0.15, 0.45)),
                ((0.16, 0.05), (0.27, 0.50)),
                ((0.23, 0.07), (0.39, 0.54)),
                ((0.30, 0.09), (0.54, 0.60)),
                ((0.36, 0.11), (0.75, 0.71)),
                ((0.41, 0.13), (0.94, 0.65)),
                ((0.44, 0.14), (1.04, 0.49)),
                ((0.45, 0.14), (0.93, 0.29)))):
            add_feather(root, tip, 0.10 if i < 5 else 0.082, i * 0.009, feather)

        for i, tip in enumerate(((0.11, 0.23), (0.25, 0.29), (0.40, 0.34),
                                 (0.56, 0.34), (0.70, 0.26))):
            add_feather((0.075 * i, 0.02 * i), tip, 0.088, 0.075 + i * 0.012, covert)


def caltrop_plant(x, y):
    """Caltrop plant: a dandelion-like rosette and stem carrying a tall
    Romanesco-like conical head covered by rounded buds in the
    sunflower-seed (golden angle) spiral, each tipped with a short thorn.

    The head and its thorns are close to the brick red the GUI fills
    scattered caltrop (x) cells with, matte with a fine grain, and the head
    and buds are melted into one smooth metaball surface so it reads as a
    plant rather than plastic. The leaves and stem are a reddish olive.
    """
    # The leaves and stem are matte with a fine grain and a little light
    # scattering inside, like real leaves; glossy and see-through they
    # looked like plastic.
    leaf = textured(material('Caltrop plant olive-red leaves', (0.21, 0.22, 0.05), 0.05, 0.6,
                             rim=(0.75, 0.9, 0.4), rim_strength=0.8),
                    80, 0.08)
    stem = textured(material('Caltrop plant olive-red stem', (0.25, 0.23, 0.06), 0.05, 0.6,
                             rim=(0.8, 0.9, 0.45), rim_strength=0.7),
                    80, 0.08)
    for mat in (leaf, stem):
        bsdf = mat.node_tree.nodes['Principled BSDF']
        bsdf.inputs['Subsurface Weight'].default_value = 0.15
        bsdf.inputs['Subsurface Radius'].default_value = (0.05, 0.08, 0.02)
    head = textured(material('Caltrop plant matte brick red', (0.78, 0.19, 0.13), 0.1, 0.6,
                             rim=(0.95, 0.42, 0.3), rim_strength=0.6),
                    60, 0.12)
    # A rosette of serrated dandelion leaves on the floor. Uneven angles,
    # lengths, lift and roll keep it from reading as a symmetric badge.
    angles = (0.2, 1.02, 1.98, 2.82, 3.62, 4.58, 5.40)
    lengths = (0.60, 0.50, 0.64, 0.46, 0.58, 0.52, 0.62)
    lifts = (0.05, 0.20, 0.10, 0.26, 0.04, 0.16, 0.12)
    rolls = (0.06, -0.08, 0.10, -0.04, 0.10, -0.07, -0.06)
    for a, length, lift, roll in zip(angles, lengths, lifts, rolls):
        along, side = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        outline = [Vector((x, y, 0.03))]
        teeth = 4
        for t in range(1, 2 * teeth + 1):
            f = t / (2 * teeth)
            width = 0.09 * math.sin(math.pi * f) * (1.6 if t % 2 else 0.8)
            outline.append(Vector((x, y, 0.03)) + along * (length * f) + side * width
                           + Vector((0, 0, lift * f * f + roll * f)))
        outline.append(Vector((x, y, 0.03)) + along * (length * 1.05)
                       + Vector((0, 0, lift * 1.1 + 0.01)))
        for t in range(2 * teeth, 0, -1):
            f = t / (2 * teeth)
            width = 0.09 * math.sin(math.pi * f) * (1.6 if t % 2 else 0.8)
            outline.append(Vector((x, y, 0.03)) + along * (length * f) - side * width
                           + Vector((0, 0, lift * f * f - roll * f)))
        verts = [tuple(v) for v in outline]
        faces = [(0, i, i + 1) for i in range(1, len(verts) - 1)]
        blade = mesh_object('Caltrop plant leaf', verts, faces, leaf, True)
        solid = blade.modifiers.new('Leaf thickness', 'SOLIDIFY')
        solid.thickness = 0.025
    # A slightly bowed stem up to the head.
    centre = Vector((x - 0.04, y + 0.02, 0.80))
    tube('Caltrop plant stem', [(x, y, 0.02), (x + 0.03, y, 0.30), (x - 0.01, y + 0.01, 0.52),
                                tuple(centre)], [0.05, 0.04, 0.04, 0.05], stem, sides=10,
         smooth=True)
    for k in range(6):
        a = 2 * math.pi * k / 6
        base = centre + Vector((0.10 * math.cos(a), 0.10 * math.sin(a), -0.26))
        cone('Caltrop plant sepal', base - Vector((0.06 * math.cos(a), 0.06 * math.sin(a), 0.06)),
             base + Vector((0.04 * math.cos(a), 0.04 * math.sin(a), 0.06)), 0.05, 0, leaf, 5, False)
    # A tall rounded cone for the head, apex up, given as (height, radius)
    # from the apex down to the bottom where the sepals hold it.
    profile = [(0.52, 0.0), (0.38, 0.08), (0.22, 0.16), (0.06, 0.23), (-0.08, 0.27),
               (-0.18, 0.23), (-0.25, 0.12), (-0.27, 0.0)]
    # Like a Romanesco, the head is covered by conical buds sitting on the
    # seed positions of a sunflower spiral: the n-th at n golden angles
    # around and down the cone from the apex, crowding together near the
    # narrow top. The buds grow with their
    # distance from the apex, so the smallest sit at the top and together
    # they make the cone; their sharp tips are the thorns.
    steps = [(Vector((r0, z0)) - Vector((r1, z1))).length
             for (z0, r0), (z1, r1) in zip(profile, profile[1:])]
    count, reach = 21, sum(steps[:4]) + 0.3 * steps[4]
    golden = math.pi * (3 - math.sqrt(5))

    def on_head(s):
        k = 0
        while k < len(steps) - 1 and s > steps[k]:
            s -= steps[k]
            k += 1
        (z0, r0), (z1, r1) = profile[k], profile[k + 1]
        f = s / steps[k]
        return (r0 + (r1 - r0) * f, z0 + (z1 - z0) * f,
                (r1 - r0) / steps[k], (z1 - z0) / steps[k])

    arcs = [reach * (n / (count - 1)) ** 0.85 for n in range(count)]
    # The core and the buds melt into one smooth metaball surface; each bud
    # is a tapering chain of balls ending in a short sharp thorn.
    balls = []
    for k in range(13):
        h = profile[0][0] + (profile[-1][0] - profile[0][0]) * k / 12
        for (h0, r0), (h1, r1) in zip(profile, profile[1:]):
            if h1 <= h <= h0:
                r = r0 + (r1 - r0) * (h0 - h) / (h0 - h1)
                break
        if r > 0.03:
            balls.append((centre + Vector((0, 0, h)), 0.6 * r / 0.6))
    for n, s in enumerate(arcs):
        r, z, dr, dz = on_head(s)
        width = 0.045 + 0.07 * s / reach
        a = n * golden
        radial = Vector((math.cos(a), math.sin(a), 0))
        point = centre + radial * r + Vector((0, 0, z))
        out = (radial * -dz + Vector((0, 0, dr))).normalized()
        out = (out + Vector((0, 0, 0.4))).normalized()
        length = 1.7 * width
        for t in (0.0, 0.3, 0.55, 0.78):
            balls.append((point + out * (length * t), width * (1 - 0.8 * t) / 0.6))
        cone('Caltrop bud thorn', point + out * (length * 0.7), point + out * (length * 1.3),
             width * 0.22, 0, head, 8, True)
    metaball_mesh('Caltrop plant head', [(tuple(c), radius) for c, radius in balls], head, 0.008)



def ivy(x, y):
    """Stage 6 ivy (i): four tall, thick fleshy stalks, each fringed on
    both sides with many small pointed leaflets, rising from a slightly
    swollen foot toward the four cells it strikes (up, down, left and right).
    Together they make a pitcher-plant silhouette: wide and bulging at the
    bottom, narrowing to a waist, then flaring at the top, where their tips
    curl out like tentacles about to reach out.

    As the stalks move and strike, they look muscular: each is a bundle of
    twisted muscle strands swelling here and there, in a wet dark wine-red
    flesh, as is the foot. The leaflets are a poisonous acid yellow-green
    with dark maroon spots, apart from the glowing green of the fairies, the
    matte brick red of the caltrop plant and the violet of the spore.
    """
    leaf = amphibian_skin('Ivy acid leaflets', (0.38, 0.62, 0.02), (0.12, 0.03, 0.04),
                          spots=40.0, transmission=0.1, rim=(0.85, 1.0, 0.3),
                          rim_strength=0.9)
    bulb = textured(material('Ivy wine-red muscle', (0.22, 0.02, 0.05), 0.0, 0.3,
                             rim=(1.0, 0.45, 0.5), rim_strength=0.8, coat=0.7),
                    30, 0.05, 'noise')
    flesh = bulb.node_tree.nodes['Principled BSDF']
    flesh.inputs['Subsurface Weight'].default_value = 0.25
    flesh.inputs['Subsurface Radius'].default_value = (0.1, 0.03, 0.03)
    # The leaves' joined foot swells a little just above the floor.
    tube('Ivy swollen foot', [(x, y, -0.02), (x, y, 0.02), (x, y, 0.07), (x, y, 0.13),
                              (x, y, 0.19), (x, y, 0.24)],
         [0.0, 0.15, 0.17, 0.14, 0.08, 0.0], bulb, sides=28, smooth=True)
    up = Vector((0, 0, 1))
    # One stalk's path as (distance from the axis, height, leaflet scale): it
    # bulges out low down, narrows to the pitcher's waist, flares at the
    # mouth and curls its tip out and down.
    path = [(0.08, 0.04, 0.08), (0.20, 0.16, 0.11), (0.25, 0.32, 0.11), (0.17, 0.52, 0.075),
            (0.10, 0.70, 0.05), (0.14, 0.88, 0.06), (0.25, 1.00, 0.05), (0.36, 0.99, 0.032),
            (0.42, 0.90, 0.016), (0.40, 0.81, 0.006), (0.35, 0.79, 0.0)]
    # (direction in degrees, height scale, radial scale, mouth curl scale,
    # sideways sway, sway phase in degrees). Roughly the four cardinal
    # directions, each a little different so they do not read as a badge.
    leaves = ((-6, 1.0, 1.0, 1.0, 0.0, 30), (84, 0.92, 0.95, 0.85, 0.0, 120),
              (186, 1.06, 1.05, 1.15, 0.0, 250), (271, 0.96, 0.98, 0.9, 0.0, 320))
    # Irregularities so the plant does not look made: each stalk differs
    # more in reach and bends sideways in its own S-curve, and the leaflets
    # vary. `warp` scales them all; 1 looked too twisted, so a quarter.
    warp = 0.25
    irregular = ((-6, 0.0, 0.0, 0.0, 0.07), (-4, -0.08, -0.03, -0.1, -0.09),
                 (7, 0.04, 0.03, 0.1, 0.06), (-3, -0.03, -0.01, 0.0, -0.05))
    leaves = [(a + warp * da, tall + warp * dt, wide + warp * dw, curl + warp * dc,
               warp * ds, phase)
              for (a, tall, wide, curl, _, phase), (da, dt, dw, dc, ds)
              in zip(leaves, irregular)]

    def vary(plain, low, high):
        return plain + warp * (rng.uniform(low, high) - plain)

    # Fixed seed: the leaflets vary irregularly, the same on every build.
    rng = random.Random(6)

    def catmull(points, samples):
        points = [points[0], *points, points[-1]]
        out = []
        for i in range(1, len(points) - 2):
            p0, p1, p2, p3 = (Vector(p) for p in points[i - 1:i + 3])
            for k in range(samples):
                t = k / samples
                out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                                  + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
        out.append(Vector(points[-2]))
        return out

    steps, across = 40, 9
    for a, tall, wide, curl, sway, phase in leaves:
        a = math.radians(a)
        radial = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-math.sin(a), math.cos(a), 0))
        shaped = []
        for k, (r, z, w) in enumerate(path):
            mouth = max(0, k - 5)
            shaped.append((r * wide * (1 + 0.25 * (curl - 1) * mouth), z * tall, w))
        dense = catmull(shaped, 12)
        # Resample evenly along the leaf.
        lengths = [0.0]
        for p, q in zip(dense, dense[1:]):
            lengths.append(lengths[-1] + (q.xy - p.xy).length)
        samples = []
        j = 0
        for k in range(steps + 1):
            target = lengths[-1] * k / steps
            while j < len(lengths) - 2 and lengths[j + 1] < target:
                j += 1
            f = (target - lengths[j]) / max(lengths[j + 1] - lengths[j], 1e-9)
            samples.append(dense[j].lerp(dense[j + 1], min(f, 1.0)))
        centre, normals, widths = [], [], []
        for k, (r, z, w) in enumerate(samples):
            r0, z0, _ = samples[max(k - 1, 0)]
            r1, z1, _ = samples[min(k + 1, steps)]
            dr, dz = r1 - r0, z1 - z0
            norm = math.hypot(dr, dz)
            # The side of the stalk facing the axis.
            normals.append((radial * -dz + up * dr) / norm)
            bend = sway * math.sin(math.pi * 1.5 * k / steps + math.radians(phase))
            bend -= sway * math.sin(math.radians(phase))
            centre.append(Vector((x, y, 0)) + radial * r + side * bend + up * z)
            widths.append(max(w, 0.0))
        # A thick stalk like a leaf's midrib, thickest at the foot and
        # thinning toward the curled tip, so it reads as a tentacle: a core
        # wrapped in three twisted muscle strands, each swelling in its own
        # places like flexed muscles.
        radii = [0.05 * (1 - k / steps) ** 1.2 + 0.006 for k in range(steps + 1)]
        tube('Ivy stalk core', [tuple(c) for c in centre], [0.75 * r for r in radii], bulb,
             sides=12, smooth=True, up=[tuple(side)] * (steps + 1))
        for j in range(3):
            points, sizes = [], []
            for k, (c, n, r) in enumerate(zip(centre, normals, radii)):
                f = k / steps
                turn = 2 * math.pi * (j / 3 + 1.2 * f)
                points.append(tuple(c + (side * math.cos(turn) + n * math.sin(turn)) * (0.42 * r)))
                sizes.append(0.58 * r * (1 + 0.2 * math.sin(2 * math.pi * (2.5 * f + j / 3))))
            tube('Ivy stalk muscle', points, sizes, bulb, sides=10, smooth=True,
                 up=[tuple(side)] * (steps + 1))
        # Many small pointed leaflets along both sides of the stalk, slanting
        # toward its tip, longer where the old leaf was wide.
        verts, faces = [], []
        for k in range(2, steps - 1):
            for flank in (-1, 1):
                if (k + (flank > 0)) % 2:
                    continue
                c, n, w = centre[k], normals[k], widths[k]
                if w < 0.004 or rng.random() < 0.12 * warp:
                    continue
                tangent = (centre[k + 1] - centre[k - 1]).normalized()
                length = (0.03 + 0.9 * w) * vary(1.0, 0.7, 1.25)
                slant = math.radians(vary(40, 28, 52))
                out = (side * flank * math.cos(slant) + tangent * math.sin(slant)
                       + n * vary(0.25, 0.0, 0.5)).normalized()
                flat = tangent - out * tangent.dot(out)
                flat.normalize()
                lift = out.cross(flat).normalized()
                if lift.dot(n) < 0:
                    lift = -lift
                ring = 6
                curve = vary(0.25, 0.05, 0.4)
                start = len(verts)
                base = c + out * 0.02
                verts.append(tuple(base))
                for t in range(1, ring):
                    f = t / ring
                    half = 0.28 * length * math.sin(math.pi * f ** 0.8)
                    p = base + out * (length * f) + lift * (curve * length * f * f)
                    verts.append(tuple(p + flat * half))
                    verts.append(tuple(p - flat * half))
                verts.append(tuple(base + out * length + lift * (1.2 * curve * length)))
                tip = len(verts) - 1
                faces.append((start, start + 1, start + 2))
                for t in range(ring - 2):
                    i = start + 1 + 2 * t
                    faces.append((i, i + 2, i + 3, i + 1))
                last = start + 1 + 2 * (ring - 2)
                faces.append((last, tip, last + 1))
        leaflets = mesh_object('Ivy leaflets', verts, faces, leaf, True)
        solid = leaflets.modifiers.new('Leaflet thickness', 'SOLIDIFY')
        solid.thickness = 0.012
        solid.offset = 0


def flame_cobra(x, y):
    """A faceted, coiled cobra wrapped in a shallow veil of heat and fire."""
    scales = amphibian_skin('Cobra crimson skin', (0.80, 0.08, 0.03), (0.38, 0.035, 0.014),
                            spots=7.0, transmission=0.3, rim=(1.0, 0.55, 0.2),
                            rim_strength=1.6)
    belly = material('Cobra molten belly', (1.0, 0.55, 0.08), 0.3, 0.2,
                     emission=(1.0, 0.4, 0.05), strength=0.4,
                     rim=(1.0, 0.8, 0.4), rim_strength=0.8)
    eye = material('Cobra yellow eyes', (1.0, 0.9, 0.2), emission=(1.0, 0.85, 0.2),
                   strength=6.0)
    # A coil of a turn and three quarters, closed in the middle and rising
    # slightly toward it, from the tail tip outside to the neck at the back.
    points = []
    for i in range(15):
        t = i / 14
        angle = math.pi + 3.5 * math.pi * t
        radius = 0.50 - 0.38 * t
        points.append((x + radius * math.cos(angle),
                       y + radius * 0.85 * math.sin(angle), 0.10 + 0.10 * t))
    points += [(x, y + 0.12, 0.34), (x, y + 0.04, 0.58), (x, y, 0.84), (x, y - 0.02, 1.08)]
    radii = [0.01 + 0.14 * min(1, i / 5) for i in range(15)] + [0.15, 0.14, 0.13, 0.12]
    # Sample a curve through the control points, coarse enough that the
    # facets still show along the body.
    curve, widths = [], []
    for i in range(len(points) - 1):
        p0, p1 = Vector(points[max(0, i - 1)]), Vector(points[i])
        p2, p3 = Vector(points[i + 1]), Vector(points[min(len(points) - 1, i + 2)])
        for step in range(2):
            t = step / 2
            curve.append(tuple(0.5 * (2 * p1 + (-p0 + p2) * t
                                      + (2*p0 - 5*p1 + 4*p2 - p3) * t*t
                                      + (-p0 + 3*p1 - 3*p2 + p3) * t*t*t)))
            widths.append(radii[i] * (1 - t) + radii[i + 1] * t)
    curve.append(points[-1])
    widths.append(radii[-1])
    triangle_facets(tube('Cobra coiled body', curve, widths, scales, sides=8, flat=0.8,
                         twist=math.pi / 8))
    # A low-density emission volume follows the body and fades at its edges.
    fire = bpy.data.materials.new('Cobra flame volume')
    fire.use_nodes = True
    fire.cycles.emission_sampling = 'NONE'
    nodes, links = fire.node_tree.nodes, fire.node_tree.links
    nodes.clear()
    coords = nodes.new('ShaderNodeTexCoord').outputs['Generated']
    offset = nodes.new('ShaderNodeVectorMath')
    offset.operation = 'SUBTRACT'
    offset.inputs[1].default_value = (0.5, 0.5, 0.5)
    links.new(coords, offset.inputs[0])
    stretch = nodes.new('ShaderNodeVectorMath')
    stretch.operation = 'MULTIPLY'
    stretch.inputs[1].default_value = (2.6, 2.6, 1.2)
    links.new(coords, stretch.inputs[0])
    noise = nodes.new('ShaderNodeTexNoise')
    noise.noise_dimensions = '4D'
    noise.inputs['Scale'].default_value = 2.8
    object_info = nodes.new('ShaderNodeObjectInfo')
    links.new(object_info.outputs['Random'], noise.inputs['W'])
    links.new(stretch.outputs['Vector'], noise.inputs['Vector'])
    turbulence = nodes.new('ShaderNodeVectorMath')
    turbulence.operation = 'SUBTRACT'
    turbulence.inputs[1].default_value = (0.5, 0.5, 0.5)
    links.new(noise.outputs['Color'], turbulence.inputs[0])
    warp = nodes.new('ShaderNodeVectorMath')
    warp.operation = 'SCALE'
    warp.inputs['Scale'].default_value = 0.13
    links.new(turbulence.outputs['Vector'], warp.inputs[0])
    shape = nodes.new('ShaderNodeVectorMath')
    shape.operation = 'ADD'
    links.new(offset.outputs['Vector'], shape.inputs[0])
    links.new(warp.outputs['Vector'], shape.inputs[1])
    radius = nodes.new('ShaderNodeVectorMath')
    radius.operation = 'LENGTH'
    links.new(shape.outputs['Vector'], radius.inputs[0])

    density = nodes.new('ShaderNodeMapRange')
    density.interpolation_type = 'SMOOTHERSTEP'
    density.inputs['From Min'].default_value = 0.06
    density.inputs['From Max'].default_value = 0.47
    density.inputs['To Min'].default_value = 3.2
    density.inputs['To Max'].default_value = 0
    links.new(radius.outputs['Value'], density.inputs['Value'])
    heat = nodes.new('ShaderNodeValToRGB')
    heat.color_ramp.elements[0].position = 0.10
    heat.color_ramp.elements[0].color = (1.0, 0.63, 0.23, 1)
    heat.color_ramp.elements.new(0.25).color = (1.0, 0.25, 0.026, 1)
    heat.color_ramp.elements[2].position = 0.43
    heat.color_ramp.elements[2].color = (1.0, 0.055, 0.003, 1)
    links.new(radius.outputs['Value'], heat.inputs['Fac'])

    emission = nodes.new('ShaderNodeMath')
    emission.operation = 'MULTIPLY'
    emission.inputs[1].default_value = 2.25
    links.new(density.outputs['Result'], emission.inputs[0])
    volume = nodes.new('ShaderNodeVolumePrincipled')
    volume.inputs['Color'].default_value = (0.02, 0.01, 0.005, 1)
    links.new(density.outputs['Result'], volume.inputs['Density'])
    links.new(emission.outputs[0], volume.inputs['Emission Strength'])
    links.new(heat.outputs['Color'], volume.inputs['Emission Color'])
    output = nodes.new('ShaderNodeOutputMaterial')
    links.new(volume.outputs[0], output.inputs['Volume'])

    # Stretch each volume along the coil so neighboring fields overlap
    # gradually instead of forming separate pools of light.
    coil_fire = fire.copy()
    coil_fire.name = 'Cobra low flame volume'
    coil_fire.node_tree.nodes[density.name].inputs['To Min'].default_value = 1.35
    spine = [Vector(point) for point in curve[::2]]
    for i, point in enumerate(spine):
        before = spine[max(0, i - 1)]
        after = spine[min(len(spine) - 1, i + 1)]
        span = max((point - before).length, (after - point).length)
        cross_section = 3.1 * (widths[2 * i] + 0.045)
        # The upright neck carries a broader flame that tapers into the head.
        neck_flare = max(0, 1 - abs(point.z - 0.71) / 0.46)
        body_flare = min(1.0, max(0.0, (0.50 - point.z) / 0.30))
        cross_section *= 1 + 0.48 * neck_flare - 0.32 * body_flare
        offset = Vector((0, 0.035 * neck_flare, 0.035 - 0.012 * body_flare))
        # Lift the halo behind the head, leaving the throat at its lower edge.
        if point.z >= 0.50:
            offset.z += 0.24
        bpy.ops.mesh.primitive_cube_add(size=1, location=point + offset)
        obj = bpy.context.object
        obj.scale = (cross_section, cross_section, max(cross_section, 3.6 * span))
        obj.rotation_euler = (after - before).to_track_quat('Z', 'Y').to_euler()
        obj['preserve_texture_space'] = True
        finish(obj, coil_fire if point.z < 0.50 else fire, False, 'Cobra body flame')
        robot_iris.no_ink(obj.data)

    # Narrow wisps emerge from the continuous glow and dissipate overhead.
    rising_fire = fire.copy()
    rising_fire.name = 'Cobra rising flame volume'
    rising_fire.node_tree.nodes[density.name].inputs['To Min'].default_value = 1.7
    for bx, by, bz, width, height, drift in (
            (-0.44, 0.01, 0.24, 0.09, 0.39, -0.12),
            (0.40, -0.07, 0.27, 0.10, 0.43, 0.14),
            (0.18, 0.28, 0.32, 0.09, 0.48, -0.15),
            # Flare behind the head so the eyes and snout stay clear.
            (-0.22, 0.04, 1.29, 0.30, 1.04, -0.32),
            (0.20, 0.06, 1.34, 0.29, 1.12, 0.28),
            (-0.04, 0.09, 1.52, 0.36, 1.34, 0.12)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x + bx, y + by, bz))
        obj = bpy.context.object
        obj.scale = (width, 0.19, height)
        obj.rotation_euler.y = drift
        obj['preserve_texture_space'] = True
        finish(obj, rising_fire, False, 'Cobra rising flame')
        robot_iris.no_ink(obj.data)

    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y - 0.12, 1.33))
    obj = bpy.context.object
    obj.scale = (0.72, 0.65, 0.48)
    obj['preserve_texture_space'] = True
    finish(obj, fire, False, 'Cobra head flame')
    robot_iris.no_ink(obj.data)
    tube('Cobra throat', [(x, y - 0.10, 0.56), (x, y - 0.13, 0.80), (x, y - 0.10, 1.02)],
         [(0.09, 0.04), (0.11, 0.05), (0.08, 0.04)], belly, sides=6)
    # Wedge head pointing forward, with a forked tongue.
    triangle_facets(tube('Cobra head', [(x, y - 0.02, 1.13), (x, y - 0.18, 1.16), (x, y - 0.32, 1.12),
                        (x, y - 0.42, 1.07)],
         [(0.12, 0.08), (0.16, 0.09), (0.11, 0.07), 0], scales, sides=8, twist=math.pi / 8))
    for side in (-1, 1):
        sphere('Cobra eye', (x + side * 0.10, y - 0.26, 1.20), (0.04, 0.035, 0.028), eye, 16)
        cone('Cobra tongue', (x, y - 0.40, 1.05), (x + side * 0.04, y - 0.56, 1.02),
             0.015, 0, belly, 4, False)


def spore(x, y):
    """Stage 4 spore monster (m): a stout mushroom with a mottled violet cap
    dotted with yellow-green spots, glowing spores drifting around it, and
    eyes on its stem glaring up at the player.

    Violet keeps it apart from the red caltrop plant and the green used for
    fairies.
    """
    cap = material('Spore mottled cap', (0.30, 0.04, 0.40), roughness=0.52,
                   rim=(0.65, 0.12, 0.84), rim_strength=0.45)
    nodes, links = cap.node_tree.nodes, cap.node_tree.links
    bsdf = nodes['Principled BSDF']
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 5.0
    noise.inputs['Detail'].default_value = 3.0
    noise.inputs['Distortion'].default_value = 0.35
    ramp = nodes.new('ShaderNodeValToRGB')
    colors = ramp.color_ramp.elements
    colors[0].position, colors[0].color = 0.36, (0.035, 0.004, 0.08, 1)
    colors[1].position, colors[1].color = 0.68, (0.98, 0.11, 0.32, 1)
    colors.new(0.49).color = (0.19, 0.012, 0.38, 1)
    colors.new(0.56).color = (0.55, 0.015, 0.28, 1)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.18
    bump.inputs['Distance'].default_value = 0.025
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    spot = material('Spore sulphur spots', (0.64, 0.92, 0.055), roughness=0.68,
                    emission=(0.52, 0.95, 0.025), strength=0.28)
    gills = material('Spore mauve gills', (0.45, 0.30, 0.42), 0.2, 0.55)
    stem = material('Spore pale stem', (0.78, 0.72, 0.82), 0.35, 0.4,
                    rim=(0.9, 0.85, 1.0), rim_strength=0.6)
    glow = material('Spore drifting glow', (0.52, 0.82, 0.04), emission=(0.45, 1.0, 0.025),
                    strength=0.9)
    sclera = material('Spore glaring eyes', (1.0, 0.92, 0.55), emission=(1.0, 0.85, 0.4),
                      strength=0.8)
    pupil = material('Spore matte pupils', (0.0, 0.0, 0.0), roughness=0.9)

    def lathe(name, profile, mat, base, segments=48):
        verts, rings = [], []
        for r, z in profile:
            if r == 0:
                rings.append([len(verts)])
                verts.append((base.x, base.y, base.z + z))
                continue
            rings.append(list(range(len(verts), len(verts) + segments)))
            verts += [(base.x + r * math.cos(2 * math.pi * k / segments),
                       base.y + r * math.sin(2 * math.pi * k / segments), base.z + z)
                      for k in range(segments)]
        faces = []
        for a, b in zip(rings, rings[1:]):
            if len(a) == 1:
                faces += [(a[0], b[k], b[(k + 1) % segments]) for k in range(segments)]
            elif len(b) == 1:
                faces += [(a[(k + 1) % segments], a[k], b[0]) for k in range(segments)]
            else:
                faces += [(a[k], b[k], b[(k + 1) % segments], a[(k + 1) % segments])
                          for k in range(segments)]
        return mesh_object(name, verts, faces, mat, True)

    # A stout stem swelling at the foot, tall enough to show below the cap
    # from the 60-degree camera.
    tube('Spore stem', [(x, y, 0.0), (x, y, 0.15), (x + 0.03, y, 0.50), (x, y + 0.02, 0.97)],
         [0.20, 0.18, 0.14, 0.11], stem, sides=24, smooth=True)
    sphere('Spore stem foot', (x, y, 0.04), (0.22, 0.22, 0.07), stem, 32)
    # Glaring eyes on the stem below the cap. The model is later turned by
    # MONSTER_YAW, so aim at the camera from the unturned frame; the pupils
    # sit high, looking up at the player.
    look = Matrix.Rotation(-MONSTER_YAW, 3, 'Z') @ Vector((0, -0.5, 0.866))
    pupil_dir = (look + Vector((0, 0, 0.45))).normalized()
    for side in (-1, 1):
        eye = Vector((x + side * 0.09, y - 0.145, 0.32))
        sphere('Spore glaring eye', tuple(eye), (0.075, 0.06, 0.075), sclera, 24)
        sphere('Spore pupil', tuple(eye + pupil_dir * 0.064), (0.034, 0.034, 0.034), pupil, 16)
    start = set(bpy.data.objects)
    base = Vector((x, y, 0.95))
    top = [(0, 0.22), (0.13, 0.21), (0.24, 0.17), (0.32, 0.11), (0.38, 0.04), (0.40, -0.01),
           (0.37, -0.05)]
    lathe('Spore cap', top, cap, base)
    lathe('Spore gills', [(0.37, -0.05), (0.24, -0.03), (0.10, 0.0), (0, 0.01)], gills, base)
    # Glowing spots scattered over the cap (profile position, angle in degrees).
    for t, a, size in ((0.4, 250, 0.05), (2.3, 215, 0.055), (2.6, 300, 0.045), (3.5, 255, 0.04),
                       (1.6, 160, 0.045), (1.8, 20, 0.045), (3.2, 120, 0.04), (1.2, 340, 0.04)):
        i = int(t)
        (r0, z0), (r1, z1) = top[i], top[i + 1]
        r, z = r0 + (r1 - r0) * (t - i), z0 + (z1 - z0) * (t - i)
        a = math.radians(a)
        sphere('Spore cap spot', (x + r * math.cos(a), y + r * math.sin(a), base.z + z - 0.01),
               (size, size, size * 0.6), spot, 16)
    # Tip the cap back so its front rim lifts and the gills face the camera,
    # with a slight lean to one side.
    tip = (Matrix.Translation(base) @ Matrix.Rotation(math.radians(-22), 4, 'X')
           @ Matrix.Rotation(math.radians(8), 4, 'Y') @ Matrix.Translation(-base))
    transform_new(start, tip)
    # A few spores drifting around the cap.
    for dx, dy, z, size in ((-0.55, -0.15, 1.05, 0.05), (0.52, -0.10, 1.20, 0.045),
                            (-0.25, -0.35, 1.32, 0.04), (0.50, 0.10, 0.60, 0.04),
                            (-0.50, 0.05, 0.50, 0.035)):
        sphere('Drifting spore', (x + dx, y + dy, z), (size, size, size), glow, 16)


# Degrees the marksman's longbow leans forward about its grip.
LONGBOW_LEAN = 6


def marksman(x, y):
    """Stage 4 marksman (k): a burly ring-tailed lemur with a longbow taller
    than itself at its side and a quiver of fletched arrows on its back.

    It is one of the stronger monsters, so it is built like a strongman:
    broad shoulders and chest, thick upper arms and a narrow waist over
    short crouched legs. Its brown face has big black eyes with glowing amber
    irises, and its grey, brown and black ringed tail curls up at screen right.

    Heights shrink to half in the 60-degree view, so the head is tilted back
    for the face to look up at the camera.
    """
    fur = material('Marksman grey fur', (0.17, 0.17, 0.19), 0.0, 0.5,
                   rim=(0.75, 0.85, 1.0), rim_strength=0.8)
    # Warm brown fur on the face, belly, ears and tail bands; white there
    # looked too stark and eerie.
    pale = material('Marksman brown fur', (0.42, 0.24, 0.11), 0.0, 0.55,
                    rim=(1.0, 0.8, 0.6), rim_strength=0.6)
    black = material('Marksman black fur', (0.025, 0.025, 0.03), 0.0, 0.45,
                     rim=(0.55, 0.65, 0.85), rim_strength=0.6)
    # Plain black without the glowing rim, so the lid melts into the patch.
    lid = material('Marksman eye lids', (0.025, 0.025, 0.03), 0.0, 0.45)
    iris = material('Marksman amber eyes', (1.0, 0.55, 0.06), roughness=0.15,
                    emission=(1.0, 0.5, 0.05), strength=1.2, coat=1.0)
    leather = material('Marksman leather', (0.30, 0.16, 0.07), 0.0, 0.55,
                       rim=(1.0, 0.75, 0.5), rim_strength=0.8)
    wood = material('Marksman arrow shafts', (0.62, 0.36, 0.14), 0.0, 0.4,
                    rim=(1.0, 0.8, 0.5), rim_strength=0.8, coat=0.4)
    bow = material('Marksman bone-white bow', (0.88, 0.85, 0.76), 0.1, 0.35,
                   rim=(1.0, 0.97, 0.9), rim_strength=0.8, coat=0.5)
    string = material('Marksman bowstring', (0.85, 0.82, 0.70), roughness=0.6)
    feather = material('Marksman pale fletching', (0.92, 0.90, 0.84), 0.1, 0.5)
    # Short crouched legs with black feet.
    for side in (-1, 1):
        tube('Marksman leg', [(x + side * 0.10, y, 0.22), (x + side * 0.18, y - 0.10, 0.14),
                              (x + side * 0.14, y - 0.15, 0.04)], [0.08, 0.065, 0.05], fur,
             sides=16, smooth=True)
        sphere('Marksman foot', (x + side * 0.14, y - 0.20, 0.035), (0.07, 0.10, 0.04), black, 16)
    # A narrow waist widening to a broad, deep chest; a brown belly, and a
    # leather belt.
    tube('Marksman torso', [(x, y, 0.14), (x, y, 0.24), (x, y, 0.36), (x, y, 0.46), (x, y, 0.54)],
         [(0.14, 0.12), (0.12, 0.11), (0.20, 0.14), (0.25, 0.16), (0.15, 0.11)], fur,
         sides=32, smooth=True)
    sphere('Marksman belly', (x, y - 0.07, 0.27), (0.10, 0.07, 0.10), pale, 24)
    for side in (-1, 1):
        sphere('Marksman shoulder', (x + side * 0.25, y, 0.48), (0.12, 0.11, 0.10), fur, 24)
    sphere('Marksman neck muscles', (x, y + 0.03, 0.53), (0.16, 0.10, 0.06), fur, 24)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.145, minor_radius=0.025, location=(x, y, 0.22))
    bpy.context.object.scale.y = 0.13 / 0.145
    finish(bpy.context.object, leather, True, 'Marksman belt')
    # Quiver on the back, its fletchings above the left shoulder.
    tube('Marksman quiver', [(x + 0.12, y + 0.22, 0.20), (x + 0.18, y + 0.24, 0.60)],
         [0.07, 0.08], leather, sides=12, smooth=True)
    for dx, dy in ((0.15, 0.22), (0.20, 0.26), (0.21, 0.20)):
        tube('Marksman arrow', [(x + dx, y + dy, 0.57), (x + dx + 0.02, y + dy, 0.74)],
             [0.012, 0.012], wood, sides=6)
        cone('Marksman fletching', (x + dx + 0.02, y + dy, 0.70), (x + dx + 0.03, y + dy, 0.82),
             0.04, 0.012, feather, 4, False)
    # A long ringed tail from the rump, sweeping out to screen right and
    # curling up into a hook, in grey, brown and black bands: the body's
    # grey and the brown alternate, each set off by a black ring.
    controls = [Vector(p) for p in ((0.06, 0.16, 0.16), (0.26, 0.30, 0.16), (0.46, 0.34, 0.32),
                                    (0.56, 0.32, 0.58), (0.56, 0.28, 0.86), (0.48, 0.24, 1.04),
                                    (0.34, 0.22, 1.08), (0.26, 0.22, 0.96))]
    controls = [controls[0]] + controls + [controls[-1]]
    path = []
    for i in range(1, len(controls) - 2):
        p0, p1, p2, p3 = controls[i - 1:i + 3]
        for k in range(4):
            t = k / 4
            path.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                               + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    path.append(controls[-2])
    path = [Vector((x, y, 0)) + p for p in path]
    bands = 14
    for band in range(bands):
        lo, hi = band * (len(path) - 1) // bands, (band + 1) * (len(path) - 1) // bands
        radii = [0.07 - 0.025 * i / (len(path) - 1) for i in range(lo, hi + 1)]
        if band == bands - 1:
            radii[-1] = 0
        tube('Marksman tail band', path[lo:hi + 1], radii, (fur, black, pale, black)[band % 4],
             sides=12, smooth=True)
    # A huge bone-white longbow at its side (screen left), held like a
    # Japanese yumi: gripped well below its middle at hand height, its lower
    # tip just above the floor and its long upper limb towering above its
    # head. (Gripped at its middle, the lower tip sank below the floor.)
    # Exaggerate the turns at the tips so they survive the overhead view.
    length, grip = 2.0, 0.27
    foot = Vector((x - 0.36, y - 0.10, 0.58 - grip * length))

    def upright(t):
        # Two flowing curves meet at the hand. The longer upper sweep
        # straightens before curling back out at the very top.
        if t < grip:
            u = t / grip
            controls = (0.12, -0.18, 0.80, 0.87)
        else:
            u = (t - grip) / (1 - grip)
            controls = (0.87, 0.985, 1.52, 0.36, -0.06, 0.10)
        n = len(controls) - 1
        bend = sum(c * math.comb(n, i) * u ** i * (1 - u) ** (n - i)
                   for i, c in enumerate(controls))
        return foot + Vector((-0.22 * bend, -0.07 * bend + 0.06 * t, t * length))

    # Leaning a little forward like a drawn yumi: turned about the grip so
    # the upper tip goes out (screen left) and the string is no longer upright.
    lean = Matrix.Rotation(-math.radians(LONGBOW_LEAN), 3, 'Y')

    def on_bow(t):
        return upright(grip) + lean @ (upright(t) - upright(grip))

    def thickness(t):
        # Thickest at the grip, thinning toward both tips.
        u = 0.5 * t / grip if t < grip else 0.5 + 0.5 * (t - grip) / (1 - grip)
        return 0.02 + 0.027 * math.sin(math.pi * u)

    spans = [grip * i / 12 for i in range(12)] + [grip + (1 - grip) * i / 28 for i in range(29)]
    limb = [on_bow(t) for t in spans]
    tube('Marksman longbow', limb, [thickness(t) for t in spans], bow, sides=8, smooth=True)
    # A thick string, so it still shows at sprite size.
    tube('Marksman bowstring', [limb[0], limb[-1]], [0.015, 0.015], string, sides=8)
    tube('Marksman bow grip', [on_bow(grip - 0.09), on_bow(grip), on_bow(grip + 0.09)],
         [0.052, 0.052, 0.052], leather, sides=10, smooth=True)
    # Thick arms with bulging biceps and forearms. The right arm (screen
    # left) reaches out to the grip, its elbow outward past the string so
    # the upper arm passes just behind the string; the left fist rests on
    # the hip, elbow out.
    hold = on_bow(grip)
    shoulder, elbow = Vector((x - 0.26, y, 0.46)), Vector((x - 0.47, y + 0.06, 0.34))
    tube('Marksman right arm', [shoulder, elbow, elbow.lerp(hold, 0.35), hold],
         [0.08, 0.065, 0.08, 0.05], fur, sides=16, smooth=True)
    sphere('Marksman right biceps', tuple(shoulder.lerp(elbow, 0.5) + Vector((0, -0.02, 0.01))),
           (0.10, 0.085, 0.085), fur, 20)
    sphere('Marksman right hand', tuple(hold), (0.06, 0.06, 0.06), black, 16)
    shoulder, elbow, fist = (Vector((x + 0.26, y, 0.46)), Vector((x + 0.42, y + 0.02, 0.32)),
                             Vector((x + 0.19, y - 0.10, 0.23)))
    tube('Marksman left arm', [shoulder, elbow, elbow.lerp(fist, 0.35), fist],
         [0.08, 0.065, 0.08, 0.05], fur, sides=16, smooth=True)
    sphere('Marksman left biceps', tuple(shoulder.lerp(elbow, 0.5) + Vector((0, -0.02, 0.01))),
           (0.10, 0.085, 0.085), fur, 20)
    sphere('Marksman left fist', tuple(fist), (0.06, 0.06, 0.06), black, 16)
    # Lemur head, tilted back: a grey crown, a brown face with a pointed
    # muzzle and black nose, black patches round huge glowing amber eyes,
    # and brown pointed ears.
    start = set(bpy.data.objects)
    sphere('Marksman head', (x, y, 0.67), (0.15, 0.14, 0.14), fur, 32)
    sphere('Marksman face', (x, y - 0.07, 0.65), (0.14, 0.09, 0.12), pale, 32)
    cone('Marksman muzzle', (x, y - 0.12, 0.62), (x, y - 0.225, 0.605), 0.075, 0.035, pale, 24)
    sphere('Marksman nose', (x, y - 0.23, 0.605), (0.038, 0.03, 0.03), black, 16)
    for side in (-1, 1):
        ex = x + side * 0.065
        sphere('Marksman eye patch', (ex, y - 0.128, 0.685), (0.068, 0.022, 0.068), black, 24)
        # The eye is mostly the black patch. A black lid over the upper,
        # inner part of the amber iris leaves only a glowing crescent below
        # it, a narrowed glare into the distance.
        sphere('Marksman eye', (ex, y - 0.141, 0.69), (0.034, 0.013, 0.034), iris, 24)
        sphere('Marksman eye lid', (ex - side * 0.004, y - 0.147, 0.709), (0.036, 0.011, 0.029),
               lid, 24)
        ear = cone('Marksman ear', (x + side * 0.11, y, 0.72),
                   (x + side * 0.21, y + 0.02, 0.82), 0.09, 0.012, pale, 16)
        ear.scale.y = 0.5
    neck = Vector((x, y, 0.52))
    transform_new(start, Matrix.Translation(neck) @ Matrix.Rotation(-0.45, 4, 'X')
                  @ Matrix.Translation(-neck))

def golem(x, y):
    """Stage 2 golem: chunky dark basalt blocks with glowing amber rune seams.

    Kept dark and rough so it never reads as the white marble walls. Tall,
    with the upper body leaning back so the chest and face turn up toward
    the 60-degree camera.
    """
    basalt = material('Golem basalt', (0.10, 0.10, 0.12), 0.1, 0.55,
                      rim=(0.55, 0.65, 0.85), rim_strength=1.0, coat=0.2)
    slate = material('Golem slate plates', (0.22, 0.21, 0.24), 0.1, 0.5,
                     rim=(0.65, 0.70, 0.90), rim_strength=0.8)
    rune = material('Golem amber runes', (1.0, 0.6, 0.1), emission=(1.0, 0.55, 0.08),
                    strength=6.0)

    def stripe(part, side, length):
        """A rune line down the outer side of a limb, like a tracksuit's
        side stripe, so the golem does not read as an ape."""
        bpy.context.view_layer.update()
        offset = Vector((side * (part.dimensions.x / 2 + 0.005), 0, 0))
        block('Golem side stripe', tuple(part.matrix_world @ offset), (0.02, 0.035, length),
              rune, 0.006, part.rotation_euler)

    for side in (-1, 1):
        leg = block('Golem leg', (x + side * 0.20, y + 0.06, 0.17), (0.24, 0.26, 0.34), basalt,
                    0.03, (0, 0, side * 0.08))
        stripe(leg, side, 0.30)
        block('Golem foot', (x + side * 0.21, y - 0.02, 0.05), (0.28, 0.34, 0.10), slate, 0.02)
    block('Golem pelvis', (x, y + 0.04, 0.40), (0.50, 0.30, 0.16), slate, 0.03)
    upper = set(bpy.data.objects)
    # Upper body, built upright and then leaned back about the waist.
    block('Golem torso', (x, y, 0.75), (0.80, 0.34, 0.60), basalt, 0.05)
    block('Golem chest plate', (x, y - 0.18, 0.78), (0.50, 0.04, 0.40), slate, 0.02)
    for dx, dz, w, h in ((0, 0.90, 0.32, 0.035), (0, 0.66, 0.32, 0.035), (-0.15, 0.78, 0.035, 0.24),
                         (0.15, 0.78, 0.035, 0.24), (0, 0.78, 0.09, 0.09)):
        block('Golem rune', (x + dx, y - 0.205, dz), (w, 0.02, h), rune, 0.006)
    block('Golem head', (x, y - 0.06, 1.16), (0.30, 0.26, 0.24), slate, 0.04)
    # Two square eyes of different sizes at slightly different heights, like
    # an old robot's. No brow ridge: it made the face read as an ape's.
    for dx, z, size in ((-0.075, 1.165, 0.08), (0.075, 1.125, 0.055)):
        block('Golem eye', (x + dx, y - 0.195, z), (size, 0.02, size), rune, 0.008)
    for side in (-1, 1):
        for i, (dx, dy, z, r) in enumerate(((0.48, 0.0, 1.02, 0.19), (0.36, 0.08, 1.10, 0.12))):
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r,
                                                  location=(x + side * dx, y + dy, z),
                                                  rotation=(i * 0.7 + side, 0.4, i * 0.3))
            finish(bpy.context.object, basalt, False, 'Golem shoulder boulder')
        upper_arm = block('Golem upper arm', (x + side * 0.58, y, 0.80), (0.20, 0.22, 0.34),
                          slate, 0.03, (0, side * 0.15, 0))
        stripe(upper_arm, side, 0.30)
        forearm = block('Golem forearm', (x + side * 0.64, y - 0.04, 0.52), (0.22, 0.24, 0.30),
                        basalt, 0.03, (0, side * 0.05, 0))
        stripe(forearm, side, 0.26)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.19,
                                              location=(x + side * 0.66, y - 0.08, 0.28),
                                              rotation=(0.5, side * 0.3, 0.2))
        finish(bpy.context.object, basalt, False, 'Golem fist')
        block('Golem knuckle rune', (x + side * 0.66, y - 0.265, 0.30), (0.12, 0.02, 0.03), rune,
              0.005, (0.3, 0, 0))
    bpy.context.view_layer.update()
    lean = (Matrix.Translation((x, y, 0.42)) @ Matrix.Rotation(-0.45, 4, 'X')
            @ Matrix.Translation((-x, -y, -0.42)))
    for obj in set(bpy.data.objects) - upper:
        obj.matrix_world = lean @ obj.matrix_world


def golem_rock(x, y):
    """Rubble a defeated Golem leaves on a floor cell, which becomes a wall:
    a low heap of the Golem's dark basalt and slate pieces, with broken rune
    seams whose amber light is fading. About one cell wide.
    """
    basalt = material('Golem rock basalt', (0.10, 0.10, 0.12), 0.1, 0.55,
                      rim=(0.55, 0.65, 0.85), rim_strength=1.0, coat=0.2)
    slate = material('Golem rock slate', (0.22, 0.21, 0.24), 0.1, 0.5,
                     rim=(0.65, 0.70, 0.90), rim_strength=0.8)
    rune = material('Golem rock fading rune', (0.6, 0.35, 0.08), emission=(1.0, 0.55, 0.08),
                    strength=1.2)
    for i, (dx, dy, z, r) in enumerate(((0.0, 0.04, 0.17, 0.19), (-0.17, -0.04, 0.11, 0.13),
                                        (0.17, -0.06, 0.10, 0.12), (0.06, -0.17, 0.09, 0.11),
                                        (-0.10, 0.16, 0.10, 0.11), (0.03, 0.06, 0.34, 0.11))):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r, location=(x + dx, y + dy, z),
                                              rotation=(i * 0.9, i * 0.6 + 0.3, i * 1.3))
        chunk = finish(bpy.context.object, basalt, False, 'Golem rock chunk')
        chunk.scale = (1.1, 1.0, 0.8)
    block('Golem rock slate piece', (x - 0.07, y - 0.12, 0.20), (0.22, 0.05, 0.16), slate, 0.02,
          (0.5, 0.2, 0.4))
    block('Golem rock rune seam', (x - 0.07, y - 0.15, 0.20), (0.12, 0.02, 0.025), rune, 0.005,
          (0.5, 0.2, 0.4))
    # Two more broken rune seams, on the top chunk and the right one's front.
    for pos, size, rotation in (((x + 0.03, y - 0.03, 0.40), (0.10, 0.02, 0.022), (0.9, 0.1, -0.5)),
                                ((x + 0.17, y - 0.17, 0.12), (0.09, 0.02, 0.022), (0.3, 0.0, 0.6))):
        block('Golem rock rune seam', pos, size, rune, 0.005, rotation)


def rank_mark(x, y, count):
    """Empowered-rank mark: `count` raised serif apostrophes in near-white resin.

    The GUI tints it with the monster's strength color, like the text mark.
    """
    resin = material('Rank mark white resin', (0.92, 0.92, 0.92), 0.0, 0.32, coat=0.3,
                     rim=(1.0, 1.0, 1.0), rim_strength=0.6)
    start = set(bpy.data.objects)
    for i in range(count):
        dx = (i - (count - 1) / 2) * 0.30
        # A plump serif apostrophe: metaballs melt a ball and a thick tail,
        # curling down to the left to a round tip, into one smooth body.
        metaball_mesh('Rank mark %d' % i,
                      [((x + dx + px, y, pz), radius) for (px, pz), radius in
                       [((0.0, 0.48), 0.20), ((0.05, 0.42), 0.15), ((0.07, 0.36), 0.13),
                        ((0.06, 0.30), 0.11), ((0.03, 0.25), 0.095),
                        ((-0.01, 0.215), 0.08), ((-0.05, 0.195), 0.07)]], resin)
    # Lean back so the face of the mark looks at the 60-degree camera.
    transform_new(start, Matrix.Translation((x, y, 0.35)) @ Matrix.Rotation(math.radians(-40), 4, 'X')
                  @ Matrix.Translation((-x, -y, -0.35)))


def unknown_mark(x, y, char):
    """An unidentified monster '?', fairy '!' or elf '&': the symbol itself,
    a plump block of pale light floating a little above the floor.

    The GUI stands it in a light pillar that alone carries the color (yellow,
    green or white), so the symbol is the same near-white for all three.
    """
    glow = material('Unknown mark light', (0.5, 0.52, 0.55), 0.0, 0.3,
                    emission=(1.0, 0.98, 0.92), strength=0.04,
                    rim=(1.0, 1.0, 1.0), rim_strength=0.6, coat=0.3)
    bpy.ops.object.text_add(location=(0, 0, 0))
    obj = bpy.context.object
    obj.name = 'Unknown mark ' + char
    text = obj.data
    text.body = char
    text.align_x = 'CENTER'
    text.size = 1.6
    font = None
    if UNKNOWN_FONT.is_file():
        # The bevel grows the outline into plump strokes; the dots may touch.
        font = text.font = bpy.data.fonts.load(str(UNKNOWN_FONT), check_existing=True)
    else:
        text.offset = 0.02  # embolden the built-in font's thin strokes
    text.extrude = 0.09
    text.bevel_depth = 0.045
    text.bevel_resolution = 3
    bpy.ops.object.convert(target='MESH')
    # Drop the text data left by the conversion, so the saved scene keeps no
    # reference to the font.
    bpy.data.curves.remove(text)
    if font is not None:
        bpy.data.fonts.remove(font)
    finish(obj, glow)
    # Stand the symbol up facing the camera, its foot FLOAT above the floor,
    # then lean it back so its face looks at the 60-degree camera.
    corners = [Vector(corner) for corner in obj.bound_box]
    low = min(c.y for c in corners)
    left, right = min(c.x for c in corners), max(c.x for c in corners)
    obj.matrix_world = (Matrix.Translation((x, y, UNKNOWN_FLOAT))
                        @ Matrix.Rotation(math.radians(-UNKNOWN_LEAN), 4, 'X')
                        @ Matrix.Rotation(math.radians(90), 4, 'X')
                        @ Matrix.Translation((-(left + right) / 2, -low, 0)))
    bpy.context.view_layer.update()
    obj.data.transform(obj.matrix_world)
    obj.matrix_world = Matrix.Identity(4)

def textured(mat, scale, strength, kind='voronoi', stretch=(1, 1, 1)):
    """Add a fine bump to `mat`: Voronoi cells for grains, or noise streaks
    (squashed by `stretch`) for fibres. Returns the material."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    position = nodes.new('ShaderNodeNewGeometry')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = tuple(scale * s for s in stretch)
    if kind == 'voronoi':
        texture = nodes.new('ShaderNodeTexVoronoi')
        texture.feature = 'SMOOTH_F1'
        height = texture.outputs['Distance']
    else:
        texture = nodes.new('ShaderNodeTexNoise')
        texture.inputs['Detail'].default_value = 4.0
        height = texture.outputs['Fac']
    texture.inputs['Scale'].default_value = 1.0
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = strength
    links.new(position.outputs['Position'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], texture.inputs['Vector'])
    links.new(height, bump.inputs['Height'])
    links.new(bump.outputs['Normal'], nodes['Principled BSDF'].inputs['Normal'])
    return mat


def hyorogan_dough(name, color, speck, speck_size):
    """Matte, dry, crumbly dough of a hyorogan, dotted with `speck` grains
    (sesame seeds, buckwheat hulls or flakes; `speck_size` is the share of
    the surface they cover), with a rough lumpy bump and fine cracks."""
    mat = material(name, color, 0.0, 0.85, rim=(1.0, 0.92, 0.8), rim_strength=0.25)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Specular IOR Level'].default_value = 0.3
    position = nodes.new('ShaderNodeNewGeometry')
    grains = nodes.new('ShaderNodeTexVoronoi')
    grains.inputs['Scale'].default_value = 90.0
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*speck, 1)
    ramp.color_ramp.elements[1].position = speck_size
    ramp.color_ramp.elements[1].color = (*color, 1)
    lumps = nodes.new('ShaderNodeTexNoise')
    lumps.inputs['Scale'].default_value = 60.0
    lumps.inputs['Detail'].default_value = 6.0
    lumps.inputs['Roughness'].default_value = 0.65
    cracks = nodes.new('ShaderNodeTexVoronoi')
    cracks.feature = 'DISTANCE_TO_EDGE'
    cracks.inputs['Scale'].default_value = 9.0
    edge = nodes.new('ShaderNodeMapRange')
    edge.inputs['From Min'].default_value = 0.0
    edge.inputs['From Max'].default_value = 0.04
    add = nodes.new('ShaderNodeMath')
    add.operation = 'MULTIPLY_ADD'
    add.inputs[1].default_value = 0.15
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.8
    bump.inputs['Distance'].default_value = 0.02
    links.new(position.outputs['Position'], grains.inputs['Vector'])
    links.new(grains.outputs['Distance'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(position.outputs['Position'], lumps.inputs['Vector'])
    links.new(position.outputs['Position'], cracks.inputs['Vector'])
    links.new(cracks.outputs['Distance'], edge.inputs['Value'])
    links.new(edge.outputs['Result'], add.inputs[0])
    links.new(lumps.outputs['Fac'], add.inputs[2])
    links.new(add.outputs[0], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def hyorogan(x, y):
    """Emergency ration: hyorogan, the dried pill-like ration of Japan's
    Sengoku period. A small heap of hand-rolled, lumpy balls of differing
    doughs: pale rice flour, yellow-brown kinako, grey-brown buckwheat with
    dark hulls, toasted beige with pale flakes, and black sesame."""
    from mathutils import noise
    # (dx, dy, z, radius, color, speck, speck share)
    balls = ((-0.13, 0.09, 0.0, 0.105, (0.02, 0.018, 0.016), (0.30, 0.28, 0.25), 0.28),
             (0.11, 0.11, 0.0, 0.11, (0.42, 0.28, 0.11), (0.60, 0.45, 0.22), 0.15),
             (-0.15, -0.11, 0.0, 0.105, (0.22, 0.17, 0.09), (0.05, 0.035, 0.02), 0.3),
             (0.12, -0.10, 0.0, 0.10, (0.50, 0.41, 0.27), (0.68, 0.60, 0.45), 0.15),
             (-0.01, -0.21, 0.0, 0.095, (0.34, 0.24, 0.11), (0.62, 0.52, 0.36), 0.2),
             # Rice flour, resting on top of the heap.
             (-0.01, 0.0, 0.13, 0.11, (0.52, 0.44, 0.31), (0.66, 0.58, 0.44), 0.12))
    for i, (dx, dy, z, radius, color, speck, share) in enumerate(balls):
        dough = hyorogan_dough('Hyorogan dough', color, speck, share)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.0, location=(0, 0, 0))
        ball = finish(bpy.context.object, dough, True, 'Hyorogan ball')
        seed = Vector((i * 3.7, i * 1.3, i * 2.1))
        for vertex in ball.data.vertices:
            n = vertex.co.normalized()
            # Hand-rolled: a broad uneven lumpiness and a few flat dents.
            bulge = 0.12 * noise.noise(n * 1.3 + seed) + 0.04 * noise.noise(n * 4.0 + seed)
            vertex.co = n * radius * (1 + bulge)
            vertex.co.z *= 0.88
        ball.data.update()
        low = min(v.co.z for v in ball.data.vertices)
        ball.location = (x + dx, y + dy, z - low - 0.005)
        ball.rotation_euler = (0, 0, i * 1.1)


def hardtack_biscuit(name, pos, rotation, mat):
    """One hardtack biscuit: a small rounded slab with two docking holes."""
    w, d, h = 0.20, 0.15, 0.055
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    obj = bpy.context.object
    obj.scale = (w, d, h)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(obj, mat, False, name)
    for dx in (-0.045, 0.045):
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.013, depth=0.05,
                                            location=(dx, 0, h / 2))
        cutter = bpy.context.object
        cut = obj.modifiers.new('Docking hole', 'BOOLEAN')
        cut.operation = 'DIFFERENCE'
        cut.solver = 'EXACT'
        cut.object = cutter
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=cut.name)
        bpy.data.objects.remove(cutter)
    bevel = obj.modifiers.new('Rounded edges', 'BEVEL')
    bevel.width = 0.012
    bevel.segments = 3
    bevel.limit_method = 'ANGLE'
    bevel.harden_normals = True
    auto_smooth(obj.data)
    for face in obj.data.polygons:
        face.use_smooth = True
    obj.rotation_euler = rotation
    obj.location = pos
    return obj


def hardtack(x, y):
    """Emergency ration: hardtack. A small heap of golden-brown square
    biscuits pricked with two holes each, one propped up on the heap to
    show its face, and a few pastel sugar stars (konpeito) beside them."""
    baked = textured(material('Hardtack baked crust', (0.62, 0.38, 0.14), 0.0, 0.7,
                              rim=(1.0, 0.85, 0.6), rim_strength=0.5, coat=0.05),
                     40, 0.3, 'noise')
    pale = textured(material('Hardtack pale crust', (0.74, 0.52, 0.24), 0.0, 0.7,
                             rim=(1.0, 0.88, 0.65), rim_strength=0.5, coat=0.05),
                    40, 0.3, 'noise')
    start = set(bpy.data.objects)
    h = 0.055
    for i, (dx, dy, z, rx, ry, rz, mat) in enumerate((
            (-0.13, 0.05, h / 2, 0, 0, 0.25, pale), (0.10, 0.07, h / 2, 0, 0, -0.15, baked),
            (-0.02, -0.10, h / 2, 0, 0, 0.05, baked), (0.17, -0.12, h / 2, 0, 0, 0.55, pale),
            (-0.04, 0.04, h * 1.5, 0.03, -0.04, -0.35, baked),
            (0.07, -0.04, h * 1.55, -0.05, 0.02, 0.2, pale),
            # Propped against the heap, its face toward the camera.
            (0.00, -0.02, h * 2.9, -0.75, 0.05, 0.08, baked))):
        hardtack_biscuit('Hardtack biscuit', (x + dx, y + dy, z), (rx, ry, rz), mat)
    for i, (dx, dy, color) in enumerate(((-0.24, -0.12, (1.0, 0.55, 0.62)),
                                         (-0.17, -0.20, (0.95, 0.95, 0.92)),
                                         (0.26, 0.02, (1.0, 0.85, 0.3)),
                                         (-0.27, 0.12, (0.55, 0.78, 1.0)))):
        candy = material('Konpeito sugar', color, 0.2, 0.35, rim=(1.0, 1.0, 1.0),
                         rim_strength=0.5, coat=0.4)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.03,
                                              location=(x + dx, y + dy, 0.03),
                                              rotation=(i, 2 * i, 0.5 * i))
        star = finish(bpy.context.object, candy, True, 'Konpeito')
        # Push the twelve original vertices out into the candy's little horns.
        for vertex in star.data.vertices[:12]:
            vertex.co *= 1.7


def jerky_meat(name, tone, yaw):
    """Dried meat: dark red-brown with creamy streaks of marbling. The muscle
    fibres run through the thickness (z), as in sliced jerky, so the layers
    of meat and fat are upright sheets: they cross the top face as streaks
    slanting a little across the stick (its length along `yaw`) and show as
    upright bands on its sides."""
    mat = material(name, tone, 0.0, 0.5, rim=(0.8, 0.5, 0.45), rim_strength=0.15, coat=0.2)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    position = nodes.new('ShaderNodeNewGeometry')
    turn = nodes.new('ShaderNodeMapping')
    turn.inputs['Rotation'].default_value = (0, 0, -yaw + 0.35)
    stretch = nodes.new('ShaderNodeMapping')
    stretch.inputs['Scale'].default_value = (4, 20, 1.5)
    streaks = nodes.new('ShaderNodeTexNoise')
    streaks.inputs['Scale'].default_value = 1.0
    streaks.inputs['Detail'].default_value = 3.0
    ramp = nodes.new('ShaderNodeValToRGB')
    # Generous marbling: soft pink edges round creamy white streaks of fat.
    ramp.color_ramp.elements[0].position = 0.55
    ramp.color_ramp.elements[0].color = (*tone, 1)
    ramp.color_ramp.elements[1].position = 0.63
    ramp.color_ramp.elements[1].color = (0.92, 0.86, 0.76, 1)
    edge = ramp.color_ramp.elements.new(0.59)
    edge.color = (0.40, 0.17, 0.14, 1)
    fibres = nodes.new('ShaderNodeMapping')
    fibres.inputs['Scale'].default_value = (60, 60, 6)
    grain = nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 1.0
    grain.inputs['Detail'].default_value = 4.0
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.1
    links.new(position.outputs['Position'], turn.inputs['Vector'])
    links.new(turn.outputs['Vector'], stretch.inputs['Vector'])
    links.new(stretch.outputs['Vector'], streaks.inputs['Vector'])
    links.new(streaks.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(turn.outputs['Vector'], fibres.inputs['Vector'])
    links.new(fibres.outputs['Vector'], grain.inputs['Vector'])
    links.new(grain.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def jerky(x, y):
    """Emergency ration: dried meat. Several thick square-cut sticks of dark
    red-brown jerky with pale marbling, lying nearly side by side, slightly
    tapered and bent, with one more laid across them."""
    # (dx, dy, z, yaw, half length, half width, half height, color)
    sticks = ((-0.03, 0.16, 0.0, 0.16, 0.25, 0.050, 0.034, (0.060, 0.015, 0.016)),
              (0.04, 0.04, 0.0, -0.06, 0.27, 0.055, 0.036, (0.070, 0.019, 0.018)),
              (-0.05, -0.08, 0.0, 0.10, 0.23, 0.052, 0.033, (0.052, 0.013, 0.015)),
              (0.05, -0.20, 0.0, -0.18, 0.22, 0.050, 0.035, (0.066, 0.017, 0.017)),
              # Laid across the others.
              (0.01, -0.02, 0.068, 0.62, 0.23, 0.052, 0.034, (0.063, 0.016, 0.017)))
    for i, (dx, dy, z, yaw, length, width, height, tone) in enumerate(sticks):
        meat = jerky_meat('Jerky dried meat', tone, yaw)
        direction = Vector((math.cos(yaw), math.sin(yaw), 0))
        side = Vector((-math.sin(yaw), math.cos(yaw), 0))
        points, radii = [], []
        for k in range(7):
            t = -1 + 2 * k / 6
            # A slight sideways bend and sag, narrowing toward one end.
            bend = 0.015 * (1 - t * t) * (1 if i % 2 else -1)
            sag = -0.012 * t * t if z > 0 else 0.0
            points.append(Vector((x + dx, y + dy, z + height + sag)) + direction * (t * length)
                          + side * bend)
            taper = 1 - 0.12 * (t + 1) / 2 if i % 2 else 1 - 0.12 * (1 - t) / 2
            radii.append((width * taper * math.sqrt(2), height * math.sqrt(2)))
        stick = tube('Jerky stick', points, radii, meat, sides=4, twist=math.pi / 4,
                     up=(0, 0, 1))
        soften(stick, 0.018)


def tabby_fur(name, base, stripe, scale=3.5, axis='Z', yaw=0.0):
    """Ginger tabby fur: matte with a sheen like `animal_hide()`, crossed by
    wavy dark bands across `axis` of the world position, first turned `yaw`
    about the vertical (to undo the turn a model is given)."""
    mat = material(name, base, roughness=0.8, rim=(1.0, 0.8, 0.6), rim_strength=0.6)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Sheen Weight'].default_value = 0.12
    bsdf.inputs['Sheen Roughness'].default_value = 0.4
    bsdf.inputs['Sheen Tint'].default_value = (*base, 1)
    bsdf.inputs['Specular IOR Level'].default_value = 0.3
    position = nodes.new('ShaderNodeNewGeometry')
    wave = nodes.new('ShaderNodeTexWave')
    wave.wave_type = 'BANDS'
    wave.bands_direction = axis
    turn = nodes.new('ShaderNodeMapping')
    turn.inputs['Rotation'].default_value = (0, 0, yaw)
    wave.inputs['Scale'].default_value = scale
    wave.inputs['Distortion'].default_value = 6.0
    wave.inputs['Detail Scale'].default_value = 1.5
    wave.inputs['Detail'].default_value = 1.0
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (*stripe, 1)
    ramp.color_ramp.elements[1].position = 0.3
    ramp.color_ramp.elements[1].color = (*base, 1)
    links.new(position.outputs['Position'], turn.inputs['Vector'])
    links.new(turn.outputs['Vector'], wave.inputs['Vector'])
    links.new(wave.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    return mat


def pyramid(name, base, half_width, half_depth, tip, mat, front_depth=None):
    """A four-sided pyramid with a diamond base around `base` (x across, y
    deep), its point at `tip`: a cat's ear. `front_depth` (by default
    `half_depth`) sets how far the base reaches forward; 0 makes the front
    flat, the ear bulging only behind."""
    bx, by, bz = base
    front = half_depth if front_depth is None else front_depth
    vertices = [(bx - half_width, by, bz), (bx, by - front, bz),
                (bx + half_width, by, bz), (bx, by + half_depth, bz), tuple(tip)]
    faces = [(3, 2, 1, 0)] + [(k, (k + 1) % 4, 4) for k in range(4)]
    return mesh_object(name, vertices, faces, mat, False)


CAT_HEAD_TILT = 0.9
# How far the lower jaw swings down from shut, in radians.
CAT_JAW_OPEN = 0.9
# The tail's thickness, relative to its first build, made up of fur: its
# surface is broken into tufts this deep.
CAT_TAIL_GIRTH = 1.5
CAT_TAIL_TUFTS = 0.03
# How far the neck and head are moved forward, about 1/20 of the body length.
CAT_HEAD_FORWARD = 0.05


def yawning_cat(x, y):
    """Yawning Cat (Y), a Stage 6 member: a ginger tabby in a full stretch,
    front legs reaching out along the floor, rump and question-mark tail
    raised, its head thrown up in a wide yawn (eyes squeezed shut, pink
    mouth, tongue curling out), the tail thick with tufted fur. Unlike the other members it is drawn like the monsters: true
    proportions, no upward stretch, turned to screen left (`MONSTER_YAW`). No fangs or claws, so it is not taken for a monster;
    not white and gold (the Lifebringer Elf), nor the fairies' green
    glow."""
    orange, stripe = (1.0, 0.42, 0.10), (0.42, 0.11, 0.02)
    # Stripes run round the long body (bands along it, undoing the turn the
    # model is given later), and round the upright legs, neck and tail.
    fur = tabby_fur('Cat ginger tabby fur', orange, stripe, axis='Y', yaw=-MONSTER_YAW)
    limb_fur = tabby_fur('Cat ginger tabby limbs', orange, stripe)
    plain = material('Cat ginger fur', orange, roughness=0.8, rim=(1.0, 0.8, 0.6),
                     rim_strength=0.6)
    cream = material('Cat cream fur', (0.95, 0.80, 0.58), roughness=0.8,
                     rim=(1.0, 0.92, 0.8), rim_strength=0.6)
    line = material('Cat dark stripe', stripe, roughness=0.8)
    lid = material('Cat closed eyelid', (0.04, 0.015, 0.01), roughness=0.6)
    pink = material('Cat pink skin', (0.95, 0.42, 0.45), roughness=0.5)
    mouth = material('Cat mouth inside', (0.14, 0.02, 0.03), roughness=0.7)
    tongue = material('Cat tongue', (1.0, 0.55, 0.62), roughness=0.4, coat=0.4)
    # The body rises from the chest, low over the outstretched paws, to the
    # raised rump; head toward -y.
    tube('Cat body', [(x, y + py, pz) for py, pz in
                      ((-0.24, 0.19), (-0.12, 0.25), (0.02, 0.33), (0.16, 0.40),
                       (0.27, 0.44), (0.35, 0.43), (0.40, 0.40))],
         [(0.11, 0.10), (0.13, 0.12), (0.145, 0.13), (0.155, 0.14), (0.15, 0.135),
          (0.12, 0.11), (0.0, 0.0)], fur, sides=32, smooth=True)
    sphere('Cat chest', (x, y - 0.25, 0.19), (0.115, 0.10, 0.115), cream, 24)
    for side in (-1, 1):
        tube('Cat foreleg', [(x + side * 0.07, y + py, pz) for py, pz in
                             ((-0.22, 0.15), (-0.34, 0.08), (-0.46, 0.045))],
             [0.055, 0.05, 0.047], limb_fur, sides=16, smooth=True)
        sphere('Cat fore paw', (x + side * 0.07, y - 0.50, 0.035), (0.058, 0.075, 0.035), cream, 16)
        # The hind leg folds in a Z: a thick thigh from the hip forward and
        # down to the knee, the shank back down to the hock, held high as a
        # cat's is, and the long foot down and a little forward to the paw.
        hx = x + side * 0.115
        hip, knee, hock = (0.32, 0.42), (0.21, 0.27), (0.39, 0.20)
        tube('Cat thigh', [(hx, y + py, pz) for py, pz in
                           (hip, (0.27, 0.34), knee)],
             [0.095, 0.085, 0.05], limb_fur, sides=20, smooth=True)
        # The round, heavy haunch over the thigh, long along it.
        haunch = sphere('Cat haunch', (hx, y + 0.29, 0.36), (0.085, 0.125, 0.16),
                        limb_fur, 32)
        haunch.rotation_euler.x = -0.58
        sphere('Cat knee', (hx, y + knee[0], knee[1]), (0.05, 0.05, 0.05), limb_fur, 16)
        tube('Cat hind shank', [(hx, y + knee[0], knee[1]), (hx, y + hock[0], hock[1])],
             [0.045, 0.034], limb_fur, sides=16, smooth=True)
        sphere('Cat hock', (hx, y + hock[0], hock[1]), (0.034, 0.036, 0.036), limb_fur, 16)
        tube('Cat hind foot', [(hx, y + hock[0], hock[1]), (hx, y + 0.34, 0.04)],
             [0.036, 0.034], limb_fur, sides=16, smooth=True)
        sphere('Cat hind paw', (hx, y + 0.315, 0.033), (0.055, 0.08, 0.033), cream, 16)
    # The tail rises from the rump and hooks over toward the head side: a
    # question mark. Hooked sideways (-x, screen left once turned) rather
    # than forward, so the camera sees the hook rather than its edge.
    tail = [(0.0, 0.38, 0.43), (0.01, 0.42, 0.53), (0.03, 0.44, 0.64), (0.06, 0.44, 0.74),
            (0.06, 0.44, 0.84), (0.02, 0.44, 0.92), (-0.05, 0.44, 0.94), (-0.11, 0.44, 0.90),
            (-0.13, 0.44, 0.83), (-0.12, 0.44, 0.78)]
    # Thick with fur rather than flesh: the surface is broken into tufts,
    # so its outline is ragged instead of a smooth tube's.
    fluffy = [tube('Cat question-mark tail', [(x + px, y + py, pz) for px, py, pz in tail],
                   [r * CAT_TAIL_GIRTH for r in
                    (0.045, 0.045, 0.043, 0.042, 0.041, 0.04, 0.039, 0.037, 0.035, 0.03)],
                   limb_fur, sides=24, smooth=True, up=(0, 1, 0)),
              sphere('Cat tail tip', (x - 0.12, y + 0.44, 0.775), (0.03 * CAT_TAIL_GIRTH,) * 3,
                     limb_fur, 24)]
    tufts = bpy.data.textures.new('Cat tail tufts', 'CLOUDS')
    tufts.noise_scale = 0.05
    tufts.noise_depth = 1
    for obj in fluffy:
        obj.modifiers.new('Fine mesh', 'SUBSURF').levels = 2
        fur_tufts = obj.modifiers.new('Fur tufts', 'DISPLACE')
        fur_tufts.texture = tufts
        fur_tufts.texture_coords = 'GLOBAL'
        fur_tufts.strength = CAT_TAIL_TUFTS
        fur_tufts.mid_level = 0.5
    neck_start = set(bpy.data.objects)
    tube('Cat neck', [(x, y - 0.20, 0.20), (x, y - 0.27, 0.30), (x, y - 0.30, 0.36)],
         [0.09, 0.085, 0.08], limb_fur, sides=24, smooth=True)
    head_start = set(bpy.data.objects)
    # The head is built facing the front, then pitched up for the yawn: a
    # cranium, a short muzzle in front of it (the upper jaw) with the cheeks
    # either side, and a lower jaw swung down from its hinge, the dark mouth
    # between the jaws and the tongue lying on the lower one.
    cx, cy, cz = x, y - 0.34, 0.44
    rx, ry, rz = 0.15, 0.13, 0.125
    carved = [sphere('Cat head', (cx, cy, cz), (rx, ry, rz), plain, 40)]

    def front(dx, dz, out=0.0):
        """The point on the front of the cranium `dx` across and `dz` up
        from its centre, `out` further forward."""
        t = max(0.0, 1 - (dx / rx) ** 2 - (dz / rz) ** 2)
        return (cx + dx, cy - ry * math.sqrt(t) - out, cz + dz)

    carved.append(sphere('Cat muzzle', (cx, cy - 0.105, cz - 0.04), (0.064, 0.06, 0.041),
                         cream, 32))
    for side in (-1, 1):
        carved.append(sphere('Cat cheek', (cx + side * 0.06, cy - 0.075, cz - 0.045),
                             (0.073, 0.067, 0.062), cream, 24))
        # Broad ears, their tips leaning outward, flat in front and bulging
        # only behind, with a tuft of cream ear hair set into the flat front
        # of each so only its middle shows.
        pyramid('Cat ear', (cx + side * 0.08, cy + 0.0, cz + 0.08), 0.075, 0.045,
                (cx + side * 0.15, cy + 0.0, cz + 0.20), plain, front_depth=0.0)
        pyramid('Cat ear hair', (cx + side * 0.08, cy + 0.004, cz + 0.09), 0.05, 0.012,
                (cx + side * 0.135, cy - 0.004, cz + 0.178), cream)
        # Eyes squeezed shut, just above the muzzle on the face: arcs bulging
        # upward, rising from the inner to the outer corner, the pair like
        # an upside-down 八.
        tube('Cat closed eye', [front(side * dx, dz, 0.003) for dx, dz in
                                ((0.03, 0.0), (0.05, 0.019), (0.075, 0.03), (0.10, 0.033))],
             [0.011] * 4, lid, sides=8, smooth=True)
    for dx in (-0.04, 0.0, 0.04):
        tube('Cat forehead stripe', [front(dx, dz, 0.002) for dz in (0.11, 0.085, 0.06)],
             [0.01, 0.012, 0.007], line, sides=8, smooth=True)
    sphere('Cat nose', (cx, cy - 0.162, cz - 0.012), (0.022, 0.014, 0.014), pink, 16)
    # The lower jaw and the tongue on it are built shut, then swung open.
    jaw_start = set(bpy.data.objects)
    # The front half of an ellipsoid (seen from above, an oval cut across
    # with the half toward the body thrown away): widest at the cut, where
    # it joins the face, rounding off to the chin.
    jaw = sphere('Cat lower jaw', (cx, cy - 0.015, cz - 0.095), (0.081, 0.15, 0.028), cream, 24)
    mesh = bmesh.new()
    mesh.from_mesh(jaw.data)
    bmesh.ops.bisect_plane(mesh, geom=mesh.verts[:] + mesh.edges[:] + mesh.faces[:],
                           plane_co=(0, 0, 0), plane_no=(0, 1, 0), clear_outer=True)
    for face in bmesh.ops.holes_fill(mesh, edges=mesh.edges[:], sides=0)['faces']:
        face.smooth = False
    mesh.to_mesh(jaw.data)
    mesh.free()
    sphere('Cat tongue', (cx, cy - 0.11, cz - 0.075), (0.043, 0.065, 0.014), tongue, 24)
    hinge = Vector((cx, cy - 0.01, cz - 0.075))
    transform_new(jaw_start, Matrix.Translation(hinge) @ Matrix.Rotation(CAT_JAW_OPEN, 4, 'X')
                  @ Matrix.Translation(-hinge))
    # The mouth is carved out of the cranium, muzzle and cheeks above the
    # opened lower jaw by a cylinder lying across the face; the carved walls
    # take the cylinder's dark color, so the hollow reads as the inside of
    # the mouth without a part of its own.
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.05, depth=0.10,
                                        location=(cx, cy - 0.10, cz - 0.11),
                                        rotation=(0, math.pi / 2, 0))
    cutter = finish(bpy.context.object, mouth, True, 'Cat mouth cutter')
    for obj in carved:
        carve = obj.modifiers.new('Mouth', 'BOOLEAN')
        carve.operation = 'DIFFERENCE'
        carve.solver = 'EXACT'
        carve.material_mode = 'TRANSFER'
        carve.object = cutter
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=carve.name)
    bpy.data.objects.remove(cutter)
    neck = Vector((cx, cy + 0.05, cz - 0.05))
    transform_new(head_start, Matrix.Translation(neck) @ Matrix.Rotation(-CAT_HEAD_TILT, 4, 'X')
                  @ Matrix.Translation(-neck))
    # The neck and head reach a little further forward from the chest.
    transform_new(neck_start, Matrix.Translation((0, -CAT_HEAD_FORWARD, 0)))


def fairy_seer(x, y, tone, gender='female'):
    """Fairy Seer (S), a Stage 6 member: a farmer who also studies the
    fairies, kin in look to the Sylvan Elf. The same wide straw hat, with a
    band of sky-blue flowers; the Sylvan Elf's colors turned round, a
    calf-length oatmeal dress under a moss green bib apron (matte, not the
    fairies' glowing green), sleeves rolled to the elbows and brown boots.
    A soft chestnut braid falls over one shoulder. One hand raises a
    small clay mug of the Sylvan Elf's flower nectar, a little cousin of its
    pot; the other holds an open field notebook, with a pencil in the apron
    pocket, the researcher. No pointed ears. `tone` picks one of
    `MEMBER_SKINS`; `gender` 'female' wears the dress and bib apron with a
    braid, 'male' moss green bib overalls over an oatmeal shirt, with short
    hair and a little broader shoulders.
    """
    male = gender == 'male'
    dress = material('Fairy Seer oatmeal dress', (0.88, 0.82, 0.68), 0.05, 0.65,
                     rim=(1.0, 0.95, 0.85), rim_strength=0.6)
    apron = material('Fairy Seer moss apron', (0.24, 0.34, 0.13), 0.0, 0.7,
                     rim=(0.8, 0.9, 0.6), rim_strength=0.5)
    straw = material('Fairy Seer straw hat', (0.88, 0.70, 0.30), 0.0, 0.7,
                     rim=(1.0, 0.9, 0.6), rim_strength=0.6)
    flower = material('Fairy Seer blue flowers', (0.40, 0.65, 1.0), 0.1, 0.4)
    boots = material('Fairy Seer brown boots', (0.32, 0.20, 0.10), 0.0, 0.55,
                     rim=(1.0, 0.8, 0.6), rim_strength=0.4)
    wood = material('Fairy Seer wood', (0.45, 0.28, 0.13), 0.0, 0.45, coat=0.4,
                    rim=(1.0, 0.85, 0.6), rim_strength=0.5)
    clay = material('Fairy Seer clay mug', (0.55, 0.30, 0.15), 0.0, 0.5, coat=0.5)
    # The Sylvan Elf's flower nectar: clear honey-amber, glowing faintly.
    nectar = material('Fairy Seer flower nectar', (1.0, 0.70, 0.22), 0.6, 0.05,
                      emission=(1.0, 0.65, 0.2), strength=0.25, coat=1.0,
                      rim=(1.0, 0.9, 0.6), rim_strength=0.6)
    paper = material('Fairy Seer notebook pages', (0.95, 0.92, 0.82), 0.0, 0.6)
    cover = material('Fairy Seer notebook cover', (0.40, 0.22, 0.12), 0.0, 0.5)
    ink = material('Fairy Seer ink', (0.15, 0.12, 0.10), 0.0, 0.6)
    pencil = material('Fairy Seer pencil', (0.95, 0.70, 0.15), 0.0, 0.4)
    skin = material('Fairy Seer skin ' + tone, MEMBER_SKINS[tone], 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    hair = material('Fairy Seer chestnut hair', (0.36, 0.17, 0.07), 0.1, 0.4,
                    rim=(1.0, 0.75, 0.5), rim_strength=0.7, coat=0.3)
    eye = material('Fairy Seer eyes', (0.04, 0.03, 0.02), roughness=0.2, coat=1.0)
    # Turned 30 degrees about X, a flat part faces the 60-degree camera.
    facing = math.radians(30)
    toward = Vector((0, -math.sin(facing), math.cos(facing)))
    down = Vector((0, -math.cos(facing), -math.sin(facing)))

    def skirt_radius(z):
        # The dress skirt from elf_figure, hem 0.14, hip 0.58.
        if z < 0.36:
            return 0.24 + (0.19 - 0.24) * (z - 0.14) / 0.22
        return 0.19 + (0.14 - 0.19) * (z - 0.36) / 0.22

    def overalls(x, y):
        # Bib overalls: the seat and straight legs in moss green, turned up
        # once above the boots.
        tube('Fairy Seer overalls seat', [(x, y, 0.36), (x, y, 0.47), (x, y, 0.60)],
             [(0.15, 0.12), (0.165, 0.13), (0.165, 0.135)], apron, sides=24, smooth=True)
        for side in (-1, 1):
            hip, knee = (x + side * 0.08, y, 0.42), (x + side * 0.10, y - 0.01, 0.24)
            ankle = (x + side * 0.11, y, 0.10)
            tube('Fairy Seer overalls leg', [hip, knee, ankle], [0.08, 0.072, 0.066], apron,
                 sides=12, smooth=True)
            tube('Fairy Seer overalls cuff', [(ankle[0], ankle[1], 0.10), (ankle[0], ankle[1], 0.14)],
                 [0.074, 0.074], apron, sides=12, smooth=True)
            tube('Fairy Seer boot', [(ankle[0], ankle[1] + 0.03, 0.10),
                                     (ankle[0], ankle[1] - 0.05, 0.05),
                                     (ankle[0], ankle[1] - 0.11, 0.035)],
                 [0.072, 0.068, 0.05], boots, sides=12, smooth=True)

    def body(x, y):
        if male:
            overalls(x, y)
        else:
            apron_skirt(x, y)
        bib(x, y)
        hands(x, y)

    def apron_skirt(x, y):
        # Boots showing under the hem, toes out a little.
        for side in (-1, 1):
            tube('Fairy Seer boot', [(x + side * 0.08, y, 0.16), (x + side * 0.09, y - 0.03, 0.06),
                                     (x + side * 0.11, y - 0.10, 0.04),
                                     (x + side * 0.12, y - 0.14, 0.04)],
                 [0.06, 0.065, 0.055, 0], boots, sides=12, smooth=True)
        # The bib apron: a curved panel over the front of the skirt and a
        # bib on the chest, held by straps over the shoulders.
        rows = [0.20, 0.30, 0.40, 0.50, 0.58]
        cols = [math.radians(a) for a in range(-55, 56, 11)]
        verts = []
        for z in rows:
            r = skirt_radius(z) + 0.012
            verts += [(x + r * math.sin(a), y - r * math.cos(a), z) for a in cols]
        n = len(cols)
        faces = [(i * n + k, i * n + k + 1, (i + 1) * n + k + 1, (i + 1) * n + k)
                 for i in range(len(rows) - 1) for k in range(n - 1)]
        panel = mesh_object('Fairy Seer apron skirt', verts, faces, apron, True)
        panel.modifiers.new('Apron thickness', 'SOLIDIFY').thickness = 0.01
        tube('Fairy Seer apron tie', [(x - 0.16, y - 0.08, 0.58), (x, y - 0.17, 0.58),
                                      (x + 0.16, y - 0.08, 0.58)], [0.02] * 3, apron,
             sides=6, smooth=True)

    def bib(x, y):
        block('Fairy Seer apron bib', (x, y - 0.165, 0.70), (0.20, 0.03, 0.22), apron, 0.02,
              (-0.10, 0, 0))
        for side in (-1, 1):
            tube('Fairy Seer apron strap', [(x + side * 0.08, y - 0.17, 0.80),
                                            (x + side * 0.11, y - 0.10, 0.88),
                                            (x + side * 0.12, y + 0.05, 0.88)],
                 [0.016] * 3, apron, sides=6, smooth=True)
        # A pocket on the bib with a pencil standing in it.
        block('Fairy Seer apron pocket', (x - 0.05, y - 0.185, 0.66), (0.08, 0.012, 0.07), apron,
              0.01, (-0.10, 0, 0))
        tube('Fairy Seer pencil', [(x - 0.03, y - 0.19, 0.64), (x - 0.025, y - 0.20, 0.76)],
             [0.009, 0.009], pencil, sides=6)

    def hands(x, y):
        # Sleeves rolled up to the elbows, the forearms bare.
        def arm(name, shoulder, elbow, wrist):
            shoulder, elbow, wrist = Vector(shoulder), Vector(elbow), Vector(wrist)
            tube(name + ' sleeve', [shoulder, shoulder.lerp(elbow, 0.5), elbow],
                 [0.06, 0.062, 0.058], dress, sides=12, smooth=True)
            roll = elbow.lerp(shoulder, 0.12)
            tube(name + ' rolled cuff', [roll, elbow.lerp(wrist, 0.08)], [0.068, 0.066], dress,
                 sides=12, smooth=True)
            tube(name + ' forearm', [elbow, wrist], [0.042, 0.034], skin, sides=10, smooth=True)

        # The right hand (screen left) raises a small clay mug of fairy
        # nectar by its handle, a little cousin of the Sylvan Elf's pot,
        # open to the camera so the nectar shows.
        cx, cy, cz = x - 0.30, y - 0.22, 0.82
        m = 1.3
        profile = [(0, 0.0), (0.042, 0.0), (0.05, 0.012), (0.052, 0.08), (0.049, 0.092),
                   (0.043, 0.09), (0.041, 0.08), (0.039, 0.014), (0, 0.012)]
        profile = [(r * m, z * m) for r, z in profile]
        sides, verts, rings = 20, [], []
        for r, z in profile:
            if r == 0:
                rings.append([len(verts)])
                verts.append((cx, cy, cz + z))
                continue
            rings.append(list(range(len(verts), len(verts) + sides)))
            verts += [(cx + r * math.cos(2 * math.pi * k / sides),
                       cy + r * math.sin(2 * math.pi * k / sides), cz + z) for k in range(sides)]
        faces = []
        for r1, r2 in zip(rings, rings[1:]):
            if len(r1) == 1:
                faces += [(r1[0], r2[(k + 1) % sides], r2[k]) for k in range(sides)]
            elif len(r2) == 1:
                faces += [(r1[k], r1[(k + 1) % sides], r2[0]) for k in range(sides)]
            else:
                faces += [(r1[k], r1[(k + 1) % sides], r2[(k + 1) % sides], r2[k])
                          for k in range(sides)]
        mesh_object('Fairy Seer nectar mug', verts, faces, clay, True)
        sphere('Fairy Seer mug nectar', (cx, cy, cz + 0.078 * m), (0.04 * m, 0.04 * m, 0.005), nectar, 20)
        handle = Vector((cx - 0.056 * m, cy, cz + 0.046 * m))
        bpy.ops.mesh.primitive_torus_add(major_radius=0.026 * m, minor_radius=0.009 * m,
                                         location=handle,
                                         rotation=(math.pi / 2, 0, 0))
        finish(bpy.context.object, clay, True, 'Fairy Seer mug handle')
        # The hand closes round the handle, covering it from the front.
        grip = handle + Vector((-0.012, -0.012, -0.004))
        arm('Fairy Seer right', (x - 0.17, y, 0.84), (x - 0.30, y - 0.03, 0.68),
            grip - Vector((0.01, 0, 0.03)))
        sphere('Fairy Seer right hand', tuple(grip), (0.042, 0.045, 0.048), skin, 16)
        # The left hand holds an open notebook before the waist, turned up
        # to the camera.
        book = Vector((x + 0.08, y - 0.27, 0.66))
        arm('Fairy Seer left', (x + 0.17, y, 0.84), (x + 0.26, y - 0.03, 0.68),
            (x + 0.17, y - 0.22, 0.62))
        sphere('Fairy Seer left hand', (x + 0.15, y - 0.25, 0.62), (0.045, 0.045, 0.04), skin, 16)
        for side in (-1, 1):
            rotation = (facing, side * math.radians(10), 0)
            half = book + Vector((side * 0.055, 0, 0)) + toward * 0.0
            block('Fairy Seer notebook cover', tuple(half - toward * 0.008),
                  (0.115, 0.15, 0.006), cover, 0.003, rotation)
            block('Fairy Seer notebook page', tuple(half), (0.105, 0.14, 0.012), paper, 0.003,
                  rotation)
            for k in range(3):
                line = half + Vector((0, 0, 0)) + toward * 0.008 + (-down) * (0.035 - k * 0.03)
                tube('Fairy Seer notes', [line - Vector((0.035, 0, 0)), line + Vector((0.035, 0, 0))],
                     [0.003, 0.003], ink, sides=4)

    def head(x, y):
        if male:
            short_hair(x, y)
        else:
            braided_hair(x, y)
        hat(x, y)

    def short_hair(x, y):
        # Short chestnut hair under the hat: a little over the temples to
        # the top of the ear, and a short back over the nape.
        sphere('Fairy Seer hair cap', (x, y + 0.04, 1.07), (0.152, 0.14, 0.125), hair, 32)
        for side in (-1, 1):
            tube('Fairy Seer hair side', [(x + side * 0.10, y - 0.07, 1.12),
                                          (x + side * 0.142, y - 0.04, 1.07),
                                          (x + side * 0.145, y - 0.01, 1.02)],
                 [0.045, 0.04, 0.022], hair, sides=10, smooth=True)
        sphere('Fairy Seer hair nape', (x, y + 0.085, 1.02), (0.13, 0.08, 0.08), hair, 24)

    def braided_hair(x, y):
        # Chestnut hair, a soft braid over the left shoulder (screen right)
        # tied with a blue ribbon, under the Sylvan Elf's wide straw hat
        # with a band of small sky-blue flowers.
        sphere('Fairy Seer hair cap', (x, y + 0.04, 1.07), (0.155, 0.14, 0.13), hair, 32)
        for side in (-1, 1):
            sphere('Fairy Seer side hair', (x + side * 0.11, y - 0.03, 1.08), (0.05, 0.06, 0.07), hair, 16)
        braid = [(x + 0.11, y + 0.02, 1.02), (x + 0.15, y - 0.03, 0.94), (x + 0.15, y - 0.07, 0.86)]
        tube('Fairy Seer braid', braid, [0.045, 0.04, 0.03], hair, sides=10, smooth=True)
        sphere('Fairy Seer braid ribbon', braid[-1], (0.035, 0.025, 0.02), flower, 12)
        tube('Fairy Seer braid tip', [braid[-1], (x + 0.15, y - 0.08, 0.80)], [0.028, 0], hair,
             sides=8, smooth=True)

    def hat(x, y):
        bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.24, depth=0.02,
                                            location=(x, y + 0.02, 1.17))
        finish(bpy.context.object, straw, True, 'Fairy Seer hat brim')
        tube('Fairy Seer hat crown', [(x, y + 0.02, 1.17), (x, y + 0.02, 1.25), (x, y + 0.02, 1.28)],
             [0.14, 0.13, 0.11], straw, sides=24, smooth=True)
        for k in range(5):
            a = math.radians(-150 + k * 30)
            sphere('Fairy Seer hat flower', (x + 0.145 * math.cos(a), y + 0.02 + 0.145 * math.sin(a), 1.20),
                   (0.032, 0.032, 0.028), flower, 12)

    elf_figure(x, y, 'Fairy Seer', dress, skin, eye, body, head,
               skirt=None if male else (0.24, 0.19, 0.14), skirt_z=(0.14, 0.36, 0.58),
               ears=False, girth=1.08 if male else 1.0,
               head_scale=member_head_scale('seer'))


def mason(x, y, tone, gender='male'):
    """Mason (M), a Stage 9 member: a stonemason who raises barricades for
    the party, sturdily built, dressed as a working craftsman of old: a
    loose madder red tunic, its skirt below the belt dark indigo, with short sleeves to the elbow, belted with
    brown leather over black trousers, dark leather boots, a dark felt cap
    over short hair and, for the man, a short full beard. A chisel and a leather pouch
    hang at the belt. One hand holds a hammer with a squared block head,
    raised out to the side; a magic tool, its dark steel glows the fairies'
    cyan as the Rogue's knife does, with a rune line down its face, glowing
    striking faces and a gem in the pommel. The other fist rests on the
    belt. `tone` picks one of `MEMBER_SKINS`; `gender` 'male' has the
    beard, 'female' no beard, her hair gathered in a small bun at the nape
    under the cap, and a little narrower shoulders.
    """
    male = gender == 'male'
    broad = 1.0 if male else 0.95  # her shoulders' spread
    tunic = material('Mason madder red tunic', (0.42, 0.055, 0.035), 0.0, 0.7,
                     rim=(1.0, 0.7, 0.6), rim_strength=0.55)
    # The tunic's skirt below the belt in a quieter dark indigo, so the red
    # stays on the chest and sleeves.
    skirt = material('Mason indigo tunic skirt', (0.035, 0.045, 0.10), 0.0, 0.75,
                     rim=(0.6, 0.65, 0.85), rim_strength=0.6)
    trousers = material('Mason black trousers', (0.035, 0.035, 0.04), 0.0, 0.7,
                        rim=(0.55, 0.6, 0.75), rim_strength=0.7)
    boots = material('Mason dark leather boots', (0.10, 0.06, 0.03), 0.0, 0.55,
                     rim=(1.0, 0.8, 0.6), rim_strength=0.45)
    leather = material('Mason brown leather', (0.30, 0.17, 0.07), 0.0, 0.5,
                       rim=(1.0, 0.8, 0.55), rim_strength=0.7)
    brass = material('Mason brass buckle', (1.0, 0.78, 0.35), roughness=0.18, metallic=0.8,
                     emission=(1.0, 0.65, 0.25), strength=0.16,
                     rim=(1.0, 0.9, 0.6), rim_strength=1.6)
    felt = material('Mason dark felt cap', (0.055, 0.05, 0.05), 0.0, 0.85,
                    rim=(0.6, 0.62, 0.7), rim_strength=0.6)
    hair = material('Mason dark brown hair', (0.13, 0.075, 0.04), 0.1, 0.5,
                    rim=(0.85, 0.7, 0.55), rim_strength=0.6, coat=0.2)
    wood = material('Mason ash handle', (0.52, 0.36, 0.18), 0.0, 0.45, coat=0.3,
                    rim=(1.0, 0.85, 0.6), rim_strength=0.5)
    iron = material('Mason chisel iron', (0.45, 0.46, 0.50), roughness=0.3, metallic=0.85,
                    rim=(0.9, 0.95, 1.0), rim_strength=0.6)
    # The Rogue's knife's cyan: dark steel lit by a cyan rim, and runes.
    steel = material('Mason hammer cyan steel', (0.30, 0.42, 0.52), roughness=0.2, metallic=0.6,
                     emission=(0.1, 0.7, 1.0), strength=0.5,
                     rim=(0.1, 0.75, 1.0), rim_strength=2.0)
    rune = material('Mason hammer cyan rune', (0.1, 0.75, 1.0), emission=(0.1, 0.7, 1.0),
                    strength=3.0)
    skin = material('Mason skin ' + tone, MEMBER_SKINS[tone], 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    eye = material('Mason eyes', (0.03, 0.02, 0.02), roughness=0.2, coat=1.0)

    def arm(side, shoulder, elbow, wrist):
        # A short tunic sleeve to the elbow, a bare forearm below it.
        shoulder, elbow, wrist = Vector(shoulder), Vector(elbow), Vector(wrist)
        sphere('Mason shoulder', tuple(shoulder), (0.09, 0.085, 0.075), tunic, 24)
        tube('Mason %s sleeve' % side, [shoulder, shoulder.lerp(elbow, 0.5), elbow],
             [0.072, 0.075, 0.074], tunic, sides=14, smooth=True)
        tube('Mason %s forearm' % side, [elbow, elbow.lerp(wrist, 0.5), wrist],
             [0.052, 0.050, 0.040], skin, sides=12, smooth=True)

    def body(x, y):
        # Black trousers and dark boots under the tunic's hem.
        tube('Mason trouser seat', [(x, y, 0.34), (x, y, 0.46), (x, y, 0.58)],
             [(0.17, 0.135), (0.18, 0.14), (0.18, 0.14)], trousers, sides=24, smooth=True)
        for side in (-1, 1):
            hip, knee = (x + side * 0.09, y, 0.42), (x + side * 0.115, y - 0.01, 0.24)
            ankle = (x + side * 0.12, y, 0.10)
            tube('Mason trouser leg', [hip, knee, ankle], [0.095, 0.085, 0.075], trousers,
                 sides=12, smooth=True)
            tube('Mason boot', [(ankle[0], ankle[1] + 0.03, 0.12), (ankle[0], ankle[1] - 0.05, 0.05),
                                (ankle[0], ankle[1] - 0.12, 0.035)],
                 [0.08, 0.075, 0.055], boots, sides=12, smooth=True)
        # The belt, its buckle, a pouch on the left hip and a chisel on the
        # right, point down.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.205, minor_radius=0.026,
                                         location=(x, y, 0.56))
        belt = finish(bpy.context.object, leather, True, 'Mason belt')
        belt.scale = (1.0, 0.82, 1.0)
        block('Mason belt buckle', (x, y - 0.17, 0.56), (0.07, 0.02, 0.06), brass, 0.008)
        block('Mason pouch', (x + 0.17, y - 0.10, 0.48), (0.10, 0.06, 0.11), leather, 0.02,
              rotation=(0, 0, math.radians(-30)))
        tube('Mason chisel', [(x - 0.17, y - 0.12, 0.62), (x - 0.18, y - 0.13, 0.44)],
             [0.016, 0.016], iron, sides=8, smooth=True)
        cone('Mason chisel edge', (x - 0.18, y - 0.13, 0.44), (x - 0.182, y - 0.132, 0.40),
             0.016, 0.004, iron, 8, True)
        sphere('Mason upper back', (x, y + 0.03, 0.84), (0.17, 0.09, 0.07), tunic, 24)
        # Right arm (screen left) out to the side, the hammer held up and
        # outward so its head stands clear beside the shoulder.
        arm('right', (x - 0.21 * broad, y, 0.83), (x - 0.33, y - 0.02, 0.68), (x - 0.35, y - 0.09, 0.62))
        sphere('Mason right hand', (x - 0.36, y - 0.11, 0.62), (0.055, 0.055, 0.055), skin, 16)
        ahead = Vector((-0.40, -0.06, 0.92)).normalized()
        across = Vector((0.92, 0, 0.40)).normalized()
        front = ahead.cross(across).normalized()
        if front.y > 0:
            front = -front
        hand = Vector((x - 0.36, y - 0.11, 0.62))
        butt = hand - ahead * 0.08
        top = hand + ahead * 0.40
        tube('Mason hammer handle', [butt, hand, top], [0.024, 0.024, 0.022], wood, sides=10,
             smooth=True)
        tube('Mason hammer grip', [hand - ahead * 0.06, hand + ahead * 0.06], [0.028, 0.028],
             leather, sides=10, smooth=True)
        sphere('Mason hammer pommel gem', tuple(butt - ahead * 0.012), (0.03, 0.03, 0.03), rune, 16)
        # The squared head: a block across the handle's top, its long axis
        # along `across`, its broad face toward the camera.
        frame = Matrix((across, ahead, front)).transposed().to_euler()
        block('Mason hammer head', tuple(top), (0.24, 0.11, 0.11), steel, 0.012, rotation=frame)
        for end in (-1, 1):
            face = top + across * (0.122 * end)
            block('Mason hammer striking face', tuple(face), (0.006, 0.085, 0.085), rune, 0.004,
                  rotation=frame)
        tube('Mason hammer rune line', [top - across * 0.085 + front * 0.056,
                                        top + across * 0.085 + front * 0.056],
             [0.008, 0.008], rune, sides=6)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.026, minor_radius=0.007,
                                         location=tuple(top + front * 0.057),
                                         rotation=front.to_track_quat('Z', 'Y').to_euler())
        finish(bpy.context.object, rune, True, 'Mason hammer rune ring')
        # Left fist resting on the belt at the hip.
        arm('left', (x + 0.21 * broad, y, 0.83), (x + 0.32, y + 0.03, 0.68), (x + 0.24, y - 0.08, 0.58))
        sphere('Mason left fist', (x + 0.22, y - 0.11, 0.58), (0.055, 0.05, 0.05), skin, 16)

    def head(x, y):
        # Short hair at the sides and nape under a dark felt cap, and a short
        # full beard round the jaw below the eyes.
        for side in (-1, 1):
            tube('Mason hair side', [(x + side * 0.12, y - 0.06, 1.10),
                                     (x + side * 0.145, y - 0.02, 1.04),
                                     (x + side * 0.145, y + 0.01, 0.99)],
                 [0.04, 0.035, 0.025], hair, sides=10, smooth=True)
        sphere('Mason hair nape', (x, y + 0.09, 1.02), (0.13, 0.075, 0.08), hair, 24)
        sphere_shell('Mason cap', (x, y + 0.015, 1.075), (0.165, 0.163, 0.15), felt,
                     lambda c: c.z > 0.22 - 0.25 * c.y, 0.025)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.155, minor_radius=0.018,
                                         location=(x, y + 0.02, 1.10),
                                         rotation=(math.radians(-14), 0, 0))
        finish(bpy.context.object, felt, True, 'Mason cap band')
        if not male:
            # Her hair gathered back into a small bun at the nape.
            sphere('Mason hair bun', (x, y + 0.15, 1.00), (0.075, 0.065, 0.07), hair, 24)
            return
        sphere('Mason beard', (x, y - 0.075, 0.955), (0.125, 0.09, 0.075), hair, 24)
        for side in (-1, 1):
            tube('Mason beard side', [(x + side * 0.125, y - 0.02, 1.01),
                                      (x + side * 0.115, y - 0.07, 0.96)],
                 [0.03, 0.045], hair, sides=10, smooth=True)
        tube('Mason moustache', [(x - 0.06, y - 0.13, 0.975), (x, y - 0.145, 0.99),
                                 (x + 0.06, y - 0.13, 0.975)], [0.018, 0.022, 0.018], hair,
             sides=8, smooth=True)

    elf_figure(x, y, 'Mason', skirt, skin, eye, body, head, skirt=(0.225, 0.21, 0.19), torso=tunic,
               skirt_z=(0.32, 0.45, 0.58), ears=False,
               body_radii=[(rx * (1.0 if male else 0.93), ry) for rx, ry in
                           ((0.19, 0.15), (0.235, 0.175), (0.225, 0.165), (0.095, 0.085))],
               head_scale=member_head_scale('mason'))


def matte_hair(mat, color):
    """Make `mat` read slightly rough rather than a smooth shell: matte,
    with a soft sheen, and a fine, even grain mottling its colour a little
    and bumped into it."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.85
    bsdf.inputs['Sheen Weight'].default_value = 0.15
    textured(mat, 35.0, 1.0, kind='noise')
    grain = next(node for node in nodes if node.bl_idname == 'ShaderNodeTexNoise')
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (*(0.7 * c for c in color), 1)
    ramp.color_ramp.elements[1].position = 0.65
    ramp.color_ramp.elements[1].color = (*(min(1.0, 1.2 * c) for c in color), 1)
    links.new(grain.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    return mat


# The researcher's body is stretched up less than the elves' (ELF_STRETCH),
# to look a squat dwarf.
RESEARCHER_STRETCH = 1.05


# The researcher's facings other than down (toward the camera), as the yaw
# from facing down, for fleeing the device in the intro skit.
RESEARCHER_FACINGS = {'left': -math.radians(60), 'right': math.radians(60), 'up': math.pi}


def researcher(x, y, facing='down'):
    """The Stage 8 researcher (R) who runs the experimental device and
    flees it in the intro skit: a short, stout dwarf scholar, steampunk, in
    a white lab coat to the thighs, open over a brown waistcoat with brass buttons,
    dark trousers and boots, brass goggles pushed up on the forehead, long
    copper hair down the back and a long beard down the chest, a clipboard
    held to the chest and a spanner in the other hand. `facing` turns him
    to one of RESEARCHER_FACINGS."""
    coat = material('Researcher white coat', (0.78, 0.78, 0.74), 0.0, 0.7,
                    rim=(0.85, 0.9, 1.0), rim_strength=0.45)
    vest = material('Researcher brown waistcoat', (0.20, 0.10, 0.045), 0.0, 0.6,
                    rim=(1.0, 0.8, 0.6), rim_strength=0.5)
    trousers = material('Researcher dark trousers', (0.05, 0.045, 0.05), 0.0, 0.7,
                        rim=(0.55, 0.6, 0.75), rim_strength=0.7)
    boots = material('Researcher boots', (0.10, 0.06, 0.03), 0.0, 0.55,
                     rim=(1.0, 0.8, 0.6), rim_strength=0.45)
    leather = material('Researcher leather', (0.30, 0.17, 0.07), 0.0, 0.5,
                       rim=(1.0, 0.8, 0.55), rim_strength=0.7)
    brass = material('Researcher brass', (1.0, 0.78, 0.35), roughness=0.18, metallic=0.8,
                     emission=(1.0, 0.65, 0.25), strength=0.16,
                     rim=(1.0, 0.9, 0.6), rim_strength=1.6)
    lens = material('Researcher goggle lens', (0.9, 0.55, 0.15), roughness=0.1,
                    emission=(1.0, 0.55, 0.1), strength=0.5, coat=1.0)
    hair = matte_hair(material('Researcher copper hair', (0.42, 0.15, 0.05), 0.0, 0.85,
                               rim=(0.9, 0.7, 0.55), rim_strength=0.6),
                      (0.42, 0.15, 0.05))
    iron = material('Researcher spanner iron', (0.45, 0.46, 0.50), roughness=0.3, metallic=0.85,
                    rim=(0.9, 0.95, 1.0), rim_strength=0.6)
    board = material('Researcher clipboard', (0.40, 0.25, 0.12), 0.0, 0.5,
                     rim=(1.0, 0.85, 0.6), rim_strength=0.5)
    paper = material('Researcher paper', (0.85, 0.83, 0.74), 0.0, 0.8)
    skin = material('Researcher dwarf skin', (0.88, 0.62, 0.48), 0.2, 0.4,
                    rim=(1.0, 0.9, 0.8), rim_strength=0.6)
    eye = material('Researcher eyes', (0.03, 0.02, 0.02), roughness=0.2, coat=1.0)

    def arm(shoulder, elbow, wrist):
        shoulder, elbow, wrist = Vector(shoulder), Vector(elbow), Vector(wrist)
        sphere('Researcher shoulder', tuple(shoulder), (0.085, 0.08, 0.075), coat, 24)
        tube('Researcher upper sleeve', [shoulder, shoulder.lerp(elbow, 0.5), elbow],
             [0.072, 0.072, 0.068], coat, sides=14, smooth=True)
        sphere('Researcher elbow', tuple(elbow), (0.068, 0.068, 0.068), coat, 16)
        tube('Researcher lower sleeve', [elbow, elbow.lerp(wrist, 0.5), wrist],
             [0.066, 0.062, 0.058], coat, sides=14, smooth=True)

    def body(x, y):
        tube('Researcher trouser seat', [(x, y, 0.32), (x, y, 0.45), (x, y, 0.58)],
             [(0.18, 0.14), (0.19, 0.145), (0.19, 0.145)], trousers, sides=24, smooth=True)
        for side in (-1, 1):
            hip, knee = (x + side * 0.09, y, 0.40), (x + side * 0.11, y - 0.01, 0.24)
            ankle = (x + side * 0.115, y, 0.10)
            tube('Researcher trouser leg', [hip, knee, ankle], [0.095, 0.085, 0.075], trousers,
                 sides=12, smooth=True)
            tube('Researcher boot', [(ankle[0], ankle[1] + 0.03, 0.12),
                                     (ankle[0], ankle[1] - 0.05, 0.05),
                                     (ankle[0], ankle[1] - 0.12, 0.035)],
                 [0.075, 0.07, 0.05], boots, sides=12, smooth=True)
        # The waistcoat showing down the coat's open front, its buttons and
        # the cravat at the throat; the coat's lapels either side.
        block('Researcher waistcoat', (x, y - 0.135, 0.71), (0.13, 0.05, 0.30), vest, 0.02)
        for z in (0.63, 0.70, 0.77):
            sphere('Researcher button', (x, y - 0.163, z), (0.014, 0.008, 0.014), brass, 12)
        for side in (-1, 1):
            tube('Researcher lapel', [(x + side * 0.05, y - 0.11, 0.88),
                                      (x + side * 0.095, y - 0.155, 0.74),
                                      (x + side * 0.10, y - 0.17, 0.58),
                                      (x + side * 0.11, y - 0.19, 0.40)],
                 [0.02, 0.026, 0.024, 0.022], coat, sides=10, smooth=True)
        sphere('Researcher upper back', (x, y + 0.03, 0.84), (0.16, 0.09, 0.07), coat, 24)
        # The long beard, from under the chin of the tilted-back head down
        # over the chest, full to near its end, then rounded off.
        tube('Researcher beard', [(x, y - 0.11, 0.94), (x, y - 0.17, 0.86),
                                  (x, y - 0.20, 0.78), (x, y - 0.205, 0.70)],
             [(0.13, 0.06), (0.135, 0.06), (0.13, 0.055), (0.11, 0.045)], hair, sides=20,
             smooth=True, up=(0, -1, 0))  # (each ring wide across, thin front to back)
        sphere('Researcher beard top', (x, y - 0.11, 0.94), (0.13, 0.06, 0.06), hair, 24)
        sphere('Researcher beard tip', (x, y - 0.205, 0.70), (0.11, 0.045, 0.045), hair, 24)
        # Right arm (screen left) down at the side, a spanner in the hand.
        arm((x - 0.23, y, 0.83), (x - 0.25, y - 0.01, 0.66), (x - 0.26, y - 0.04, 0.53))
        sphere('Researcher right hand', (x - 0.265, y - 0.05, 0.50), (0.05, 0.05, 0.05), skin, 16)
        tube('Researcher spanner', [(x - 0.27, y - 0.06, 0.53), (x - 0.29, y - 0.09, 0.30)],
             [0.017, 0.017], iron, sides=8, smooth=True)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.04, minor_radius=0.014,
                                         location=(x - 0.295, y - 0.095, 0.27),
                                         rotation=(math.radians(80), 0, 0))
        finish(bpy.context.object, iron, True, 'Researcher spanner jaw')
        # Left arm bent up, holding a clipboard to the chest.
        arm((x + 0.23, y, 0.83), (x + 0.27, y - 0.05, 0.66), (x + 0.20, y - 0.18, 0.62))
        tilt = (math.radians(-30), math.radians(-8), math.radians(12))
        block('Researcher clipboard', (x + 0.12, y - 0.22, 0.64), (0.17, 0.014, 0.22), board,
              0.006, rotation=tilt)
        block('Researcher clipboard paper', (x + 0.12, y - 0.229, 0.635), (0.145, 0.004, 0.18),
              paper, 0.002, rotation=tilt)
        block('Researcher clipboard clip', (x + 0.13, y - 0.205, 0.74), (0.07, 0.012, 0.025),
              brass, 0.004, rotation=tilt)
        sphere('Researcher left hand', (x + 0.19, y - 0.20, 0.62), (0.05, 0.045, 0.05), skin, 16)

    def head(x, y):
        # Untidy hair: a cap of hair with tufts sticking out.
        sphere_shell('Researcher hair', (x, y + 0.01, 1.05), (0.155, 0.155, 0.15), hair,
                     lambda c: c.z > 0.30 - 0.45 * c.y, 0.03)
        for dx, dy, dz, size in ((-0.08, 0.06, 1.17, 0.055), (0.07, 0.07, 1.18, 0.055),
                                 (0.0, 0.10, 1.15, 0.06)):
            sphere('Researcher hair tuft', (x + dx, y + dy, dz), (size, size, size * 0.8), hair,
                   16)
        # Long hair falling down the back and over the shoulders.
        for dx in (-0.13, -0.065, 0.0, 0.065, 0.13):
            tube('Researcher hair lock', [(x + dx, y + 0.06, 1.08),
                                          (x + dx * 1.25, y + 0.15, 0.92),
                                          (x + dx * 1.35, y + 0.17, 0.72)],
                 [0.055, 0.05, 0.02], hair, sides=12, smooth=True)
        # Locks either side of the face, falling past the shoulders, so the
        # long hair shows from the front.
        for side in (-1, 1):
            tube('Researcher side lock', [(x + side * 0.14, y - 0.02, 1.10),
                                          (x + side * 0.17, y - 0.01, 0.96),
                                          (x + side * 0.19, y - 0.02, 0.80),
                                          (x + side * 0.20, y - 0.03, 0.68)],
                 [0.045, 0.05, 0.045, 0.015], hair, sides=12, smooth=True)
        # A long full beard from the cheeks down over the chest, a moustache
        # above it.
        # The beard round the chin; its long fall down the chest is built
        # with the body (in body()), as the head is tilted back and would
        # swing it out forward.
        sphere('Researcher beard chin', (x, y - 0.09, 0.93), (0.13, 0.08, 0.09), hair, 24)
        for side in (-1, 1):
            tube('Researcher beard side', [(x + side * 0.13, y - 0.02, 1.02),
                                           (x + side * 0.12, y - 0.08, 0.95)],
                 [0.03, 0.05], hair, sides=10, smooth=True)
        tube('Researcher moustache', [(x - 0.07, y - 0.12, 0.965), (x, y - 0.145, 0.99),
                                      (x + 0.07, y - 0.12, 0.965)], [0.02, 0.026, 0.02], hair,
             sides=8, smooth=True)
        # Brass goggles pushed up on the forehead, on a leather strap.
        bpy.ops.mesh.primitive_torus_add(major_radius=0.155, minor_radius=0.013,
                                         location=(x, y + 0.01, 1.12),
                                         rotation=(math.radians(-16), 0, 0))
        finish(bpy.context.object, leather, True, 'Researcher goggle strap')
        facing = Vector((0, -0.75, 0.66)).normalized()
        for side in (-1, 1):
            centre = Vector((x + side * 0.058, y - 0.125, 1.14))
            bpy.ops.mesh.primitive_torus_add(major_radius=0.042, minor_radius=0.014,
                                             location=tuple(centre),
                                             rotation=facing.to_track_quat('Z', 'Y').to_euler())
            finish(bpy.context.object, brass, True, 'Researcher goggle rim')
            sphere('Researcher goggle lens', tuple(centre - facing * 0.002),
                   (0.034, 0.034, 0.034), lens, 16).rotation_euler = (
                       facing.to_track_quat('Z', 'Y').to_euler())

    elf_figure(x, y, 'Researcher', coat, skin, eye, body, head, skirt=(0.265, 0.25, 0.225),
               skirt_z=(0.38, 0.48, 0.58), ears=False,
               body_radii=[(0.22, 0.17), (0.265, 0.19), (0.25, 0.18), (0.10, 0.09)],
               head_scale=MEMBER_HEAD_SIZE / SIZES['researcher'], stretch=RESEARCHER_STRETCH,
               yaw=RESEARCHER_FACINGS.get(facing, 0.0))


def label(value, pos, size):
    bpy.ops.object.text_add(location=pos)
    obj = bpy.context.object
    obj.name = 'Label ' + value
    obj.data.body = value
    obj.data.align_x = 'CENTER'
    obj.data.size = size
    obj.data.extrude = 0.002
    # By name: the group shot opens a saved scene, which has its own copy.
    obj.data.materials.append(bpy.data.materials[ink_name])


def member_builder(job, gender, tone):
    """The builder for one member model; `gender` and `tone` are the letters
    of its name (see heroic_groups.py)."""
    build = {'jester': jester, 'healer': healer, 'rogue': rogue, 'knight': knight,
             'guardian': guardian, 'explorer': dungeon_explorer, 'seer': fairy_seer,
             'mason': mason}[job]
    tone = {'l': 'light', 'm': 'medium', 'd': 'dark'}[tone]
    if gender == 'n':
        return lambda x, y: build(x, y, tone)
    return lambda x, y: build(x, y, tone, {'f': 'female', 'm': 'male'}[gender])


builders = {'@': heroic_player, '@_': lambda x, y: heroic_player(x, y, collapsed=True),
            '@c': lambda x, y: heroic_player(x, y, 'c'),
            '@C': lambda x, y: heroic_player(x, y, 'C'),
            '@K': lambda x, y: heroic_player(x, y, 'blessed'),
            'a': lambda x, y: amoeba(x, y, False),
            'A': lambda x, y: amoeba(x, y, True), 'b': bison, 'B': buffalo, 'h': hurlhorn, 'shard': core_shard,
            **{f'shard{k}': (lambda k: lambda x, y: core_shard(x, y, k))(k) for k in range(1, 6)}, 'd': dragon,
            'c': chimera, 'T': treasure, 'T-toy': lambda x, y: treasure(x, y, toy=True), 'M': lambda x, y: treasure(x, y, True), 'D': great_dragon, 'l': loop_spiral, 'n': nomicon, 'o': ocular,
            'C': lambda x, y: chimera(x, y, True), 'F': lambda x, y: great_dragon(x, y, True),
            "'": lambda x, y: rank_mark(x, y, 1), '"': lambda x, y: rank_mark(x, y, 2),
            '?': lambda x, y: unknown_mark(x, y, '?'), '!': lambda x, y: unknown_mark(x, y, '!'),
            '&': lambda x, y: unknown_mark(x, y, '&'),
            'g': golem, 'w': wyrm, 'W': lambda x, y: wyrm(x, y, True), 'V': vortex, 'k': marksman, 'm': spore, 'f': flame_cobra, 'e': lambda x, y: erebus(x, y, False),
            'E': lambda x, y: erebus(x, y, True), 'X': caltrop_plant, 'i': ivy, 'p': pegasus,
            'H': high_elf, 'I': isolated_elf, 'J': javelin_elf, 'K': collector_elf,
            'L': lifebringer_elf, 'S': sylvan_elf, 'rock': golem_rock,
            'cat': yawning_cat, 'iris': lambda x, y: robot_iris.build(x, y),
            'iris2': lambda x, y: robot_iris.build(x, y, v2=True),
            'iris3': lambda x, y: robot_iris.build(x, y, v3=True),
            'researcher': researcher,
            **{f'researcher-{facing}': (lambda facing: lambda x, y: researcher(x, y, facing))(facing)
               for facing in RESEARCHER_FACINGS},
            'ration-hyorogan': hyorogan, 'ration-hardtack': hardtack, 'ration-jerky': jerky,
            **{f'{job}-{gender}-{tone}': member_builder(job, gender, tone)
               for job, gender in MEMBER_VARIANTS for tone in MEMBER_TONES},
            **{f'knight-wounded-{tone}': (lambda tone: lambda x, y: knight(
                x, y, tone, pose='wounded'))({'l': 'light', 'm': 'medium', 'd': 'dark'}[tone])
               for tone in MEMBER_TONES}}
PLAYER_SWORDS = {'@': None, '@c': 'c', '@C': 'C', '@K': 'blessed'}
builders.update({char + suffix: (lambda sword, facing: lambda x, y: heroic_player(x, y, sword, facing))(
    sword, facing) for char, sword in PLAYER_SWORDS.items() for facing, suffix, _ in PLAYER_FACINGS})


def set_preview_resolution(scene):
    # Older partial rebuilds saved a fixed height that clips the outer rows.
    grid_height = GRID_ROWS * CELL_D * math.sin(math.radians(60)) + 1.9
    scene.render.resolution_x = 1600
    scene.render.resolution_y = round(1600 * grid_height / scene.camera.data.ortho_scale)


def render_group_shot():
    """Open the others' scene, bring in the other groups, and render them all."""
    bpy.ops.wm.open_mainfile(filepath=str(blend_path('others')))
    scene = bpy.context.scene
    for group in ('monsters', 'members'):
        with bpy.data.libraries.load(str(blend_path(group))) as (source, loaded):
            loaded.collections = [name for name in source.collections
                                  if name.startswith('Character ')]
        for collection in loaded.collections:
            scene.collection.children.link(collection)
    for char, path in EXTERNAL.items():
        # Each external model is built one unit to a cell; scale it to this
        # scene's cells and stand it on its slot, labelled like the rest.
        with bpy.data.libraries.load(str(path)) as (source, loaded):
            loaded.collections = [name for name in source.collections
                                  if name.startswith('Character ')]
        x, y = CENTERS[char]
        place = Matrix.Translation((x, y, 0)) @ Matrix.Scale(CELL_W, 4)
        for collection in loaded.collections:
            scene.collection.children.link(collection)
            for obj in collection.objects:
                # matrix_basis: a just-loaded object's matrix_world is not
                # computed yet (and these have no parents).
                obj.matrix_basis = place @ obj.matrix_basis
        label(dict(ORDER)[char], (x, y - CELL_D / 2 + 0.12, 0.005), 0.12)
    # The preview's time goes mostly to Cycles treating every triangle of the
    # softly glowing meshes as a light; glows still show without that, so turn
    # it off for this group shot only (the saved scene, used for the sprites,
    # keeps it). This about halves the render time.
    for mat in bpy.data.materials:
        mat.cycles.emission_sampling = 'NONE'
    # The area lights sit near the origin and fall off toward the ends of
    # this wide group shot; for the preview only, swap each for a sun from
    # the same direction so every character is lit alike. The sun strength
    # matches the area light's irradiance at the origin (power / (pi d^2)),
    # and its angle matches the area light's apparent size.
    # (Only the scene's area lights; a model's own point lights, like the
    # Mini-Juggernaut's glow from under it, stay.)
    for light in [obj for obj in scene.objects
                  if obj.type == 'LIGHT' and obj.data.type == 'AREA']:
        distance = light.location.length
        sun = bpy.data.lights.new(light.name + ' sun', 'SUN')
        sun.energy = light.data.energy / (math.pi * distance * distance)
        sun.angle = 2 * math.atan(light.data.size / 2 / distance)
        sun.color = light.data.color
        light.data = sun
    set_preview_resolution(scene)
    scene.render.filepath = str(OUT / 'preview-angle60.png')
    bpy.ops.render.render(write_still=True)


if '--preview-only' in sys.argv:
    render_group_shot()
    sys.exit(0)
if GROUP is None:
    # Build all the scenes at once, each in its own Blender.
    # --factory-startup: a translated UI would rename the default nodes.
    children = [subprocess.Popen([bpy.app.binary_path, '--factory-startup', '--background', '--threads', '4',
                                  '--python-exit-code', '1', '--python', __file__,
                                  '--', '--group', group]) for group in GROUPS]
    if any([child.wait() for child in children]):
        sys.exit('Building a scene failed')
    if '--save-only' not in sys.argv:
        render_group_shot()
    sys.exit(0)
for char, name, x, y in ROW:
    if group_of(char) != GROUP or (ONLY and char not in ONLY) or char in EXTERNAL:
        continue
    start = set(bpy.data.objects)
    builders[char](x, y)
    character = set(bpy.data.objects) - start
    bpy.context.view_layer.update()
    pivot = Matrix.Translation((x, y, 0))
    yaw = (MONSTER_YAW if char in (*'aAbBcdDCFfghkmeEXTM', 'T-toy', 'cat') else WYRM_YAW if char in 'wW'
           else PEGASUS_YAW if char == 'p' else 0)
    resize = (pivot @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Scale(SIZES[char], 4)
              @ pivot.inverted())
    for obj in character:
        obj.matrix_world = resize @ obj.matrix_world
    # Apply the size and turn to the mesh data so the model itself is built that way.
    bpy.ops.object.select_all(action='DESELECT')
    # Volume lobes use Generated coordinates in the unrotated local box.
    meshes = [obj for obj in character
              if obj.type == 'MESH' and not obj.get('preserve_texture_space')]
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if char not in OFF_GRID:
        label(name, (x, y - CELL_D / 2 + 0.12, 0.005), 0.12)
    collection = bpy.data.collections.new('Character ' + char + ' ' + name)
    scene.collection.children.link(collection)
    for obj in set(bpy.data.objects) - start:
        for old in list(obj.users_collection):
            old.objects.unlink(obj)
        collection.objects.link(obj)
        obj['sprite'] = obj in character
        if char in OFF_GRID:
            obj.hide_render = True

if ONLY:
    set_preview_resolution(scene)
    scene['sprite_centers'] = {char: list(pos) for char, pos in CENTERS.items()}
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path(GROUP)))
    sys.exit(0)
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, -0.1))
finish(bpy.context.object, dark, True, 'Backdrop')
# Floor tiles, one per game cell, in two shades like the game's checkered
# flagstones.
tile_dark = material('Darker floor tile', (0.035, 0.045, 0.06), 0.3, 0.4,
                     rim=(0.25, 0.55, 0.9), rim_strength=0.4)
for row in range(GRID_ROWS):
    for col in range(GRID_COLS):
        cx, cy = cell_centre(col, row)
        block('Floor tile', (cx, cy, -0.05), (CELL_W - 0.04, CELL_D - 0.04, 0.1),
              tile if (col + row) % 2 == 0 else tile_dark, 0.02)
label('ARLQ / STAGE 1-9 / HEROIC RESIN', (0, CELL_D / 2 + 0.5, 0.0), 0.2)
# Warm key, cool fill, strong back rim lights for glossy edges.
for name, pos, power, size, color in [
        ('Key', (-4, -6, 8), 1000, 5, (1.0, 0.93, 0.85)),
        ('Fill', (6, -3, 4), 250, 6, (0.6, 0.75, 1.0)),
        ('Rim left', (-7, 6, 4), 1300, 3, (0.55, 0.8, 1.0)),
        ('Rim right', (7, 6, 4), 1300, 3, (1.0, 0.7, 0.9))]:
    bpy.ops.object.light_add(type='AREA', location=pos)
    light = bpy.context.object
    light.name = name
    light.data.energy = power
    light.data.size = size
    light.data.color = color
    light.data.shape = 'DISK'
    light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat('-Z', 'Y').to_euler()
bpy.ops.object.camera_add()
camera = bpy.context.object
angle = math.radians(60)
# Frame the whole grid, with room above the back row for tall characters
# and the title.
grid_width = GRID_COLS * CELL_W + 0.6
target = Vector((0, -(GRID_ROWS - 1) * CELL_D / 2 + 0.6, 0))
camera.location = target + Vector((0, -15 * math.cos(angle), 15 * math.sin(angle)))
camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
camera.data.type = 'ORTHO'
camera.data.ortho_scale = grid_width
scene.camera = camera
set_preview_resolution(scene)
scene['sprite_centers'] = {char: list(pos) for char, pos in CENTERS.items()}
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path(GROUP)))
