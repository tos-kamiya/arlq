"""The Stage 6 bridgehead for the sprite GUI: a small fortified outpost.

Run with: blender --factory-startup --background --threads 4 --python dev-samples/3d-stage1/build-bridgehead.py

Use -- --honjin for the samurai camp, with --ruins for its wreckage.

It takes two cells side by side on the floor and is drawn with the stairs'
60-degree orthographic camera, turned toward screen right (YAW) and fitted
to the cells' width without its forecourt. The outpost is a low curtain of
grey stone blocks with battlements around a packed-earth yard, a gatehouse
in the front wall with a barred plank gate, and a round watchtower at the
back west corner flying a plain blue banner, with a brass watch glass on a
swivel post for spotting monsters. Alone in the yard stands an arcane
apparatus, a cyan crystal floating in brass rings over a rune circle, the
touch of the capital's research; a campfire burns on the forecourt before
the gate, on the floor before the low earth mound the outpost is raised
on, which ends just before the gatehouse. Like the characters, it
is drawn simplified and exaggerated: big stones, merlons, gate and banner.

With `-- --ruins`, it builds instead what is left once the Stage 9
Juggernaut has broken through it, on the same mound, turned and fitted the
same way so it covers the same cells: walls broken down to jagged stumps
with few merlons left, the watchtower broken down to a stump, the gate's
lintel and a leaf thrown down, the banner and its pole fallen in the yard,
the crystal shattered dark over its toppled rings, the campfire gone out,
and loose blocks strewn about. Nothing in it glows, so it writes no light
layer.

Writes to OUT (BRIDGEHEAD_OUT in the environment, else
src/arlq/assets/bridgehead):
  bridgehead.png
  bridgehead-light.png  the light its fire, crystal, runes and lamplit slits
                        add to bridgehead.png (theirs and what they cast
                        around them), for the game to keep bright out of view
  bridgehead.json  {"cells": 2, "left": LEFT, "right": RIGHT,
                    "under": UNDER, "overhang": OVERHANG}
  with --ruins, bridgehead-ruins.png and bridgehead-ruins.json (as above)
"""
from pathlib import Path
import json
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from light_layer import write_light_layer

ROOT = Path(__file__).resolve().parent
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
RUINS = '--ruins' in ARGS
VARIANT = next((v for v in ('dejiro', 'honjin') if '--' + v in ARGS), None)
if VARIANT == 'dejiro' and RUINS:
    raise ValueError('The dejiro preview only includes the intact outpost')
DEFAULT_OUT = ROOT / 'heroic' if VARIANT == 'dejiro' else ROOT.parents[1] / 'src' / 'arlq' / 'assets' / 'bridgehead'
OUT = Path(os.environ.get('BRIDGEHEAD_OUT', DEFAULT_OUT))
OUT.mkdir(parents=True, exist_ok=True)
NAME = 'bridgehead' + ('-' + VARIANT if VARIANT else '') + ('-ruins' if RUINS else '')
CELL_PIXELS = (300, 400)
UNIT_PIXELS = 300
CELL_W = CELL_PIXELS[0] / UNIT_PIXELS
CELLS = 2
ELEVATION = math.radians(60)
CELL_UP = CELL_PIXELS[1] / UNIT_PIXELS
YAW = math.radians(35)

# The outpost before it is fitted to the cells: its walls' half width, south
# and north faces, height and thickness, and the merlons along their tops.
HALF_W, SOUTH, NORTH = 0.52, 0.0, 0.90
MID = (SOUTH + NORTH) / 2
WALL_H, T = 0.42, 0.11
MERLON_W, MERLON_H, MERLON_STEP = 0.13, 0.11, 0.24
# The gatehouse: the gate's half width and height, and the gatehouse's.
GATE_HALF, GATE_H, GATEHOUSE_H, PIER = 0.20, 0.48, 0.68, 0.14
# The watchtower at the back west corner.
TOWER_X, TOWER_Y, TOWER_R, TOWER_H = -HALF_W + 0.06, NORTH - 0.06, 0.30, 1.15
MOUND = 0.08
# The mound's front edge, just before the gatehouse: it ends there so the
# outpost keeps to its two cells; the campfire burns on the floor before it.
MOUND_SOUTH = SOUTH - 0.10


