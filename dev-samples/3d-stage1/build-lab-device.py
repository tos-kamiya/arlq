"""Stage 8's experimental device for the sprite GUI: a steampunk apparatus
of the capital's research, three cells wide (`[=]` in the terminal).

Run with: blender --factory-startup --background --threads 4 --python dev-samples/3d-stage1/build-lab-device.py [-- --quick]

On a riveted black iron plinth, a brass-framed glass vessel stands in the
middle, holding a crystal floating in a brass armillary ring over a
glowing ring, the same arcane craft as the apparatus in the Stage 6
bridgehead (its cyan crystal and runes); a copper coil crowns the vessel.
On either side a copper boiler with brass bands, a pressure gauge and a
warning lamp on its front, a safety valve on its dome and a little
chimney, piped into the vessel.

It is rendered in three stages of the intro skit. The vessel keeps its
cyan glow throughout; the boilers show the pressure building: the gauges'
needles swing further, the lamps turn from cyan to yellow to red, and
steam leaks out, a little from the chimneys and valves when it heats up,
and gushing from them and the pipe joints at the critical stage.

It uses the other sprites' 60-degree orthographic camera and ink outline,
at 300 px per cell width; 1 unit is one cell width. The ground origin is
the middle of the middle cell's south edge.

Writes to OUT (LAB_DEVICE_OUT in the environment, else
src/arlq/assets/lab-device):
  lab-device-{idle,heat,critical}.png
  lab-device.json  {"cells": 3, "left": LEFT, "right": RIGHT,
                    "under": UNDER, "overhang": OVERHANG}
      as bridgehead.json: how far the image reaches past the three cells'
      sides, below their south edge and above their north edge, in cells.

With --quick, fewer samples (for trying the look).
"""
from pathlib import Path
import json
import math
import os
import sys

import random

import bpy
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
QUICK = '--quick' in ARGS
ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get('LAB_DEVICE_OUT',
                          ROOT.parents[1] / 'src' / 'arlq' / 'assets' / 'lab-device'))
OUT.mkdir(parents=True, exist_ok=True)

CELL_PIXELS = (300, 400)
UNIT_PIXELS = 300
CELL_W = CELL_PIXELS[0] / UNIT_PIXELS
CELL_UP = CELL_PIXELS[1] / UNIT_PIXELS
CELLS = 3
ELEVATION = math.radians(60)
VIEW = Vector((0, math.cos(ELEVATION), -math.sin(ELEVATION)))
IMAGE_UP = Vector((0, math.sin(ELEVATION), math.cos(ELEVATION)))
SAMPLES = 32 if QUICK else 128

# Where the device stands in its cells (y from the south edge; a cell is
# CELL_UP / sin(60) deep on the ground), and its plinth's half width,
# half depth and height.
CY = 0.62
PLINTH = (1.38, 0.34, 0.12)
# The vessel in the middle: glass radius, and its bottom and top.
VESSEL_R, VESSEL_Z = 0.38, (0.24, 1.25)
CRYSTAL_Z, CRYSTAL_R = 0.76, 0.13
# The boilers on either side: x, radius and height of the body.
BOILER_X, BOILER_R, BOILER_H = 1.03, 0.23, 0.82
# The vessel's glow, the same in every stage: the bridgehead crystal's cyan.
CYAN = (0.05, 0.60, 1.00)
# How much steam: puffs per plume (a multiple of the base count), their
# size and their density, each relative to a light leak.
STEAM_AMOUNT, STEAM_SIZE, STEAM_DENSITY = 2, 1.25, 1.3
# The dark smoke seeping from the pipes' joints by the vessel ('smoke'
# sources): its colour.
SMOKE = (0.26, 0.22, 0.30)
# Each stage: the warning lamps' colour, the gauges' needle angle from
# straight up (degrees, clockwise), the steam: {source: strength} for the
# sources on each boiler (see build_steam), strength scaling the plume's
# length and puff size, and how far the boilers' bodies bulge out at their
# middle like barrels, as a share of their radius.
STAGES = {
    'idle': ((0.05, 0.60, 1.00), -50, {}, 0.0),
    'heat': ((1.00, 0.72, 0.08), 25, {'chimney': 0.7, 'valve': 0.6, 'smoke': 0.8}, 0.0),
    'critical': ((1.00, 0.10, 0.04), 80, {'chimney': 1.3, 'valve': 1.2, 'joint': 1.0,
                                          'seam': 0.8, 'smoke': 1.4, 'smoke low': 1.1},
                 0.32),
}
# How far the glass vessel bulges out at its middle in each stage, as a
# share of its radius (its cage rods bow out with it).
VESSEL_BULGE = {'idle': 0.0, 'heat': 0.0, 'critical': 0.05}


