"""The Stage 8 barricade for the sprite GUI: a hastily raised stretch of
masonry the Mason builds across a passage in one cell, still under
construction.

Run with: blender --factory-startup --background --threads 4 --python dev-samples/3d-stage1/build-barricade.py [-- --quick]

Barricades stand on every other cell across a passage (the cells where
x + y is even), so each is drawn alone in its cell. It is coursed ashlar of
the bridgehead's grey stone, laid in running bond with dark mortar joints,
as a city building's walls going up: the lower courses run the cell's
width, the upper ones are laid only part way from one side, so the top
steps down, unfinished, with a block set on the highest step waiting to be
laid. A timber scaffold surrounds it (a pole at each corner, before and
behind it, their tops joined by four ledgers round the wall), and a few
blocks wait at its foot. The blocks are only a little off in
size, lean and turn: laid in haste, but laid. Two walls (VARIANTS), built
from the left and from the right, are written so neighbouring barricades
do not repeat, each in two orientations (ORIENTATIONS): east-west, across
a passage through a boundary row, and north-south, across one through a
boundary column.

It uses the Dungeon Core's 60-degree orthographic camera, lights and ink
outline, at 300 px per cell width. 1 unit is one cell width; the ground
origin is the cell's centre, and the wall stands SOUTH_SHIFT south of it so
its foot sits low in the cell, as the wall columns' do.

Writes to OUT (BARRICADE_OUT in the environment, else
src/arlq/assets/barricade):
  barricade-{ew,ns}-{a,b}.png
  barricade.json  {"cells": CELLS, "under": UNDER, "overhang": OVERHANG}
      CELLS is the image width in cells, centred on the cell; UNDER and
      OVERHANG are how far it reaches past the cell's south and north edges.
      All four images share this canvas.

With --quick, fewer samples (for trying the look).
"""
from pathlib import Path
import json
import math
import os
import random
import sys

import bpy
from mathutils import Euler, Matrix, Vector

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
QUICK = '--quick' in ARGS
ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get('BARRICADE_OUT',
                          ROOT.parents[1] / 'src' / 'arlq' / 'assets' / 'barricade'))
OUT.mkdir(parents=True, exist_ok=True)

CELL_PIXELS = (300, 400)
UNIT_PIXELS = 300
CELL_W = CELL_PIXELS[0] / UNIT_PIXELS
CELL_UP = CELL_PIXELS[1] / UNIT_PIXELS
ELEVATION = math.radians(60)
VIEW = Vector((0, math.cos(ELEVATION), -math.sin(ELEVATION)))
IMAGE_UP = Vector((0, math.sin(ELEVATION), math.cos(ELEVATION)))
SAMPLES = 32 if QUICK else 128

# The wall: its width across the cell, its depth, and its courses as
# (block count, block height). Blocks are cut to fill the width, less JOINT
# between neighbours (filled with mortar); each course is offset by half a
# block from the last.
WIDTH, DEPTH = 0.96, 0.30
COURSES = ((3, 0.24), (3, 0.23), (3, 0.23), (3, 0.22), (3, 0.22), (3, 0.21))
JOINT = 0.018
# How far across the cell each course is laid, from the side the wall is
# built from: the upper courses stop short, so the top steps down.
LAID = (1.0, 1.0, 1.0, 1.0, 0.70, 0.40)
# How much each block's size, lean and turn may be off.
SIZE_JITTER, LEAN, TURN = 0.04, math.radians(1.2), math.radians(2.0)
# The wall's two orientations, as (length, turn about Z in degrees, (x, y)
# of its middle in the cell, thickness, blocks through the thickness). 'ew' runs east-west, across a passage
# through a boundary row, standing south of the cell's centre so its foot
# sits low in the cell, as the wall columns' do. 'ns' runs north-south,
# across a passage through a boundary column. Its courses take blocks in
# proportion to its length.
# Seen end on, the north-south wall would show only its thickness, so it
# is built thicker, to read as wide as the wall columns beside it: two
# blocks through (wythes), so its blocks keep the east-west wall's size.
# It is as long as the east-west wall, well short of the cell's depth, so
# it does not look larger than it.
ORIENTATIONS = {'ew': (WIDTH, 0, (0.0, -0.35), DEPTH, 1),
                'ns': (WIDTH, 90, (0.0, -0.15), 0.58, 2)}