def material(name, color, roughness=0.65, metallic=0.0, rim_strength=0.0,
             emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    if emission:
        bsdf.inputs['Emission Color'].default_value = (*emission, 1)
        bsdf.inputs['Emission Strength'].default_value = strength
    if rim_strength:
        weight = nodes.new('ShaderNodeLayerWeight')
        weight.inputs['Blend'].default_value = 0.3
        power = nodes.new('ShaderNodeMath')
        power.operation = 'POWER'
        power.inputs[1].default_value = 3.5
        glow = nodes.new('ShaderNodeEmission')
        glow.inputs['Color'].default_value = (1, 1, 1, 1)
        glow.inputs['Strength'].default_value = rim_strength
        add = nodes.new('ShaderNodeAddShader')
        mix = nodes.new('ShaderNodeMixShader')
        links.new(weight.outputs['Facing'], power.inputs[0])
        links.new(power.outputs[0], mix.inputs['Fac'])
        links.new(bsdf.outputs[0], add.inputs[0])
        links.new(glow.outputs[0], add.inputs[1])
        links.new(bsdf.outputs[0], mix.inputs[1])
        links.new(add.outputs[0], mix.inputs[2])
        links.new(mix.outputs[0], nodes['Material Output'].inputs['Surface'])
    return mat


def stone(name, across, around=None):
    """Grey stone blocks in running bond with dark mortar, laid on the wall
    plane spanned by the part's own `across` axis ('X' or 'Y') and its
    vertical; or, with `around` (circumference, height), wrapped round a
    cylinder by its UV map."""
    mat = material(name, (0.40, 0.40, 0.42), roughness=0.9, rim_strength=0.15)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coords = nodes.new('ShaderNodeTexCoord')
    split = nodes.new('ShaderNodeSeparateXYZ')
    plane = nodes.new('ShaderNodeCombineXYZ')
    texture = nodes.new('ShaderNodeTexBrick')
    texture.offset = 0.5
    texture.inputs['Color1'].default_value = (0.42, 0.42, 0.44, 1)
    texture.inputs['Color2'].default_value = (0.30, 0.30, 0.33, 1)
    texture.inputs['Mortar'].default_value = (0.12, 0.12, 0.14, 1)
    texture.inputs['Scale'].default_value = 1.0
    texture.inputs['Mortar Size'].default_value = 0.012
    texture.inputs['Brick Width'].default_value = 0.30
    texture.inputs['Row Height'].default_value = 0.14
    texture.inputs['Bias'].default_value = 0.0
    if around:
        links.new(coords.outputs['UV'], split.inputs[0])
        sx, sz = nodes.new('ShaderNodeMath'), nodes.new('ShaderNodeMath')
        sx.operation = sz.operation = 'MULTIPLY'
        sx.inputs[1].default_value = around[0]
        sz.inputs[1].default_value = around[1] * 2  # the sides take half the UV map
        links.new(split.outputs['X'], sx.inputs[0])
        links.new(split.outputs['Y'], sz.inputs[0])
        links.new(sx.outputs[0], plane.inputs['X'])
        links.new(sz.outputs[0], plane.inputs['Y'])
    else:
        links.new(coords.outputs['Object'], split.inputs[0])
        links.new(split.outputs[across], plane.inputs['X'])
        links.new(split.outputs['Z'], plane.inputs['Y'])
    links.new(plane.outputs[0], texture.inputs['Vector'])
    links.new(texture.outputs['Color'], nodes['Principled BSDF'].inputs['Base Color'])
    return mat


def finish(obj, name, mat, bevel=0.0):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new('Soft edges', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
    return obj


def box(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.008, rotation=(0, 0, 0), placed=False):
    """A box; with `placed`, its origin is the world's, so stone laid by
    the object's coordinates lines up across boxes cut from one wall."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2,
                                                      (z0 + z1) / 2), rotation=rotation)
    obj = bpy.context.object
    obj.scale = (x1 - x0, y1 - y0, z1 - z0)
    bpy.ops.object.transform_apply(location=placed, rotation=placed, scale=True)
    return finish(obj, name, mat, bevel)


def mesh(name, vertices, faces, mat):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return finish(obj, name, mat)


def cylinder(name, x, y, z0, z1, radius, mat, vertices=24, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=z1 - z0,
                                        location=(x, y, (z0 + z1) / 2))
    return finish(bpy.context.object, name, mat, bevel)


def merlons(name, a0, a1, at, z, mat):
    """Merlons along a wall top from `a0` to `a1`, one at each end; `at(a0,
    a1)` gives the box's x0, x1, y0, y1 for a merlon spanning a0 to a1."""
    count = max(1, round((a1 - a0 - MERLON_W) / MERLON_STEP))
    step = (a1 - a0 - MERLON_W) / count
    for k in range(count + 1):
        b0 = a0 + k * step
        box(name, *at(b0, b0 + MERLON_W), z, z + MERLON_H, mat, 0.01)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 128
scene.cycles.use_denoising = False
scene.cycles.sample_clamp_indirect = 2.0
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'Medium High Contrast'
scene.render.film_transparent = True
world = bpy.data.worlds.new('Night studio')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.06, 0.08, 1)
scene.world = world

stone_x = stone('Stone (front and back)', 'X')
stone_y = stone('Stone (sides)', 'Y')
stone_tower = stone('Stone (tower)', None, (2 * math.pi * TOWER_R, TOWER_H))
cap = material('Coping stone', (0.48, 0.47, 0.46), roughness=0.85, rim_strength=0.12)
earth = material('Packed earth', (0.20, 0.14, 0.09), roughness=0.95)
yard = material('Trodden yard', (0.26, 0.20, 0.14), roughness=0.95)
wood = material('Weathered oak', (0.22, 0.11, 0.05), roughness=0.75, rim_strength=0.1)
timber = material('Dark timber', (0.12, 0.06, 0.03), roughness=0.8, rim_strength=0.1)
dark_iron = material('Black iron fittings', (0.03, 0.03, 0.035), roughness=0.4, metallic=0.9)
banner_cloth = material('Banner cloth', (0.08, 0.22, 0.60), roughness=0.7, rim_strength=0.2)
gold = material('Brass finial', (0.80, 0.60, 0.18), roughness=0.4, metallic=0.6)
glow = material('Firelight', (0.9, 0.5, 0.15), emission=(1.0, 0.45, 0.10), strength=3.0)
slit_glow = material('Lamplit slit', (0.8, 0.45, 0.18), emission=(1.0, 0.50, 0.16),
                     strength=1.2)


# The ruins (--ruins). Their walls are cut into short lengths along each
# wall, each length broken off at its own height: RUIN_HEIGHTS gives, for
# each wall, the fraction of WALL_H each length keeps, from its west or
# south end; a low one is a breach. MERLONS_LEFT keeps a merlon on the
# lengths still at full height.
RUIN_HEIGHTS = {'Front wall W': (1.0, 0.75, 0.55),
                'Front wall E': (0.35, 0.15, 0.6),
                'Back wall': (1.0, 1.0, 0.8, 0.5, 0.3, 0.7, 1.0),
                'West wall': (1.0, 0.85, 0.6, 0.9),
                'East wall': (0.9, 0.45, 0.12, 0.2, 0.7)}
RUIN_TOWER_H = 0.24
RUIN_TOWER_SHARD = (150, 70, 0.42)
RUIN_SEED = 8
# Soot: this share of the stone pieces is blackened in patches, by up to
# SOOT_DARK of its colour.
SOOT_SHARE, SOOT_DARK = 0.35, 0.6


def add_soot(mat):
    """Blacken some pieces of the material in patches: a noise mask, on
    the pieces whose random number falls under SOOT_SHARE."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    colour = bsdf.inputs['Base Color'].links[0].from_socket if bsdf.inputs[
        'Base Color'].links else None
    info = nodes.new('ShaderNodeObjectInfo')
    chosen = nodes.new('ShaderNodeMath')
    chosen.operation = 'LESS_THAN'
    chosen.inputs[1].default_value = SOOT_SHARE
    links.new(info.outputs['Random'], chosen.inputs[0])
    coords = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 9.0
    noise.inputs['Detail'].default_value = 4.0
    links.new(coords.outputs['Object'], noise.inputs['Vector'])
    patches = nodes.new('ShaderNodeMapRange')
    patches.inputs['From Min'].default_value = 0.40
    patches.inputs['From Max'].default_value = 0.62
    links.new(noise.outputs['Fac'], patches.inputs['Value'])
    amount = nodes.new('ShaderNodeMath')
    amount.operation = 'MULTIPLY'
    links.new(patches.outputs['Result'], amount.inputs[0])
    links.new(chosen.outputs[0], amount.inputs[1])
    strength = nodes.new('ShaderNodeMath')
    strength.operation = 'MULTIPLY'
    strength.inputs[1].default_value = SOOT_DARK
    links.new(amount.outputs[0], strength.inputs[0])
    mix = nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.inputs['B'].default_value = (0.02, 0.018, 0.016, 1)
    if colour:
        links.new(colour, mix.inputs['A'])
    else:
        mix.inputs['A'].default_value = bsdf.inputs['Base Color'].default_value
    links.new(strength.outputs[0], mix.inputs['Factor'])
    links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])


def build_ruins():
    rng = random.Random(RUIN_SEED)
    charcoal = material('Charred wood', (0.035, 0.03, 0.028), roughness=0.9)
    ash = material('Ash', (0.30, 0.29, 0.28), roughness=1.0)
    dead_crystal = material('Dead crystal', (0.07, 0.08, 0.09), roughness=0.3,
                            rim_strength=0.08)
    hollow = material('Rubble-filled hollow', (0.11, 0.09, 0.08), roughness=1.0)
    loose = [stone_x, stone_y, cap]
    for mat in (stone_x, stone_y, stone_tower, cap):
        add_soot(mat)

    def in_tower(x0, x1, y0, y1):
        """Whether a wall length reaches into the tower's round."""
        nx = min(max(TOWER_X, x0), x1)
        ny = min(max(TOWER_Y, y0), y1)
        return math.hypot(nx - TOWER_X, ny - TOWER_Y) < TOWER_R + 0.02

    def rubble(cx, cy, count, spread, size=(0.05, 0.10)):
        """Loose blocks round (cx, cy), lying turned and tilted."""
        for _ in range(count):
            a, r = rng.uniform(0, 2 * math.pi), spread * math.sqrt(rng.random())
            w = rng.uniform(*size)
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            h = w * rng.uniform(0.6, 0.9)
            box('Fallen block', x - w / 2, x + w / 2, y - w * 0.35, y + w * 0.35,
                -h * 0.15, h * 0.85, rng.choice(loose), 0.008,
                rotation=(rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4),
                          rng.uniform(0, math.pi)), placed=True)

    box('Yard', -HALF_W + T, HALF_W - T, SOUTH + T, NORTH - T, 0, 0.015, yard, 0)

    # The curtain walls in broken lengths, each with a ragged top: a few
    # blocks of the next course standing on it, stepping down.
    walls = [('Front wall W', -HALF_W, -GATE_HALF - PIER, SOUTH, SOUTH + T, stone_x, 'X'),
             ('Front wall E', GATE_HALF + PIER, HALF_W, SOUTH, SOUTH + T, stone_x, 'X'),
             ('Back wall', -HALF_W, HALF_W, NORTH - T, NORTH, stone_x, 'X'),
             ('West wall', -HALF_W, -HALF_W + T, SOUTH + T, NORTH - T, stone_y, 'Y'),
             ('East wall', HALF_W - T, HALF_W, SOUTH + T, NORTH - T, stone_y, 'Y')]
    for name, x0, x1, y0, y1, mat, axis in walls:
        heights = RUIN_HEIGHTS[name]
        a0, a1 = (x0, x1) if axis == 'X' else (y0, y1)
        step = (a1 - a0) / len(heights)
        for k, keep in enumerate(heights):
            b0, b1 = a0 + k * step, a0 + (k + 1) * step
            top = WALL_H * keep
            at = (lambda c0, c1: (c0, c1, y0, y1)) if axis == 'X' else (
                lambda c0, c1: (x0, x1, c0, c1))
            if in_tower(*at(b0, b1)):
                # The tower's fall brought down the walls joining it: only
                # a low course is left, under the heap.
                box(name, *at(b0, b1), 0, min(0.06, RUIN_TOWER_H - 0.04), mat, 0.006,
                    placed=True)
                continue
            box(name, *at(b0, b1), 0, top, mat, 0.006, placed=True)
            if keep >= 1.0:
                box(name + ' coping', *at(b0 - 0.01, b1 + 0.01), top, top + 0.03, cap, 0.006,
                    placed=True)
                if rng.random() < 0.6:
                    m = (b0 + b1) / 2 + rng.uniform(-0.03, 0.03)
                    box(name + ' merlon', *at(m - MERLON_W / 2, m + MERLON_W / 2),
                        top + 0.03, top + 0.03 + MERLON_H, mat, 0.01, placed=True)
            else:
                # A ragged edge: a block or two of the broken course.
                for _ in range(rng.randint(1, 2)):
                    w = rng.uniform(0.05, 0.09)
                    m = rng.uniform(b0 + w / 2, b1 - w / 2)
                    box(name + ' broken course', *at(m - w / 2, m + w / 2), top,
                        top + rng.uniform(0.03, 0.07), mat, 0.006, placed=True)
            if keep < 0.6:
                # What fell from it lies on both sides.
                cx, cy = ((b0 + b1) / 2, (y0 + y1) / 2) if axis == 'X' else (
                    (x0 + x1) / 2, (b0 + b1) / 2)
                rubble(cx, cy, 4, 0.16)

    # The gatehouse: its piers broken unevenly, its lintel thrown down in
    # front, one leaf of the gate flat on the ground and the other askew.
    GY0, GY1 = SOUTH - 0.06, SOUTH + T + 0.06
    for (x0, x1), h in (((-GATE_HALF - PIER, -GATE_HALF), 0.50),
                        ((GATE_HALF, GATE_HALF + PIER), 0.26)):
        box('Gate pier', x0, x1, GY0, GY1, 0, h, stone_x, 0.008, placed=True)
        box('Gate pier broken course', x0 + 0.02, x0 + 0.08, GY0 + 0.02, GY1 - 0.03, h,
            h + 0.05, stone_x, 0.006, placed=True)
    box('Gate lintel', -GATE_HALF - 0.05, GATE_HALF - 0.05, SOUTH - 0.30, SOUTH - 0.17, 0,
        0.10, stone_x, 0.008, rotation=(0.05, 0.12, 0.35), placed=True)
    box('Gate leaf', -GATE_HALF, -0.01, SOUTH - 0.10 - GATE_H, SOUTH - 0.10, 0, 0.04, wood,
        0.005, rotation=(0, 0.06, -0.2), placed=True)
    box('Gate leaf', 0.02, GATE_HALF, SOUTH + 0.02, SOUTH + 0.06, 0, GATE_H * 0.8, wood, 0.005,
        rotation=(0.35, -0.25, 0.15), placed=True)
    box('Gate bar', -0.25, 0.10, SOUTH - 0.46, SOUTH - 0.42, 0, 0.04, timber, 0.006,
        rotation=(0, 0, 0.5), placed=True)
    rubble(0.10, SOUTH - 0.05, 5, 0.18)

    # The watchtower broken down to a low stump at RUIN_TOWER_H, a hollow
    # half filled with fallen stone; only on its back, north-west side does
    # a shard of its wall still stand, stepping down to either side
    # (RUIN_TOWER_SHARD: the shard's middle, in degrees from east, its
    # half width and its height above the stump). Its upper courses lie in
    # a heap at its foot, spilling over the curtain into the yard.
    cylinder('Watchtower', TOWER_X, TOWER_Y, 0, RUIN_TOWER_H, TOWER_R, stone_tower, 32)
    cylinder('Tower hollow', TOWER_X, TOWER_Y, RUIN_TOWER_H, RUIN_TOWER_H + 0.004,
             TOWER_R - 0.06, hollow, 32)
    middle, half, rise = RUIN_TOWER_SHARD
    segments = 20
    for k in range(segments):
        a = 2 * math.pi * k / segments
        off = abs((math.degrees(a) - middle + 180) % 360 - 180)
        if off < half:
            h = rise * (1 - (off / half) ** 1.5) + rng.uniform(-0.03, 0.03)
        else:
            h = rng.uniform(0.0, 0.05) if rng.random() < 0.6 else 0.0
        if h <= 0.01:
            continue
        # Each segment a stack of courses, its top block set back a little.
        course = 0.09
        z = RUIN_TOWER_H
        while z < RUIN_TOWER_H + h - 0.01:
            top = min(z + course, RUIN_TOWER_H + h)
            r = TOWER_R - 0.03
            box('Tower wall shard', -0.03, 0.03, -0.062, 0.062, z, top, stone_x, 0.005,
                rotation=(0, 0, a + rng.uniform(-0.04, 0.04)))
            obj = bpy.context.object
            obj.location = (TOWER_X + r * math.cos(a), TOWER_Y + r * math.sin(a), (z + top) / 2)
            z = top
    for _ in range(4):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(0, TOWER_R - 0.12)
        w = rng.uniform(0.06, 0.10)
        x, y = TOWER_X + r * math.cos(a), TOWER_Y + r * math.sin(a)
        box('Fallen block', x - w / 2, x + w / 2, y - w * 0.35, y + w * 0.35,
            RUIN_TOWER_H - 0.02, RUIN_TOWER_H + w * 0.6, rng.choice(loose), 0.008,
            rotation=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, math.pi)),
            placed=True)
    # The heap: blocks piled in layers, the lower ones larger, round the
    # tower's front and east, and a spill into the yard.
    for layer, (count, spread, size) in enumerate(((14, 0.30, (0.08, 0.14)),
                                                   (9, 0.22, (0.07, 0.11)),
                                                   (5, 0.14, (0.06, 0.09)))):
        for _ in range(count):
            a = math.radians(rng.uniform(-120, 30))
            r = TOWER_R + spread * math.sqrt(rng.random()) - 0.04
            w = rng.uniform(*size)
            x, y = TOWER_X + r * math.cos(a), TOWER_Y + r * math.sin(a)
            z = layer * 0.06
            box('Fallen block', x - w / 2, x + w / 2, y - w * 0.4, y + w * 0.4, z,
                z + w * 0.75, rng.choice(loose), 0.008,
                rotation=(rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5),
                          rng.uniform(0, math.pi)), placed=True)
    rubble(TOWER_X + 0.40, TOWER_Y - 0.30, 6, 0.18, (0.06, 0.11))
    # Corbel stones, fallen outside to the west and south.
    for dx, dy in ((-0.38, -0.25), (-0.30, -0.42), (-0.12, -0.50)):
        box('Fallen corbel', TOWER_X + dx - 0.07, TOWER_X + dx + 0.07, TOWER_Y + dy - 0.04,
            TOWER_Y + dy + 0.04, 0, 0.07, cap, 0.008, rotation=(0.1, -0.2, rng.uniform(0, 3)),
            placed=True)

    # The banner's pole fallen across the yard from the tower, the cloth
    # torn and lying slack on the ground at its end.
    base = Vector((TOWER_X + 0.20, TOWER_Y - 0.12, 0.03))
    tip = Vector((0.30, SOUTH + 0.30, 0.03))
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.018,
                                        depth=(tip - base).length, location=(base + tip) / 2)
    pole = bpy.context.object
    pole.rotation_euler = (tip - base).to_track_quat('Z', 'Y').to_euler()
    finish(pole, 'Flagpole', timber)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.035, location=tip + (tip - base).normalized()
                                         * 0.03)
    finish(bpy.context.object, 'Pole finial', gold)
    nu, nv = 9, 4
    along = (tip - base).normalized()
    across = Vector((-along.y, along.x, 0))
    ragged = [rng.uniform(0.55, 1.0) for _ in range(nv + 1)]
    vertices = []
    for u in range(nu + 1):
        for v in range(nv + 1):
            t = u / nu * 0.36 * ragged[v]
            p = tip - along * (0.06 + 0.30 * u / nu) + across * (v / nv * 0.22 + 0.02) \
                + along * 0 * t
            p.z = 0.02 + 0.015 * math.sin(u * 1.7 + v)
            vertices.append(tuple(p))
    faces = [(u * (nv + 1) + v, u * (nv + 1) + v + 1, (u + 1) * (nv + 1) + v + 1,
              (u + 1) * (nv + 1) + v) for u in range(nu) for v in range(nv)
             if not (u > nu * ragged[v] - 1)]
    flag = mesh('Banner', vertices, faces, banner_cloth)
    flag.modifiers.new('Cloth thickness', 'SOLIDIFY').thickness = 0.01

    broken_crystal(rng, dead_crystal, 0.06, 0.57)

    # Outside, the campfire gone out: its stones, charred logs and ash.
    FX, FY = GATE_HALF - 0.06, SOUTH - 0.22
    for k in range(7):
        if k == 2:
            continue
        a = 2 * math.pi * k / 7
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.040,
                                             location=(FX + 0.105 * math.cos(a),
                                                       FY + 0.105 * math.sin(a), 0.03))
        obj = bpy.context.object
        obj.scale = (1, 1, 0.7)
        finish(obj, 'Hearth stone', cap)
    cylinder('Ash', FX, FY, 0, 0.012, 0.075, ash, 16)
    for a in (0.3, 1.9, 3.6):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.016, depth=0.15,
                                            location=(FX, FY, 0.025),
                                            rotation=(math.radians(84), 0, a))
        finish(bpy.context.object, 'Firewood', charcoal)
    rubble(0.0, 0.45, 4, 0.30, (0.04, 0.07))
    return ()