def material(name, color, roughness=0.5, metallic=0.0, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    if emission:
        bsdf.inputs['Emission Color'].default_value = (*emission, 1)
        bsdf.inputs['Emission Strength'].default_value = strength
    return mat


def steam_material(density, color=(0.95, 0.96, 0.98)):
    """Soft white steam filling a puff: densest at its middle, thinning to
    nothing at its surface, wispy with noise."""
    mat = bpy.data.materials.new(f'Steam {density:.1f} {color}')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.remove(nodes['Principled BSDF'])
    coords = nodes.new('ShaderNodeTexCoord')
    centred = nodes.new('ShaderNodeVectorMath')
    centred.operation = 'SUBTRACT'
    centred.inputs[1].default_value = (0.5, 0.5, 0.5)
    links.new(coords.outputs['Generated'], centred.inputs[0])
    length = nodes.new('ShaderNodeVectorMath')
    length.operation = 'LENGTH'
    links.new(centred.outputs[0], length.inputs[0])
    falloff = nodes.new('ShaderNodeMapRange')
    falloff.interpolation_type = 'SMOOTHSTEP'
    falloff.inputs['From Min'].default_value = 0.5
    falloff.inputs['From Max'].default_value = 0.1
    links.new(length.outputs['Value'], falloff.inputs['Value'])
    wisps = nodes.new('ShaderNodeTexNoise')
    wisps.inputs['Scale'].default_value = 3.0
    wisps.inputs['Detail'].default_value = 3.0
    links.new(coords.outputs['Generated'], wisps.inputs['Vector'])
    patchy = nodes.new('ShaderNodeMapRange')
    patchy.inputs['From Min'].default_value = 0.3
    patchy.inputs['From Max'].default_value = 0.7
    patchy.inputs['To Min'].default_value = 0.35
    links.new(wisps.outputs['Fac'], patchy.inputs['Value'])
    shape = nodes.new('ShaderNodeMath')
    shape.operation = 'MULTIPLY'
    links.new(falloff.outputs['Result'], shape.inputs[0])
    links.new(patchy.outputs['Result'], shape.inputs[1])
    amount = nodes.new('ShaderNodeMath')
    amount.operation = 'MULTIPLY'
    amount.inputs[1].default_value = density
    links.new(shape.outputs[0], amount.inputs[0])
    volume = nodes.new('ShaderNodeVolumePrincipled')
    volume.inputs['Color'].default_value = (*color, 1)
    volume.inputs['Emission Color'].default_value = (*(0.9 * c for c in color), 1)
    links.new(amount.outputs[0], volume.inputs['Density'])
    glow = nodes.new('ShaderNodeMath')
    glow.operation = 'MULTIPLY'
    glow.inputs[1].default_value = 0.05
    links.new(amount.outputs[0], glow.inputs[0])
    links.new(glow.outputs[0], volume.inputs['Emission Strength'])
    links.new(volume.outputs[0], nodes['Material Output'].inputs['Volume'])
    return mat


def glass_material():
    mat = material('Vessel glass', (0.85, 0.95, 1.0), roughness=0.04)
    bsdf = mat.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Transmission Weight'].default_value = 1.0
    bsdf.inputs['IOR'].default_value = 1.2
    bsdf.inputs['Alpha'].default_value = 0.35
    return mat


def finish(obj, name, mat, bevel=0.0, smooth=False):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new('Soft edges', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
    if smooth:
        bpy.ops.object.shade_smooth()
    return obj


def box(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.008):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2,
                                                      (z0 + z1) / 2))
    obj = bpy.context.object
    obj.scale = (x1 - x0, y1 - y0, z1 - z0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, name, mat, bevel)