# Blocks waiting at the foot: (count, size).
SPARES = (3, 0.15)
# The scaffold round the wall: pole radius, how far out from the wall's
# faces the poles stand, and how far they rise above its finished height.
POLE_R, POLE_OUT, POLE_RISE = 0.045, 0.08, 0.30
# Per wall written: (seed, side it is built from: -1 left, 1 right).
VARIANTS = {'a': (3, -1), 'b': (11, 1)}


def stone_material():
    """The bridgehead's grey stone, rough, each block a shade of its own
    between its two block colours, with a little mottling."""
    mat = bpy.data.materials.new('Barricade stone')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.9
    info = nodes.new('ShaderNodeObjectInfo')
    shade = nodes.new('ShaderNodeValToRGB')
    shade.color_ramp.elements[0].color = (0.36, 0.36, 0.39, 1)
    shade.color_ramp.elements[1].color = (0.52, 0.52, 0.54, 1)
    links.new(info.outputs['Random'], shade.inputs['Fac'])
    coords = nodes.new('ShaderNodeTexCoord')
    mottle = nodes.new('ShaderNodeTexNoise')
    mottle.inputs['Scale'].default_value = 9.0
    mottle.inputs['Detail'].default_value = 4.0
    links.new(coords.outputs['Object'], mottle.inputs['Vector'])
    mix = nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs['Factor'].default_value = 0.35
    links.new(shade.outputs['Color'], mix.inputs['A'])
    links.new(mottle.outputs['Color'], mix.inputs['B'])
    links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.4
    links.new(mottle.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    # A faint sheen toward the silhouette, as the bridgehead's stone.
    weight = nodes.new('ShaderNodeLayerWeight')
    weight.inputs['Blend'].default_value = 0.3
    power = nodes.new('ShaderNodeMath')
    power.operation = 'POWER'
    power.inputs[1].default_value = 3.5
    glow = nodes.new('ShaderNodeEmission')
    glow.inputs['Strength'].default_value = 0.15
    add = nodes.new('ShaderNodeAddShader')
    blend = nodes.new('ShaderNodeMixShader')
    links.new(weight.outputs['Facing'], power.inputs[0])
    links.new(power.outputs[0], blend.inputs['Fac'])
    links.new(bsdf.outputs[0], add.inputs[0])
    links.new(glow.outputs[0], add.inputs[1])
    links.new(bsdf.outputs[0], blend.inputs[1])
    links.new(add.outputs[0], blend.inputs[2])
    links.new(blend.outputs[0], nodes['Material Output'].inputs['Surface'])
    return mat


def block(name, centre, size, rotation, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=centre)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    obj.rotation_euler = rotation
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bevel = obj.modifiers.new('Worn edges', 'BEVEL')
    bevel.width = 0.018
    bevel.segments = 2
    obj.data.materials.append(mat)
    return obj


def wood_material():
    mat = bpy.data.materials.new('Scaffold timber')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.8
    coords = nodes.new('ShaderNodeTexCoord')
    grain = nodes.new('ShaderNodeTexWave')
    grain.wave_type = 'BANDS'
    # Bands across X, so the grain runs along a pole (its local Z).
    grain.bands_direction = 'X'
    grain.inputs['Scale'].default_value = 40.0
    grain.inputs['Distortion'].default_value = 2.0
    links.new(coords.outputs['Object'], grain.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.22, 0.13, 0.07, 1)
    ramp.color_ramp.elements[1].color = (0.38, 0.25, 0.14, 1)
    links.new(grain.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    return mat


def mortar_material():
    return material('Mortar', (0.11, 0.11, 0.12))


def material(name, color, roughness=0.95):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    return mat


def timber(name, a, b, mat):
    """A round pole from point `a` to point `b`."""
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=POLE_R, depth=(b - a).length,
                                        location=(a + b) / 2)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = (b - a).to_track_quat('Z', 'Y').to_euler()
    obj.data.materials.append(mat)
    return obj


def stack(rng, side, mat, orientation):
    """The courses of blocks laid from `side` (-1 left, 1 right) with mortar
    behind their joints, the block waiting on the top step, the scaffold
    and the blocks at the foot: built along X about the origin, then turned
    and moved into the cell for `orientation` (see ORIENTATIONS)."""
    length, turn, (shift_x, shift_y), depth, wythes = ORIENTATIONS[orientation]
    wythe = depth / wythes
    mortar, wood = mortar_material(), wood_material()
    parts = []
    y0 = 0.0
    z = 0.0
    top_end = None
    for course, (count, height) in enumerate(COURSES):
        count = max(2, round(count * length / WIDTH))
        pitch = length / count
        offset = pitch / 2 if course % 2 else 0.0
        slots = count + (1 if offset else 0)
        # Measured from the side the wall is built from.
        reach = LAID[course] * length
        laid_hi = 0.0
        for k in range(slots):
            near = max(0.0, -offset + k * pitch)
            far = min(length, -offset + (k + 1) * pitch)
            if far - near < pitch * 0.45 or (near + far) / 2 > reach:
                continue
            laid_hi = max(laid_hi, far)
            # Back to x across the cell.
            x0, x1 = sorted((side * (length / 2 - near), side * (length / 2 - far)))
            # One block per wythe, side by side through the wall's thickness.
            for row in range(wythes):
                across = y0 - depth / 2 + (row + 0.5) * wythe
                off = 1 + rng.uniform(-SIZE_JITTER, SIZE_JITTER)
                size = ((x1 - x0 - JOINT) * off,
                        (wythe - (JOINT if wythes > 1 else 0.0))
                        * (1 + rng.uniform(-0.03, 0.03)),
                        (height - JOINT) * (1 + rng.uniform(-SIZE_JITTER, SIZE_JITTER) / 2))
                centre = ((x0 + x1) / 2, across + rng.uniform(-0.01, 0.01), z + height / 2)
                rotation = Euler((rng.uniform(-LEAN, LEAN), rng.uniform(-LEAN, LEAN),
                                  rng.uniform(-TURN, TURN)))
                parts.append(block('Barricade block', centre, size, rotation, mat))
        # Mortar behind the course's joints, as far as it is laid, its top
        # below the blocks' so the course's top face stays stone.
        # Its ends stop short of the end blocks', which may be cut a little
        # short, so the mortar does not show past them.
        x0, x1 = sorted((side * length / 2, side * (length / 2 - laid_hi)))
        bed = height - 1.5 * JOINT
        parts.append(block('Barricade mortar', ((x0 + x1) / 2, y0, z + bed / 2),
                           (x1 - x0 - 0.08, depth - 0.04, bed), (0, 0, 0), mortar))
        if laid_hi:
            top_end = (side * (length / 2 - laid_hi), z + height)
        z += height
    finished = z

    # A block set on the top step, not yet laid in place.
    x, top = top_end
    count, height = COURSES[-1]
    size = (WIDTH / count * 0.72, depth * 0.75, height * 0.8)
    parts.append(block('Barricade waiting', (x + side * size[0] * 0.35, y0 - 0.02,
                                             top + size[2] / 2 + 0.01),
                       size, Euler((0, 0, side * math.radians(14))), mat))

    # The scaffold round the wall: a pole at each corner, before and behind
    # it, and four ledgers joining their tops round the wall.
    pole_x = length / 2 - 0.02
    front = y0 - depth / 2 - POLE_OUT
    back = y0 + depth / 2 + POLE_OUT
    high = finished + POLE_RISE
    ledger = finished + 0.06
    for x in (-pole_x, pole_x):
        for y in (front, back):
            parts.append(timber('Scaffold pole', (x, y, 0.0), (x, y, high), wood))
    for a, b in (((-pole_x, front), (pole_x, front)), ((-pole_x, back), (pole_x, back)),
                 ((-pole_x, front), (-pole_x, back)), ((pole_x, front), (pole_x, back))):
        parts.append(timber('Scaffold ledger', (*a, ledger), (*b, ledger), wood))

    # Blocks waiting at the foot, on the side still to be built.
    count, size = SPARES
    for k in range(count):
        dims = (size * 1.5, size, size * 0.9)
        x = -side * (length / 2 - dims[0] * (0.7 + 1.1 * (k % 2)))
        z = dims[2] / 2 + (dims[2] if k == 2 else 0.0)
        x = x if k < 2 else -side * (length / 2 - dims[0] * 1.2)
        centre = (x + rng.uniform(-0.02, 0.02),
                  y0 - depth / 2 - dims[1] * 0.75 + rng.uniform(-0.02, 0.02), z)
        rotation = Euler((0, 0, rng.uniform(-0.25, 0.25)))
        parts.append(block('Barricade spare', centre, dims, rotation, mat))
    place = Matrix.Translation((shift_x, shift_y, 0)) @ Matrix.Rotation(
        math.radians(turn), 4, 'Z')
    for obj in parts:
        obj.matrix_world = place @ obj.matrix_world
    return parts


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.sample_clamp_indirect = 2.0
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'Medium High Contrast'
    scene.render.film_transparent = True
    world = bpy.data.worlds.new('Night studio')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.06, 0.08, 1)
    scene.world = world
    for pos, power, size, color in [((-3, 3, 9), 420, 1.5, (1.0, 0.93, 0.85)),
                                     ((6, -3, 4), 120, 6, (0.6, 0.75, 1.0)),
                                     ((-6, 6, 4), 300, 3, (0.55, 0.8, 1.0)),
                                     ((6, 6, 4), 300, 3, (1.0, 0.7, 0.9))]:
        bpy.ops.object.light_add(type='AREA', location=pos)
        light = bpy.context.object
        light.data.energy, light.data.size, light.data.color = power, size, color
        light.data.use_shadow = pos == (-3, 3, 9)
        if hasattr(light.data.cycles, 'cast_shadow'):
            light.data.cycles.cast_shadow = light.data.use_shadow
        light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat(
            '-Z', 'Y').to_euler()
    # Ink outline round the wall and round each block, so the courses read.
    scene.render.use_freestyle = True
    settings = scene.view_layers[0].freestyle_settings
    lines = settings.linesets[0] if settings.linesets else settings.linesets.new('Outline')
    lines.select_silhouette = True
    lines.select_border = False
    lines.select_external_contour = True
    lines.select_crease = False
    lines.linestyle = bpy.data.linestyles.new('Ink outline')
    lines.linestyle.color = (0.04, 0.05, 0.07)
    lines.linestyle.thickness = 3.0
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    return scene