def broken_crystal(rng, dead_crystal, FX, FY):
    # The apparatus: its pedestal cracked and leaning, the crystal broken
    # into dark shards, the rings toppled, the rune circle gone.
    cylinder('Pedestal', FX, FY, 0, 0.10, 0.065, stone_tower, 16, 0.006)
    obj = bpy.context.object
    obj.rotation_euler = (0.12, -0.08, 0)
    for k in range(5):
        a = 2 * math.pi * k / 5 + 0.4
        r = rng.uniform(0.05, 0.16)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=4, ring_count=2,
                                             radius=rng.uniform(0.03, 0.05),
                                             location=(FX + r * math.cos(a),
                                                       FY + r * math.sin(a), 0.03))
        shard = bpy.context.object
        shard.scale = (0.7, 0.7, 1.6)
        shard.rotation_euler = (rng.uniform(1.0, 1.4), 0, rng.uniform(0, 2 * math.pi))
        finish(shard, 'Crystal shard', dead_crystal)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.008,
                                     major_segments=32, minor_segments=6,
                                     location=(FX - 0.05, FY - 0.04, 0.02),
                                     rotation=(0.08, 0.05, 0))
    finish(bpy.context.object, 'Armillary ring', gold)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.008,
                                     major_segments=32, minor_segments=6,
                                     location=(FX + 0.10, FY + 0.02, 0.10),
                                     rotation=(math.radians(55), 0.2, 1.2))
    finish(bpy.context.object, 'Armillary ring', gold)
    box('Pedestal cap', FX + 0.08, FX + 0.22, FY - 0.20, FY - 0.08, 0, 0.03, cap, 0.006,
        rotation=(0.2, 0.1, 0.7), placed=True)