def cylinder(name, x, y, z0, z1, radius, mat, vertices=32, bevel=0.0, rotation=None):
    location = (x, y, (z0 + z1) / 2)
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=z1 - z0,
                                        location=location)
    obj = finish(bpy.context.object, name, mat, bevel, smooth=True)
    if rotation:
        obj.rotation_euler = rotation
    return obj


def torus(name, location, major, minor, mat, rotation=(0, 0, 0), scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor,
                                     major_segments=48, minor_segments=8,
                                     location=location, rotation=rotation)
    obj = bpy.context.object
    obj.scale = scale
    return finish(obj, name, mat, smooth=True)


def sphere(name, location, radius, mat, scale=(1, 1, 1), segments=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=segments // 2,
                                         radius=radius, location=location)
    obj = bpy.context.object
    obj.scale = scale
    return finish(obj, name, mat, smooth=True)


def bulge_at(z, bulge):
    """How far out (in units) a boiler's body bulges at height z."""
    t = min(1.0, max(0.0, (z - PLINTH[2]) / BOILER_H))
    return BOILER_R * bulge * math.sin(math.pi * t)


def vessel_bulge_at(z, bulge):
    """How far out (in units) the glass vessel bulges at height z."""
    t = min(1.0, max(0.0, (z - VESSEL_Z[0]) / (VESSEL_Z[1] - VESSEL_Z[0])))
    return VESSEL_R * bulge * math.sin(math.pi * t)


def boiler_body(name, bx, mat):
    """A boiler's body (see tube), set_stage bulging it like a barrel."""
    return tube(name, bx, CY, BOILER_R, PLINTH[2], PLINTH[2] + BOILER_H, mat, 40)


def tube(name, cx, cy, radius, z0, z1, mat, around, rings=16):
    """A capped cylinder in rings up its height, so set_stage can bulge it;
    with its vertices unbulged."""
    vertices, faces = [], []
    for j in range(rings + 1):
        z = z0 + (z1 - z0) * j / rings
        for i in range(around):
            a = 2 * math.pi * i / around
            vertices.append((cx + radius * math.cos(a), cy + radius * math.sin(a), z))
    for j in range(rings):
        for i in range(around):
            a, b = j * around + i, j * around + (i + 1) % around
            faces.append((a, b, b + around, a + around))
    faces.append(tuple(reversed(range(around))))
    faces.append(tuple(rings * around + i for i in range(around)))
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    for poly in data.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    finish(obj, name, mat)
    return obj, [Vector(v) for v in vertices]