def reach(parts):
    """(under, overhang, past each side) of the parts, in cells."""
    bpy.context.view_layer.update()
    points = []
    for obj in parts:
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        points += [obj.matrix_world @ v.co for v in mesh.vertices]
    ups = [p.y * math.sin(ELEVATION) + p.z * math.cos(ELEVATION) for p in points]
    half = CELL_UP / 2
    margin = 0.03
    under = math.ceil(max(0.0, (-half - min(ups)) / CELL_UP + margin) * 20) / 20
    overhang = math.ceil(max(0.0, (max(ups) - half) / CELL_UP + margin) * 20) / 20
    side = max(abs(p.x) for p in points) / CELL_W - 0.5
    return under, overhang, side


def render(scene, name, under, overhang, cells):
    for obj in [o for o in scene.objects if o.type == 'CAMERA']:
        bpy.data.objects.remove(obj)
    height = CELL_UP * (under + 1 + overhang)
    scene.render.resolution_x = round(CELL_PIXELS[0] * cells)
    scene.render.resolution_y = round(CELL_PIXELS[1] * (under + 1 + overhang))
    frame_centre = IMAGE_UP * (height / 2 - (under + 0.5) * CELL_UP)
    bpy.ops.object.camera_add(location=frame_centre - VIEW * 20)
    camera = bpy.context.object
    camera.rotation_euler = VIEW.to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = max(height, CELL_W * cells)
    scene.camera = camera
    scene.render.filepath = str(OUT / f'barricade-{name}.png')
    bpy.ops.render.render(write_still=True)


# Every wall shares one canvas, sized for the furthest reach.
scene = setup()
mat = stone_material()
reaches = {}
WALLS = [(orientation, name, seed, side) for orientation in ORIENTATIONS
         for name, (seed, side) in VARIANTS.items()]
for orientation, name, seed, side in WALLS:
    parts = stack(random.Random(seed), side, mat, orientation)
    reaches[orientation, name] = reach(parts)
    for obj in parts:
        bpy.data.objects.remove(obj)
UNDER = max(r[0] for r in reaches.values())
OVERHANG = max(r[1] for r in reaches.values())
CELLS = 1 + math.ceil(2 * max(0.0, max(r[2] for r in reaches.values()) + 0.03) * 20) / 20
print(f'barricade: under {UNDER}, overhang {OVERHANG}, {CELLS} cells wide')
for orientation, name, seed, side in WALLS:
    parts = stack(random.Random(seed), side, mat, orientation)
    render(scene, f'{orientation}-{name}', UNDER, OVERHANG, CELLS)
    for obj in parts:
        bpy.data.objects.remove(obj)
(OUT / 'barricade.json').write_text(json.dumps({'cells': CELLS, 'under': UNDER,
                                                'overhang': OVERHANG}) + '\n')