def build_honjin_ruins():
    rng = random.Random(RUIN_SEED)
    navy = material('Scorched linen', (0.025, 0.045, 0.09))
    ivory = material('Stained linen', (0.45, 0.38, 0.29))
    red = material('Torn standard', (0.38, 0.035, 0.012))
    burnt = material('Burnt wood', (0.055, 0.035, 0.023))
    dead = material('Dead crystal', (0.07, 0.08, 0.09), roughness=0.3)
    box('Yard', -0.52, 0.52, 0, 0.90, 0, 0.012, yard)
    # The awning has buckled between the remaining rear posts.
    for i in range(7):
        x = -0.53 + 0.15 * i
        z = 0.04 + 0.024 * (i - 3)**2
        box('Collapsed awning', x, x + 0.15, 0.61, 0.96, z, z + 0.023,
            navy if i % 2 == 0 else ivory, rotation=(0.18, (3-i)*0.28, 0))
    for side in (-1, 1):
        x = side * 0.49
        for y, h in ((0, 0.11), (0.33, 0.08), (0.64, 0.24), (0.91, 0.34)):
            post = cylinder('Snapped pole', x, y, 0, h, 0.018, burnt)
            post.rotation_euler.y = side * 0.26
        for i in range(3):
            y = 0.31 * i
            box('Fallen curtain', x-0.11, x+0.11, y, y+0.30, 0.04, 0.06, navy,
                rotation=(0, -side * (0.22 + i*0.12), 0.12))
        box('Broken seat', x-0.25*side-0.09, x-0.25*side+0.09, 0.11, 0.23,
            0.05, 0.07, red, rotation=(0.48, 0, side*0.62))
    for i in range(16):
        x, y = rng.uniform(-0.4, 0.4), rng.uniform(-0.05, 0.7)
        box('Splinter', x-0.09, x+0.09, y-0.016, y+0.016, 0.02, 0.05,
            burnt if i%2 else wood, rotation=(0, 0.15, rng.uniform(0, math.pi)))
    box('Toppled standard', -0.43, 0.41, 0.58, 0.61, 0.12, 0.15, timber,
        rotation=(0, 0.16, -0.29))
    box('Torn banner', -0.44, -0.08, 0.51, 0.68, 0.14, 0.16, red,
        rotation=(0.35, 0.18, -0.29))
    broken_crystal(rng, dead, 0, 0.42)
    cylinder('Ash', 0.14, -0.23, 0, 0.012, 0.09, burnt, 16)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.09, minor_radius=0.011,
                                     location=(0.18, -0.24, 0.03), rotation=(0.2, 0, 0))
    finish(bpy.context.object, 'Brazier', dark_iron)
    return ()