def pipe(name, a, b, radius, mat):
    """A straight pipe from point a to point b."""
    a, b = Vector(a), Vector(b)
    axis = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=radius, depth=axis.length,
                                        location=(a + b) / 2)
    obj = bpy.context.object
    obj.rotation_euler = axis.to_track_quat('Z', 'Y').to_euler()
    return finish(obj, name, mat, smooth=True)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.sample_clamp_indirect = 2.0
    scene.cycles.transparent_max_bounces = 16
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'Medium High Contrast'
    scene.render.film_transparent = True
    world = bpy.data.worlds.new('Night studio')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.06, 0.08, 1)
    scene.world = world

    iron = material('Black iron', (0.04, 0.04, 0.045), roughness=0.45, metallic=0.9)
    brass = material('Brass', (0.80, 0.58, 0.20), roughness=0.32, metallic=0.85)
    copper = material('Copper', (0.72, 0.32, 0.16), roughness=0.38, metallic=0.85)
    dial = material('Gauge face', (0.88, 0.84, 0.72), roughness=0.6)
    needle = material('Gauge needle', (0.08, 0.05, 0.04), roughness=0.5)
    glass = glass_material()
    crystal = material('Device crystal', (0.15, 0.75, 1.0), roughness=0.2,
                       emission=CYAN, strength=1.4)
    ring_glow = material('Device glow ring', (0.2, 0.7, 0.9), emission=(0.1, 0.7, 1.0),
                         strength=1.8)
    # The warning lamps; their colour is set per stage.
    lamp = material('Device lamp', (0.2, 0.7, 0.9), emission=CYAN, strength=2.5)

    # The plinth: a black iron top inside a brass rim, rivets on its front.
    hx, hy, hz = PLINTH
    box('Plinth', -hx, hx, CY - hy, CY + hy, 0, hz - 0.02, iron, 0.015)
    box('Plinth rim', -hx - 0.01, hx + 0.01, CY - hy - 0.01, CY + hy + 0.01,
        hz - 0.03, hz - 0.005, brass, 0.006)
    box('Plinth top', -hx + 0.04, hx - 0.04, CY - hy + 0.04, CY + hy - 0.04,
        hz - 0.02, hz, iron, 0.006)
    for k in range(13):
        x = -hx + 0.10 + k * (2 * hx - 0.20) / 12
        sphere('Rivet', (x, CY - hy - 0.004, hz * 0.45), 0.016, brass, segments=12)

    # The vessel: a brass base with the glowing ring on it, a glass
    # cylinder caged by brass rods, open at the top inside a brass rim, with
    # a copper coil on a brass cross over it (so the crystal shows).
    cylinder('Vessel base', 0, CY, hz, VESSEL_Z[0], VESSEL_R + 0.07, brass, bevel=0.01)
    torus('Glow ring', (0, CY, VESSEL_Z[0] + 0.012), VESSEL_R - 0.06, 0.014, ring_glow,
          scale=(1, 1, 0.4))
    vessel_parts = [tube('Vessel glass', 0, CY, VESSEL_R, *VESSEL_Z, glass, 48)]
    for k in range(8):
        a = 2 * math.pi * (k + 0.5) / 8
        vessel_parts.append(tube('Cage rod', (VESSEL_R + 0.02) * math.sin(a),
                                 CY - (VESSEL_R + 0.02) * math.cos(a), 0.012, *VESSEL_Z,
                                 brass, 12))
    torus('Vessel rim', (0, CY, VESSEL_Z[1]), VESSEL_R + 0.025, 0.028, brass)
    for a in (math.radians(45), math.radians(135)):
        d = Vector((math.cos(a), math.sin(a), 0)) * (VESSEL_R + 0.02)
        pipe('Cross bar', Vector((0, CY, VESSEL_Z[1] + 0.03)) - d,
             Vector((0, CY, VESSEL_Z[1] + 0.03)) + d, 0.012, brass)
    coil_z = VESSEL_Z[1] + 0.04
    cylinder('Coil post', 0, CY, coil_z - 0.02, coil_z + 0.22, 0.018, iron, 12)
    for k in range(5):
        torus('Coil turn', (0, CY, coil_z + 0.03 + 0.04 * k), 0.06 - 0.006 * k, 0.012,
              copper)
    sphere('Coil knob', (0, CY, coil_z + 0.25), 0.035, brass)

    # The crystal, floating in an armillary ring inside the glass.
    crystal_obj = sphere('Crystal', (0, CY, CRYSTAL_Z), CRYSTAL_R, crystal,
                         scale=(1, 1, 1.7), segments=4)
    crystal_obj.rotation_euler = (0, 0, 0.4)
    for rotation in ((math.radians(65), 0, 0.5), (math.radians(65), 0, 0.5 + math.pi / 2)):
        torus('Armillary ring', (0, CY, CRYSTAL_Z), CRYSTAL_R * 1.7, 0.011, brass,
              rotation=rotation)

    # The boilers, piped into the vessel, each with a gauge and a lamp in
    # front, a safety valve on its dome and a chimney.
    needles = []
    sources = {}
    # What moves when the boilers bulge: (body, its vertices unbulged), the
    # middle bands, and the parts on their fronts as (object, location
    # unbulged, outward direction).
    bulging = {'bodies': [], 'bands': [], 'parts': [], 'vessel': vessel_parts}
    for side in (-1, 1):
        bx = side * BOILER_X
        bulging['bodies'].append(boiler_body('Boiler', bx, copper))
        sphere('Boiler dome', (bx, CY, hz + BOILER_H), BOILER_R, copper, scale=(1, 1, 0.55))
        for z in (hz + 0.07, hz + BOILER_H - 0.06):
            torus('Boiler band', (bx, CY, z), BOILER_R + 0.004, 0.014, brass)
        bulging['bands'].append(torus('Boiler band', (bx, CY, hz + BOILER_H / 2),
                                      BOILER_R + 0.004, 0.014, brass))
        chimney_x = bx + side * 0.06
        cylinder('Chimney', chimney_x, CY + 0.04, hz + BOILER_H, hz + BOILER_H + 0.30, 0.045,
                 iron, 16)
        cylinder('Chimney cap', chimney_x, CY + 0.04, hz + BOILER_H + 0.28,
                 hz + BOILER_H + 0.33, 0.065, iron, 16, bevel=0.006)
        valve = Vector((bx - side * 0.10, CY - 0.06, hz + BOILER_H + 0.09))
        cylinder('Safety valve', valve.x, valve.y, valve.z - 0.05, valve.z + 0.05, 0.022, brass,
                 16)
        cylinder('Safety valve cap', valve.x, valve.y, valve.z + 0.04, valve.z + 0.07, 0.034,
                 brass, 16, bevel=0.005)
        joint_x = bx - side * (BOILER_R + 0.02)
        sources[side] = {
            'chimney': (Vector((chimney_x, CY + 0.04, hz + BOILER_H + 0.34)),
                        Vector((side * 0.15, 0, 1))),
            'valve': (valve + Vector((0, 0, 0.08)), Vector((-side * 0.5, -0.3, 1))),
            'joint': (Vector((joint_x, CY - 0.03, 0.72)), Vector((-side * 0.4, -1, 0.5))),
            'seam': (Vector((bx + side * 0.12, CY - BOILER_R, hz + BOILER_H - 0.06)),
                     Vector((side * 0.8, -1, 0.3))),
            'smoke': (Vector((side * (VESSEL_R + 0.10), CY - 0.04, 0.76)),
                      Vector((side * 0.2, -0.4, 1))),
            'smoke low': (Vector((side * (VESSEL_R + 0.10), CY - 0.05, 0.40)),
                          Vector((side * 0.3, -1, 0.6))),
        }
        for z in (0.36, 0.72):
            pipe('Pipe', (bx - side * BOILER_R * 0.8, CY, z), (side * (VESSEL_R + 0.04), CY, z),
                 0.028, copper if z < 0.5 else brass)
            for x in (bx - side * (BOILER_R + 0.02), side * (VESSEL_R + 0.10)):
                pipe('Flange', (x - 0.012, CY, z), (x + 0.012, CY, z), 0.042, brass)
        # The gauge, tilted up toward the camera to read better.
        tilt = math.radians(55)
        normal = Vector((0, -math.sin(tilt), math.cos(tilt)))
        centre = Vector((bx, CY - BOILER_R - 0.02, hz + 0.40))
        face = Matrix((Vector((1, 0, 0)), normal.cross(Vector((1, 0, 0))), normal)).transposed()
        rot = face.to_euler()
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.095, depth=0.03,
                                            location=centre, rotation=rot)
        gauge_body = finish(bpy.context.object, 'Gauge body', brass, smooth=True)
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.078, depth=0.01,
                                            location=centre + normal * 0.012, rotation=rot)
        gauge_face = finish(bpy.context.object, 'Gauge face', dial, smooth=True)
        for obj in (gauge_body, gauge_face):
            bulging['parts'].append((obj, obj.location.copy(), Vector((0, -1, 0))))
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
        hand = bpy.context.object
        hand.scale = (0.012, 0.065, 0.006)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        for v in hand.data.vertices:
            v.co.y += 0.03
        finish(hand, 'Gauge needle', needle)
        needles.append((hand, centre + normal * 0.020, face))
        lamp_obj = sphere('Lamp', (bx + side * 0.13, CY - BOILER_R + 0.02, hz + 0.62), 0.03,
                          lamp)
        outward = (lamp_obj.location - Vector((bx, CY, lamp_obj.location.z))).normalized()
        bulging['parts'].append((lamp_obj, lamp_obj.location.copy(), outward))

    for location, energy in (((0, CY, CRYSTAL_Z), 2.2), ((0, CY - 0.5, 0.35), 0.8)):
        bpy.ops.object.light_add(type='POINT', location=location)
        light = bpy.context.object
        light.data.energy = energy
        light.data.color = tuple(0.3 + 0.7 * c for c in CYAN)
        light.data.shadow_soft_size = 0.1

    steam = {stage: build_steam(sources, spec) for stage, (_, _, spec, _) in STAGES.items()}

    for pos, power, size, color in [((-3, 3, 9), 420, 1.5, (1.0, 0.93, 0.85)),
                                     ((6, -3, 4), 120, 6, (0.6, 0.75, 1.0)),
                                     ((-6, 6, 4), 300, 3, (0.55, 0.8, 1.0)),
                                     ((6, 6, 4), 300, 3, (1.0, 0.7, 0.9))]:
        bpy.ops.object.light_add(type='AREA', location=pos)
        light = bpy.context.object
        light.data.energy, light.data.size, light.data.color = power, size, color
        light.data.use_shadow = pos == (-3, 3, 9)
        light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat(
            '-Z', 'Y').to_euler()

    scene.render.use_freestyle = True
    settings = scene.view_layers[0].freestyle_settings
    lines = settings.linesets[0] if settings.linesets else settings.linesets.new('Outline')
    lines.select_silhouette = lines.select_border = False
    lines.select_external_contour = True
    lines.select_crease = False
    # No outline round the steam.
    lines.select_by_collection = True
    lines.collection = bpy.data.collections['Steam']
    lines.collection_negation = 'EXCLUSIVE'
    lines.linestyle = bpy.data.linestyles.new('Ink outline')
    lines.linestyle.color = (0.04, 0.05, 0.07)
    lines.linestyle.thickness = 4.0
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    return scene, lamp, needles, steam, bulging