def build_samurai_outpost(camp):
    """Two preview variants sharing the original courtyard and camera."""
    plaster = material('Ivory plaster', (0.87, 0.82, 0.67))
    tiles = material('Indigo tiles', (0.055, 0.095, 0.16), roughness=0.45)
    ridge = material('Glazed ridge', (0.14, 0.21, 0.30))
    navy = material('Dyed linen', (0.018, 0.055, 0.17))
    red = material('Vermilion', (0.69, 0.045, 0.018))
    box('Yard', -0.52, 0.52, 0, 0.90, 0, 0.012, yard)

    def beam(a, b, radius, mat, name='Rail'):
        a, b = Vector(a), Vector(b)
        rotation = (b - a).to_track_quat('Z', 'Y')
        ring = [rotation @ Vector((radius * math.cos(i * math.pi / 4),
                                   radius * math.sin(i * math.pi / 4), 0)) for i in range(8)]
        faces = [(i, (i+1)%8, (i+1)%8+8, i+8) for i in range(8)]
        mesh(name, [p + offset for p in (a, b) for offset in ring],
             faces + [tuple(reversed(range(8))), tuple(range(8, 16))], mat)

    def roof(x, y, z, w, d, height):
        before = set(scene.objects)
        # Hipped roof with flared corners and curved rows of barrel tiles.
        def point(u, v, t):
            return (x + w*u*(1-0.65*t), y + d*v*(1-t),
                    z + height*(0.35*t + 0.65*t*t) + 0.045*(u*v)**4*(1-t))
        for side in (-1, 1):
            for end in (False, True):
                def row(u):
                    return [point(side, u, t) if end else point(u, side, t)
                            for t in (0, 0.33, 0.67, 1)]
                prev = row(-1)
                for i in range(1, 13):
                    cur = row(i/6-1)
                    faces = [(j, j+4, j+5, j+1) for j in range(3)]
                    if end:
                        faces[-1] = (2, 6, 3)
                    mesh('Tile panel', prev + cur, faces, tiles)
                    beam(prev[0], cur[0], 0.014, ridge)
                    for j in range(3):
                        beam(cur[j], cur[j+1], 0.012 if i == 12 else 0.005, ridge)
                    prev = cur
        beam(point(-1, 0, 1), point(1, 0, 1), 0.021, ridge)
        for sign in (-1, 1):
            a = point(sign, 0, 1)
            beam(a, (a[0]+sign*0.035, y, a[2]+0.043), 0.015, gold)

        # Keep the projecting eaves level with the rest of the gate.
        for obj in set(scene.objects) - before:
            obj['on_mound'] = True

    def crest(x, y, z, size):
        for dx, dz in ((0, 0.82), (-0.54, -0.32), (0.54, -0.32)):
            cx, cz = x + dx*size, z + dz*size
            r = size*0.34
            box('Diamond crest', cx-r, cx+r, y-0.006, y, cz-r, cz+r, plaster, 0,
                rotation=(0, math.pi/4, 0))

    def banner(x, y, h, mat):
        cylinder('Standard', x, y, 0, h+0.045, 0.012, timber)
        cylinder('Finial', x, y, h+0.045, h+0.08, 0.019, gold)
        beam((x-0.03, y, h), (x+0.24, y, h), 0.009, timber)
        box('Nobori', x+0.014, x+0.22, y-0.01, y, h-0.56, h, mat, 0.003)
        crest(x+0.117, y-0.011, h-0.18, 0.079)
        for dz in (0.48, 0.52):
            box('Hem', x+0.014, x+0.22, y-0.014, y, h-dz, h-dz+0.016, plaster, 0)

    if camp:
        # A striped command awning above the rear of the enclosure.
        for i in range(7):
            x = -0.53 + i*0.15
            box('Awning', x, x+0.15, 0.63, 0.98, 0.52, 0.545, navy if i%2 == 0 else plaster,
                rotation=(0.24, 0, 0))
            box('Valance', x, x+0.15, 0.62, 0.64, 0.38, 0.50, navy if i%2 == 0 else plaster)
        for side in (-1, 1):
            x = side*0.49
            for y in (0, 0.32, 0.64, 0.92):
                cylinder('Curtain pole', x, y, 0, 0.60 if y > 0.6 else 0.40, 0.018, timber)
            for i in range(3):
                y = 0.31*i
                box('Camp curtain', x-0.01, x+0.01, y, y+0.31, 0.04, 0.34, navy)
                for z in (0.07, 0.30):
                    box('Border', x-0.015, x+0.015, y, y+0.31, z, z+0.022, plaster)
            cx = side*0.35
            box('Front curtain', cx-0.15, cx+0.15, -0.01, 0.01, 0.04, 0.34, navy)
            crest(cx, -0.012, 0.18, 0.10)
            cylinder('Gate post', side*0.2, 0, 0, 0.39, 0.018, timber)
            for y in (0.25, 0.49):
                for tilt in (-0.65, 0.65):
                    box('Stool legs', cx-0.08, cx+0.08, y-0.012, y+0.012, 0, 0.14, wood,
                        rotation=(tilt, 0, 0))
                box('Stool seat', cx-0.09, cx+0.09, y-0.06, y+0.06, 0.13, 0.15, red)
        banner(-0.48, 0.56, 1.19, red)
        banner(0.28, 0.58, 1.12, red)
    else:
        # Battered stone plinths, plaster and dark tile coping.
        for x0, x1, y0, y1, mat in (
                (-0.56, -0.40, 0, 0.91, stone_y), (0.40, 0.56, 0, 0.91, stone_y),
                (-0.42, 0.42, 0.76, 0.92, stone_x), (-0.42, -0.21, 0, 0.16, stone_x),
                (0.21, 0.42, 0, 0.16, stone_x)):
            verts = [(x, y, z) for z, r in ((0, 0), (0.24, 0.035))
                     for x, y in ((x0+r,y0+r),(x1-r,y0+r),(x1-r,y1-r),(x0+r,y1-r))]
            mesh('Stone slope', verts, [(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)], mat)
            box('Plaster', x0+0.03, x1-0.03, y0+0.03, y1-0.03, 0.23, 0.40, plaster)
            box('Coping', x0, x1, y0, y1, 0.40, 0.44, tiles)
        for z, r in ((0, 0.21), (0.66, 0.16)):
            x, y = -0.42, 0.76
            box('Turret', x-r, x+r, y-r, y+r, z, z+0.50, plaster)
            for side in (-1, 1):
                for dy in (-r, r):
                    cylinder('Corner post', x+side*r, y+dy, z, z+0.50, 0.017, timber, 8)
            for dx in (-0.07, 0, 0.07):
                box('Window', x+dx-0.018, x+dx+0.018, y-r-0.006, y-r, z+0.23, z+0.36, slit_glow, 0)
                box('Window', x-r-0.006, x-r, y+dx-0.018, y+dx+0.018, z+0.23, z+0.36, timber, 0)
            roof(x, y, z+0.50, r+0.105, r+0.08, 0.20)
        for side in (-1, 1):
            x = side*0.22
            box('Gate post', x-0.035, x+0.035, -0.08, 0.08, 0, 0.46, red)
            for i in range(4):
                x = side*(0.025+i*0.05)
                box('Gate', x-0.024, x+0.024, -0.02, 0.03, 0, 0.40, wood, 0.002)
        for z in (0.08, 0.29):
            box('Gate band', -0.20, 0.20, -0.04, -0.02, z, z+0.025, dark_iron)
        box('Lintel', -0.30, 0.30, -0.07, 0.07, 0.39, 0.46, red)
        roof(0, 0, 0.46, 0.34, 0.16, 0.14)
        banner(0.28, 0.73, 1.05, navy)

    # A tripod brazier outside the entrance.
    x, y = 0.14, -0.23
    for i in range(6):
        a = math.pi*i/3
        dx, dy = math.cos(a), math.sin(a)
        if i%2 == 0:
            beam((x+dx*0.10, y+dy*0.10, 0), (x, y, 0.21), 0.013, timber)
        beam((x, y, 0.16), (x+dx*0.09, y+dy*0.09, 0.27), 0.01, dark_iron)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.09, minor_radius=0.011, location=(x,y,0.27))
    finish(bpy.context.object, 'Brazier', dark_iron)
    crystal = build_crystal(0, 0.42) if camp else build_crystal()
    return crystal, build_fire(x, y, 0.18)


def build_outpost():
    """The outpost whole; returns its point lights."""
    if VARIANT:
        return build_samurai_outpost(VARIANT == 'honjin')
    # The yard inside the walls.
    box('Yard', -HALF_W + T, HALF_W - T, SOUTH + T, NORTH - T, 0, 0.015, yard, 0)

    # The curtain walls with coping and merlons; the front wall is split by the
    # gatehouse.
    wall_top = WALL_H
    segments = [('Front wall', -HALF_W, -GATE_HALF - PIER, SOUTH, SOUTH + T, stone_x, 'X'),
                ('Front wall', GATE_HALF + PIER, HALF_W, SOUTH, SOUTH + T, stone_x, 'X'),
                ('Back wall', -HALF_W, HALF_W, NORTH - T, NORTH, stone_x, 'X'),
                ('West wall', -HALF_W, -HALF_W + T, SOUTH, NORTH, stone_y, 'Y'),
                ('East wall', HALF_W - T, HALF_W, SOUTH, NORTH, stone_y, 'Y')]
    for name, x0, x1, y0, y1, mat, axis in segments:
        box(name, x0, x1, y0, y1, 0, wall_top, mat, 0.006)
        box(name + ' coping', x0 - 0.015, x1 + 0.015, y0 - 0.015, y1 + 0.015, wall_top,
            wall_top + 0.03, cap, 0.006)
        if axis == 'X':
            merlons(name + ' merlon', x0, x1, lambda a, b, y0=y0, y1=y1: (a, b, y0, y1),
                    wall_top + 0.03, mat)
        else:
            merlons(name + ' merlon', y0 + T, y1 - T,
                    lambda a, b, x0=x0, x1=x1: (x0, x1, a, b), wall_top + 0.03, mat)

    # The gatehouse: two stout piers standing out from the wall and a lintel
    # block over the gate, crenellated; a barred double gate of planks.
    GY0, GY1 = SOUTH - 0.06, SOUTH + T + 0.06
    for x0, x1 in ((-GATE_HALF - PIER, -GATE_HALF), (GATE_HALF, GATE_HALF + PIER)):
        box('Gate pier', x0, x1, GY0, GY1, 0, GATEHOUSE_H, stone_x, 0.008)
    box('Gate lintel', -GATE_HALF, GATE_HALF, GY0, GY1, GATE_H, GATEHOUSE_H, stone_x, 0.008)
    box('Gatehouse coping', -GATE_HALF - PIER - 0.02, GATE_HALF + PIER + 0.02, GY0 - 0.02,
        GY1 + 0.02, GATEHOUSE_H, GATEHOUSE_H + 0.035, cap, 0.006)
    merlons('Gatehouse merlon', -GATE_HALF - PIER - 0.02, GATE_HALF + PIER + 0.02,
            lambda a, b: (a, b, GY0, GY0 + 0.10), GATEHOUSE_H + 0.035, stone_x)
    front = SOUTH + 0.02
    for x0, x1 in ((-GATE_HALF, -0.006), (0.006, GATE_HALF)):
        box('Gate leaf', x0, x1, front, front + 0.04, 0, GATE_H, wood, 0.005)
        for k in range(1, 3):
            px = x0 + k * (x1 - x0) / 3
            box('Gate plank gap', px - 0.004, px + 0.004, front - 0.004, front, 0.02,
                GATE_H - 0.02, dark_iron, 0)
    for z in (0.10, GATE_H - 0.12):
        box('Gate band', -GATE_HALF + 0.01, GATE_HALF - 0.01, front - 0.014, front, z,
            z + 0.035, dark_iron, 0.004)
    box('Gate bar', -GATE_HALF - 0.03, GATE_HALF + 0.03, front - 0.05, front - 0.014, 0.24,
        0.30, timber, 0.006)

    # The watchtower: a round stone tower at the back west corner, its top
    # corbelled out into a crenellated platform, with lamplit arrow slits.
    cylinder('Watchtower', TOWER_X, TOWER_Y, 0, TOWER_H, TOWER_R, stone_tower, 32)
    cylinder('Tower corbel', TOWER_X, TOWER_Y, TOWER_H - 0.10, TOWER_H, TOWER_R + 0.06, cap, 32,
             0.01)
    cylinder('Tower floor', TOWER_X, TOWER_Y, TOWER_H, TOWER_H + 0.01, TOWER_R, timber, 32)
    for k in range(8):
        a = 2 * math.pi * (k + 0.5) / 8
        r = TOWER_R + 0.01
        bpy.ops.mesh.primitive_cube_add(size=1, location=(TOWER_X + r * math.cos(a),
                                                          TOWER_Y + r * math.sin(a),
                                                          TOWER_H + MERLON_H * 0.7),
                                        rotation=(0, 0, a))
        obj = bpy.context.object
        obj.scale = (0.10, 0.14, MERLON_H * 1.4)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        finish(obj, 'Tower merlon', cap, 0.01)
    for a, z in ((math.radians(-120), 0.55), (math.radians(-170), 0.75)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(TOWER_X + TOWER_R * math.cos(a),
                                                          TOWER_Y + TOWER_R * math.sin(a), z),
                                        rotation=(0, 0, a))
        obj = bpy.context.object
        obj.scale = (0.03, 0.05, 0.18)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        finish(obj, 'Arrow slit', slit_glow)

    # A flagpole on the tower flying a plain blue banner, rippling; plain so it
    # reads as no real country's flag.
    POLE_TOP = TOWER_H + 0.62
    cylinder('Flagpole', TOWER_X, TOWER_Y, TOWER_H, POLE_TOP, 0.018, timber, 12)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.035, location=(TOWER_X, TOWER_Y, POLE_TOP))
    finish(bpy.context.object, 'Pole finial', gold)
    FLAG_L, FLAG_H, NU, NV = 0.42, 0.24, 12, 4


    def flag_point(u, v):
        t = u / NU
        return (TOWER_X + 0.02 + t * FLAG_L,
                TOWER_Y + 0.05 * math.sin(t * math.pi * 1.6) * t,
                POLE_TOP - 0.05 - v / NV * FLAG_H - 0.04 * t * t)


    vertices = [flag_point(u, v) for u in range(NU + 1) for v in range(NV + 1)]
    faces = [(u * (NV + 1) + v, u * (NV + 1) + v + 1, (u + 1) * (NV + 1) + v + 1,
              (u + 1) * (NV + 1) + v) for u in range(NU) for v in range(NV)]
    flag = mesh('Banner', vertices, faces, banner_cloth)
    solid = flag.modifiers.new('Cloth thickness', 'SOLIDIFY')
    solid.thickness = 0.012


    def aimed(direction):
        """Euler rotation turning a primitive's local Z toward `direction`."""
        return Vector(direction).to_track_quat('Z', 'Y').to_euler()


    # On the tower platform, at the parapet facing the approach: a watch glass
    # for spotting monsters, a stout brass spyglass on an iron swivel fork atop
    # an iron-banded timber post, held level and peering out between the
    # merlons, its objective shaded by a short hood.
    SX, SY, SZ = TOWER_X + 0.15, TOWER_Y - 0.15, TOWER_H + 0.01
    SCOPE_Z = SZ + 0.17
    cylinder('Watch post', SX, SY, SZ, SCOPE_Z - 0.04, 0.026, timber, 12, 0.004)
    for z in (SZ + 0.03, SCOPE_Z - 0.07):
        cylinder('Watch post band', SX, SY, z, z + 0.018, 0.030, dark_iron, 12)
    cylinder('Swivel', SX, SY, SCOPE_Z - 0.05, SCOPE_Z - 0.03, 0.040, dark_iron, 16, 0.003)
    heading = math.radians(-40)
    aim = Vector((math.cos(heading), math.sin(heading), -0.06)).normalized()
    side = Vector((-math.sin(heading), math.cos(heading), 0))
    for k in (-1, 1):
        box('Swivel fork', -0.008, 0.008, -0.012, 0.012, SCOPE_Z - 0.04, SCOPE_Z + 0.01,
            dark_iron, 0.002, rotation=(0, 0, heading))
        obj = bpy.context.object
        obj.location = (SX + k * 0.042 * side.x, SY + k * 0.042 * side.y, SCOPE_Z - 0.015)
    centre = Vector((SX, SY, SCOPE_Z))
    bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.024, radius2=0.034, depth=0.30,
                                    location=centre + aim * 0.04, rotation=aimed(aim))
    finish(bpy.context.object, 'Watch glass tube', gold, 0.004)
    for t, r, depth, mat in ((-0.11, 0.028, 0.03, dark_iron), (0.0, 0.034, 0.025, dark_iron),
                             (0.21, 0.042, 0.07, dark_iron)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=r, depth=depth,
                                            location=centre + aim * t, rotation=aimed(aim))
        finish(bpy.context.object, 'Watch glass band', mat, 0.003)

    crystal = build_crystal()
    # Outside, on the floor in front of the gate, a little to the east of its
    # middle: the campfire, ringed with stones.
    FX, FY = GATE_HALF - 0.06, SOUTH - 0.22
    for k in range(7):
        a = 2 * math.pi * k / 7
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.040,
                                             location=(FX + 0.105 * math.cos(a),
                                                       FY + 0.105 * math.sin(a), 0.03))
        obj = bpy.context.object
        obj.scale = (1, 1, 0.7)
        finish(obj, 'Hearth stone', cap)
    for a in (0.3, 1.9, 3.6):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.016, depth=0.16,
                                            location=(FX, FY, 0.05),
                                            rotation=(math.radians(70), 0, a))
        finish(bpy.context.object, 'Firewood', timber)
    return crystal, build_fire(FX, FY)