def build_steam(sources, spec):
    """The steam leaking out in one stage: for each source in `spec`, on
    each boiler, a plume of soft puffs growing and thinning along its
    direction, in the Steam collection (left out of the outline)."""
    collection = bpy.data.collections.get('Steam')
    if collection is None:
        collection = bpy.data.collections.new('Steam')
        bpy.context.scene.collection.children.link(collection)
    densities = [d * STEAM_DENSITY for d in (60.0, 40.0, 26.0, 16.0, 10.0)]
    white = [steam_material(d) for d in densities]
    dark = [steam_material(d, SMOKE) for d in densities]
    rng = random.Random(8)
    puffs = []
    for side, places in sources.items():
        for name, strength in spec.items():
            start, direction = places[name]
            mats = dark if name.startswith('smoke') else white
            direction = direction.normalized()
            count = STEAM_AMOUNT * (3 + round(2 * strength))
            for k in range(count):
                share = k / max(1, count - 1)
                reach = (0.04 + 0.30 * strength * share)
                jitter = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1),
                                 rng.uniform(-1, 1))) * 0.025 * (1 + 2 * share)
                radius = (0.05 + 0.10 * share) * (0.6 + 0.4 * strength) * STEAM_SIZE
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=radius,
                                                      location=start + direction * reach
                                                      + jitter)
                obj = bpy.context.object
                obj.scale = (1.0, 1.0, 0.85)
                finish(obj, 'Steam puff', mats[min(len(mats) - 1, round(share * 4))],
                       smooth=True)
                obj.visible_shadow = False
                for owner in obj.users_collection:
                    owner.objects.unlink(obj)
                collection.objects.link(obj)
                puffs.append(obj)
    return puffs


def set_stage(stage, lamp, needles, steam, bulging):
    color, angle, _, bulge = STAGES[stage]
    for obj, base in bulging['bodies']:
        for v, b in zip(obj.data.vertices, base):
            out = b - Vector((math.copysign(BOILER_X, b.x), CY, b.z))
            v.co = b + out.normalized() * bulge_at(b.z, bulge) if out.length > 1e-6 else b
        obj.data.update()
    vessel = VESSEL_BULGE[stage]
    for obj, base in bulging['vessel']:
        for v, b in zip(obj.data.vertices, base):
            out = Vector((b.x, b.y - CY, 0))
            v.co = b + out.normalized() * vessel_bulge_at(b.z, vessel) if out.length > 1e-6 else b
        obj.data.update()
    for band in bulging['bands']:
        grow = 1 + bulge_at(band.location.z, bulge) / BOILER_R
        band.scale = (grow, grow, 1)
    for obj, base, outward in bulging['parts']:
        obj.location = base + outward * bulge_at(base.z, bulge)
    bsdf = lamp.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Emission Color'].default_value = (*color, 1)
    bsdf.inputs['Base Color'].default_value = (*(0.25 + 0.6 * c for c in color), 1)
    for name, puffs in steam.items():
        for obj in puffs:
            obj.hide_render = name != stage
    for hand, centre, face in needles:
        centre = centre + Vector((0, -bulge_at(centre.z, bulge), 0))
        hand.matrix_world = (Matrix.Translation(centre) @ face.to_4x4()
                             @ Matrix.Rotation(math.radians(-angle), 4, 'Z'))