def build_crystal(FX=0.06, FY=0.57):
    global crystal_glow, rune_glow
    # In the yard, alone: an arcane apparatus in place of the old campfire. A
    # cyan crystal floats over a short stone pedestal inside two tilted brass
    # rings, over a glowing rune circle; the cyan is the player's visor light,
    # the colour of the capital's craft.
    crystal_glow = material('Crystal', (0.15, 0.75, 1.0), roughness=0.2,
                            emission=(0.05, 0.6, 1.0), strength=1.3)
    rune_glow = material('Rune circle', (0.2, 0.7, 0.9), emission=(0.1, 0.7, 1.0),
                         strength=1.6)
    for radius, minor in ((0.18, 0.010), (0.135, 0.006)):
        bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=minor,
                                         major_segments=40, minor_segments=6,
                                         location=(FX, FY, 0.018))
        obj = bpy.context.object
        obj.scale = (1, 1, 0.35)
        finish(obj, 'Rune ring', rune_glow)
    for k in range(6):
        a = 2 * math.pi * k / 6
        box('Rune mark', -0.012, 0.012, -0.022, 0.022, 0.015, 0.020, rune_glow, 0,
            rotation=(0, 0, a))
        obj = bpy.context.object
        obj.location = (FX + 0.158 * math.cos(a), FY + 0.158 * math.sin(a), 0.0175)
    cylinder('Pedestal', FX, FY, 0, 0.12, 0.065, stone_tower, 16, 0.006)
    cylinder('Pedestal cap', FX, FY, 0.12, 0.145, 0.08, cap, 16, 0.006)
    CZ = 0.36
    bpy.ops.mesh.primitive_uv_sphere_add(segments=4, ring_count=2, radius=0.08,
                                         location=(FX, FY, CZ), rotation=(0, 0, 0.4))
    obj = bpy.context.object
    obj.scale = (1, 1, 1.7)
    finish(obj, 'Crystal', crystal_glow)
    for rotation in ((math.radians(65), 0, 0.5), (math.radians(65), 0, 0.5 + math.pi / 2)):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.008,
                                         major_segments=32, minor_segments=6,
                                         location=(FX, FY, CZ), rotation=rotation)
        finish(bpy.context.object, 'Armillary ring', gold)
    bpy.ops.object.light_add(type='POINT', location=(FX, FY, CZ))
    crystal_light = bpy.context.object
    crystal_light.data.energy, crystal_light.data.color = 1.2, (0.3, 0.8, 1.0)
    crystal_light.data.shadow_soft_size = 0.05

    return crystal_light


def build_fire(FX, FY, fire_z=0):
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.062, depth=0.18,
                                    location=(FX, FY, fire_z + 0.11))
    finish(bpy.context.object, 'Flame', glow)
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.036, depth=0.12,
                                    location=(FX + 0.03, FY - 0.02, fire_z + 0.15), rotation=(0, 0.25, 0))
    finish(bpy.context.object, 'Flame', glow)
    bpy.ops.object.light_add(type='POINT', location=(FX, FY, fire_z + 0.25))
    fire_light = bpy.context.object
    fire_light.data.energy, fire_light.data.color = 1.2, (1.0, 0.55, 0.2)
    fire_light.data.shadow_soft_size = 0.05
    return fire_light

# Everything stands on a low earth mound, a little wider than the walls,
# ending just before the gatehouse (MOUND_SOUTH); what lies further south,
# the campfire and in the ruins what fell out of the gate, stays on the
# floor. The scale is fitted to the mound as it once was, reaching out to
# the campfire (footprint), without the forecourt (the campfire and the
# mound), as the outpost was before them; they may reach past the cells'
# sides.
FORECOURT = ('Earth mound', 'Hearth stone', 'Firewood', 'Flame', 'Ash')
footprint = [Vector((x, y, z)) for x in (-HALF_W - 0.10, HALF_W + 0.10)
             for y in (SOUTH - 0.12, NORTH + 0.10) for z in (0, MOUND)]
pivot = Vector((0, MID, 0))
turn = (Matrix.Translation(pivot) @ Matrix.Rotation(YAW, 4, 'Z')
        @ Matrix.Translation(-pivot))


def on_mound(obj):
    """Whether the middle of obj (a mesh's bounds, a light's place) is over
    the mound."""
    if obj.get('on_mound'):
        return True
    if obj.type == 'MESH':
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        y = sum(c.y for c in corners) / len(corners)
    else:
        y = obj.location.y
    return y >= MOUND_SOUTH


def settle(point_lights):
    """Raise everything over the mound onto it, then turn it toward screen
    right."""
    lift = Matrix.Translation((0, 0, MOUND))
    bpy.context.view_layer.update()
    for obj in scene.objects:
        if obj.type == 'MESH' and on_mound(obj):
            obj.matrix_world = lift @ obj.matrix_world
    for light in point_lights:
        if on_mound(light):
            light.location.z += MOUND
    box('Earth mound', -HALF_W - 0.10, HALF_W + 0.10, MOUND_SOUTH, NORTH + 0.10, 0, MOUND,
        earth, 0.03)
    bpy.context.view_layer.update()
    for obj in scene.objects:
        obj.matrix_world = turn @ obj.matrix_world
    bpy.context.view_layer.update()


def fit_points():
    return [obj.matrix_world @ v.co for obj in scene.objects
            if obj.type == 'MESH' and not obj.name.startswith(FORECOURT)
            for v in obj.data.vertices] + [turn @ p for p in footprint]


if RUINS:
    # Fitted to the whole outpost, built and measured first, so the ruins
    # cover the same cells at the same scale.
    settle(build_outpost())
    fitted = fit_points()
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj)
    point_lights = build_honjin_ruins() if VARIANT == 'honjin' else build_ruins()
    settle(point_lights)
else:
    point_lights = build_outpost()
    settle(point_lights)
    fitted = fit_points()

# Fit to the cells' width and find the overhangs.
points = [obj.matrix_world @ v.co for obj in scene.objects if obj.type == 'MESH'
          for v in obj.data.vertices]
x_lo, x_hi = min(p.x for p in fitted), max(p.x for p in fitted)
fit = CELLS * CELL_W / (x_hi - x_lo)
shrink = (Matrix.Translation(pivot) @ Matrix.Scale(fit, 4)
          @ Matrix.Translation(-pivot - Vector(((x_lo + x_hi) / 2, 0, 0))))
for obj in scene.objects:
    obj.matrix_world = shrink @ obj.matrix_world
for light in point_lights:
    light.data.energy *= fit * fit
ups = [(shrink @ p).y * math.sin(ELEVATION) + (shrink @ p).z * math.cos(ELEVATION)
       for p in points]
# A little room past the model for the ink outline and the banner's
# thickness, so neither is cut at the canvas edge.
MARGIN = 0.03
UNDER = math.ceil(max(0.0, -min(ups) / CELL_UP + MARGIN) * 20) / 20
OVERHANG = math.ceil(max(0.0, max(ups) / CELL_UP - 1 + MARGIN) * 20) / 20
xs = [(shrink @ p).x / CELL_W for p in points]
LEFT = math.ceil(max(0.0, -min(xs) - CELLS / 2 + MARGIN) * 20) / 20
RIGHT = math.ceil(max(0.0, max(xs) - CELLS / 2 + MARGIN) * 20) / 20
print(f'{NAME}: scale {fit:.3f}, UNDER {UNDER}, OVERHANG {OVERHANG}, '
      f'LEFT {LEFT}, RIGHT {RIGHT}')
(OUT / f'{NAME}.json').write_text(json.dumps({'cells': CELLS, 'left': LEFT,
                                                 'right': RIGHT, 'under': UNDER,
                                                 'overhang': OVERHANG}) + '\n')
scene.render.resolution_x = round(CELL_PIXELS[0] * (LEFT + CELLS + RIGHT))
scene.render.resolution_y = round(CELL_PIXELS[1] * (UNDER + 1 + OVERHANG))

for pos, power, size, color in [((-3, 3, 9), 420, 1.5, (1.0, 0.93, 0.85)),
                                 ((6, -3, 4), 120, 6, (0.6, 0.75, 1.0)),
                                 ((-6, 6, 4), 300, 3, (0.55, 0.8, 1.0)),
                                 ((6, 6, 4), 300, 3, (1.0, 0.7, 0.9))]:
    bpy.ops.object.light_add(type='AREA', location=pos)
    light = bpy.context.object
    light.data.energy, light.data.size, light.data.color = power, size, color
    # Blender 5 has no Cycles cast_shadow; Light.use_shadow replaces it.
    light.data.use_shadow = pos == (-3, 3, 9)
    if hasattr(light.data.cycles, 'cast_shadow'):
        light.data.cycles.cast_shadow = light.data.use_shadow
    light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat('-Z', 'Y').to_euler()

height = CELL_UP * (UNDER + 1 + OVERHANG)
view = Vector((0, math.cos(ELEVATION), -math.sin(ELEVATION)))
image_up = Vector((0, math.sin(ELEVATION), math.cos(ELEVATION)))
width = CELL_W * (LEFT + CELLS + RIGHT)
centre = (image_up * (height / 2 - UNDER * CELL_UP)
          + Vector(((RIGHT - LEFT) / 2 * CELL_W, 0, 0)))
bpy.ops.object.camera_add(location=centre - view * 20)
camera = bpy.context.object
camera.rotation_euler = view.to_track_quat('-Z', 'Y').to_euler()
camera.data.type = 'ORTHO'
camera.data.ortho_scale = max(height, width)
scene.camera = camera

scene.render.use_freestyle = True
settings = scene.view_layers[0].freestyle_settings
lines = settings.linesets[0] if settings.linesets else settings.linesets.new('Outline')
lines.select_silhouette = lines.select_border = False
lines.select_external_contour = True
lines.select_crease = False
lines.linestyle = bpy.data.linestyles.new('Ink outline')
lines.linestyle.color = (0.04, 0.05, 0.07)
lines.linestyle.thickness = 4.0
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.filepath = str(OUT / f'{NAME}.png')
bpy.ops.render.render(write_still=True)
if RUINS or VARIANT == 'dejiro':
    sys.exit(0)

# Render again with the point lights out and the glowing surfaces black, for
# the light layer (see light_layer.py).
for light in point_lights:
    light.data.energy = 0.0
for mat in (glow, slit_glow, crystal_glow, rune_glow):
    bsdf = mat.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Emission Strength'].default_value = 0.0
    bsdf.inputs['Base Color'].default_value = (0, 0, 0, 1)
unlit_path = OUT / f'{NAME}-unlit.png'
scene.render.filepath = str(unlit_path)
bpy.ops.render.render(write_still=True)

write_light_layer(OUT / f'{NAME}.png', unlit_path, OUT / f'{NAME}-light.png')
unlit_path.unlink()