scene, lamp, needles, steam, bulging = build()
bpy.context.view_layer.update()
points = [obj.matrix_world @ v.co for obj in scene.objects if obj.type == 'MESH'
          for v in obj.data.vertices]
ups = [p.y * math.sin(ELEVATION) + p.z * math.cos(ELEVATION) for p in points]
MARGIN = 0.03
UNDER = math.ceil(max(0.0, -min(ups) / CELL_UP + MARGIN) * 20) / 20
OVERHANG = math.ceil(max(0.0, max(ups) / CELL_UP - 1 + MARGIN) * 20) / 20
xs = [p.x / CELL_W for p in points]
LEFT = math.ceil(max(0.0, -min(xs) - CELLS / 2 + MARGIN) * 20) / 20
RIGHT = math.ceil(max(0.0, max(xs) - CELLS / 2 + MARGIN) * 20) / 20
print(f'lab-device: UNDER {UNDER}, OVERHANG {OVERHANG}, LEFT {LEFT}, RIGHT {RIGHT}')
(OUT / 'lab-device.json').write_text(json.dumps({'cells': CELLS, 'left': LEFT, 'right': RIGHT,
                                                  'under': UNDER, 'overhang': OVERHANG}) + '\n')
scene.render.resolution_x = round(CELL_PIXELS[0] * (LEFT + CELLS + RIGHT))
scene.render.resolution_y = round(CELL_PIXELS[1] * (UNDER + 1 + OVERHANG))
height = CELL_UP * (UNDER + 1 + OVERHANG)
width = CELL_W * (LEFT + CELLS + RIGHT)
centre = IMAGE_UP * (height / 2 - UNDER * CELL_UP) + Vector(((RIGHT - LEFT) / 2 * CELL_W, 0, 0))
bpy.ops.object.camera_add(location=centre - VIEW * 20)
camera = bpy.context.object
camera.rotation_euler = VIEW.to_track_quat('-Z', 'Y').to_euler()
camera.data.type = 'ORTHO'
camera.data.ortho_scale = max(height, width)
scene.camera = camera

for stage in STAGES:
    set_stage(stage, lamp, needles, steam, bulging)
    scene.render.filepath = str(OUT / f'lab-device-{stage}.png')
    bpy.ops.render.render(write_still=True)
