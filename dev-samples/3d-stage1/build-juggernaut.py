"""The Stage 9 Juggernaut for the sprite GUI: a black, bun-shaped mass with
a rippling surface, four red spider eyes on its front, violet Dungeon Core
light in the cracks of its skin and black haze drifting round it.

Run with: blender --factory-startup --background --threads 4 --python dev-samples/3d-stage1/build-juggernaut.py [-- --quick]

The Juggernaut takes up 2x2 cells (`NN` over `NN`). It is one model, drawn
once over the four cells, its ground origin at the point where they meet.
One model is rendered in four facings by turning it about its vertical
axis; the camera and lights stay put, so the shading matches every other
sprite. Its eyes face the way it moves: two main eyes side by side with a
smaller eye beside each, like a spider's.

- Body: a sphere pressed into a low block with rounded corners and
  shoulders, on a nearly flat bottom (a squarish steamed bun), its surface displaced by noise into slow ripples. Glossy
  black, with a violet sheen toward its silhouette and thin violet glowing
  cracks (Voronoi cell edges) over its skin.
- Eyes: glossy red domes set into the skin, glowing red from within.
- Haze: a patchy volume of black smoke in a shell following the body's
  rounded-square plan, thickest
  just off the skin, with a faint violet glow. It is clipped at the ground.

It uses the Dungeon Core's 60-degree orthographic camera and ink outline,
at 300 px per cell width. 1 unit is one cell width. The outline is the
body's silhouette: the haze volume's mesh round it leaves the body no
external contour for Freestyle.

Writes to OUT (JUGGERNAUT_OUT in the environment, else
src/arlq/assets/juggernaut):
  juggernaut-{down,up,left,right}.png
  juggernaut-{down,up,left,right}-light.png  the light its glow adds (see
      light_layer.py), for the game to keep bright out of view
  juggernaut.json  {"cells": CELLS, "under": UNDER, "overhang": OVERHANG}
      CELLS is the image width in cells, centred on the meeting point;
      UNDER and OVERHANG are how far it reaches past the south edge of the
      southern cells and past the north edge of the northern cells.

With --quick, fewer samples and no light layers (for trying the look).

With --mini, Stage 8's Mini-Juggernaut instead: a harmless 1x1 cousin (a
round black bun with two tall oval orange eyes, a violet line along each
side from front to back like a car's accent stripe, a violet sheen and a soft violet glow from under
it; no cracks, no haze). It writes mini-juggernaut-*.png and
mini-juggernaut.json (MINI_JUGGERNAUT_OUT in the environment, else the same
folder), its origin at the middle of its cell.

With --save-blend, it renders nothing and saves the model instead (to
heroic/<name>.blend, in a collection 'Character <name> ...'), for
build-heroic.py's group shot.
"""
from pathlib import Path
from types import SimpleNamespace
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector, noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
from light_layer import write_light_layer

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
QUICK = '--quick' in ARGS
MINI = '--mini' in ARGS
SAVE_BLEND = '--save-blend' in ARGS
NAME = 'mini-juggernaut' if MINI else 'juggernaut'
ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get('MINI_JUGGERNAUT_OUT' if MINI else 'JUGGERNAUT_OUT',
                          ROOT.parents[1] / 'src' / 'arlq' / 'assets' / 'juggernaut'))
OUT.mkdir(parents=True, exist_ok=True)

CELL_PIXELS = (300, 400)
UNIT_PIXELS = 300
CELL_W = CELL_PIXELS[0] / UNIT_PIXELS
CELL_UP = CELL_PIXELS[1] / UNIT_PIXELS
FOOTPRINT = 1 if MINI else 2
ELEVATION = math.radians(60)
VIEW = Vector((0, math.cos(ELEVATION), -math.sin(ELEVATION)))
IMAGE_UP = Vector((0, math.sin(ELEVATION), math.cos(ELEVATION)))
TOWARD_CAMERA = -VIEW

# The body: radius across, dome height, and how high the flat bottom's
# rounded rim rises.
BODY_R, BODY_H, BOTTOM_H = 0.96, 0.74, 0.12
# Squareness: the superellipse exponent of the body's plan (2 is round,
# higher is closer to a square with rounded corners) and of its side
# profile (higher gives squarer shoulders). The plan's sides run along the
# grid, so the body fills its 2x2 cells in every facing.
PLAN_SQUARE, PROFILE_SQUARE = 3.0, 2.4
# Ripples: (scale, amplitude) of the noise octaves, and the slow bands.
RIPPLES = ((1.6, 0.075), (3.6, 0.030))
BANDS = (11.0, 0.022)
# Eyes, as (azimuth from the front in degrees, height as a share of
# BODY_H, radius). The front is -Y (toward the camera when facing down).
EYES = ((-12, 0.46, 0.100), (12, 0.46, 0.100),
        (-30, 0.54, 0.058), (30, 0.54, 0.058))
# The haze: a volume round the body, as a share of the body's size, and
# its density at the thickest.
HAZE_SCALE, HAZE_DENSITY = 1.45, 8.0
# Facing: the turn about Z that brings the front (-Y) round to it.
FACINGS = {'down': 0, 'up': 180, 'left': -90, 'right': 90}
if MINI:
    # A rounder, taller bun, smooth but for a faint wobble, in one cell.
    BODY_R, BODY_H, BOTTOM_H = 0.47, 0.56, 0.08
    PLAN_SQUARE, PROFILE_SQUARE = 2.3, 2.0
    RIPPLES = ((2.0, 0.010),)
    BANDS = (11.0, 0.0)
    # Two eyes, as (azimuth, height share, radius), stretched by EYE_OVAL
    # (across, up) into tall ovals.
    EYES = ((-27, 0.66, 0.11), (27, 0.66, 0.11))
    EYE_OVAL = (0.66, 1.25)
    # The violet line along each side, like a car's accent stripe. Along
    # the side its height is LINE_HEIGHT at the middle, rising LINE_RISE per
    # unit toward the back (+Y; in front of the middle, behind it); its height also follows how far the side
    # bulges out (by LINE_STRAIGHTEN[1] per unit of |x| from
    # LINE_STRAIGHTEN[0]), so seen from above it does not bow down, and
    # toward the back it opens downward. At the front, from LINE_BEND
    # degrees past LINE_FOOT (degrees from the front, as for EYES; out
    # beside the eyes, so it hardly shows from the front), it curves gently
    # down to the ground.
    # Its half width: LINE_HALF_WIDTH[0] at the front (y = -BODY_R),
    # widening to [1] at y = LINE_TAPER[0] a little behind the middle, then
    # narrowing again to [2] by y = LINE_TAPER[1] toward the back; and how
    # brightly it glows.
    LINE_HALF_WIDTH = (0.030, 0.120, 0.030)
    LINE_TAPER = (0.24, 0.42)
    LINE_GLOW = 0.3
    LINE_HEIGHT, LINE_RISE, LINE_STRAIGHTEN = 0.30, (0.10, 0.32), (0.32, 1.1)
    # Behind, it stops this far (|x|) from the middle, leaving the back open.
    LINE_BACK_GAP = (0.16, 0.26)
    LINE_FOOT, LINE_BEND = 45, 22
    # The whole model is then shrunk by this (it looked large beside the
    # party); its shape and lines stay as they are.
    MINI_SCALE = 0.9
SAMPLES = 32 if QUICK else 128


def material(name, color, roughness=0.65, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    if emission:
        bsdf.inputs['Emission Color'].default_value = (*emission, 1)
        bsdf.inputs['Emission Strength'].default_value = strength
    return mat


def math_node(nodes, links, operation, a, b=None):
    node = nodes.new('ShaderNodeMath')
    node.operation = operation
    for index, value in enumerate((a, b)):
        if value is None:
            continue
        if isinstance(value, (int, float)):
            node.inputs[index].default_value = value
        else:
            links.new(value, node.inputs[index])
    return node.outputs[0]


def skin_material():
    """Glossy black skin with a violet sheen toward the silhouette and thin
    violet glowing cracks along Voronoi cell edges (none on the Mini)."""
    mat = bpy.data.materials.new('Juggernaut skin')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    out = nodes['Material Output']
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (0.010, 0.008, 0.014, 1)
    bsdf.inputs['Roughness'].default_value = 0.35
    bsdf.inputs['Coat Weight'].default_value = 0.15
    # Low reflectance, so the flat top does not mirror the lights as grey.
    bsdf.inputs['Specular IOR Level'].default_value = 0.1
    bsdf.inputs['Coat Roughness'].default_value = 0.25
    bsdf.inputs['Emission Color'].default_value = (0.62, 0.20, 1.0, 1)
    if MINI:
        add_mini_line(nodes, links, bsdf)
        add_rim(nodes, links, bsdf, out, 1.5)
        return mat

    coords = nodes.new('ShaderNodeTexCoord')
    warp = nodes.new('ShaderNodeTexNoise')
    warp.inputs['Scale'].default_value = 2.0
    links.new(coords.outputs['Object'], warp.inputs['Vector'])
    warped = nodes.new('ShaderNodeVectorMath')
    warped.operation = 'MULTIPLY_ADD'
    links.new(warp.outputs['Color'], warped.inputs[0])
    warped.inputs[1].default_value = (0.25, 0.25, 0.25)
    links.new(coords.outputs['Object'], warped.inputs[2])
    cells = nodes.new('ShaderNodeTexVoronoi')
    cells.feature = 'DISTANCE_TO_EDGE'
    cells.inputs['Scale'].default_value = 2.4
    links.new(warped.outputs[0], cells.inputs['Vector'])
    crack = nodes.new('ShaderNodeMapRange')
    crack.inputs['From Min'].default_value = 0.030
    crack.inputs['From Max'].default_value = 0.0
    links.new(cells.outputs['Distance'], crack.inputs['Value'])
    # Cracks glow more toward the bottom, as if lit from inside.
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(coords.outputs['Object'], split.inputs[0])
    low = nodes.new('ShaderNodeMapRange')
    low.inputs['From Min'].default_value = BODY_H
    low.inputs['From Max'].default_value = 0.0
    low.inputs['To Min'].default_value = 2.0
    low.inputs['To Max'].default_value = 10.0
    links.new(split.outputs['Z'], low.inputs['Value'])
    # Only some of the cell edges glow: those where slow noise is high.
    patch = nodes.new('ShaderNodeTexNoise')
    patch.inputs['Scale'].default_value = 1.3
    links.new(coords.outputs['Object'], patch.inputs['Vector'])
    some = nodes.new('ShaderNodeMapRange')
    some.inputs['From Min'].default_value = 0.50
    some.inputs['From Max'].default_value = 0.62
    links.new(patch.outputs['Fac'], some.inputs['Value'])
    links.new(math_node(nodes, links, 'MULTIPLY', math_node(
        nodes, links, 'MULTIPLY', crack.outputs['Result'], low.outputs['Result']),
        some.outputs['Result']), bsdf.inputs['Emission Strength'])

    add_rim(nodes, links, bsdf, out, 2.0)
    return mat


def add_mini_line(nodes, links, bsdf):
    """The Mini's glowing violet lines, one along each side like a car's
    accent stripe: climbing along the side toward the back and, at the
    front, curving gently down to the ground below each eye, with soft
    edges."""
    coords = nodes.new('ShaderNodeTexCoord')
    parts = nodes.new('ShaderNodeSeparateXYZ')
    links.new(coords.outputs['Object'], parts.inputs[0])

    def op(operation, a, b=None):
        return math_node(nodes, links, operation, a, b)

    def ramp(value, a, b):
        node = nodes.new('ShaderNodeMapRange')
        node.interpolation_type = 'SMOOTHSTEP'
        node.inputs['From Min'].default_value = a
        node.inputs['From Max'].default_value = b
        links.new(value, node.inputs['Value'])
        return node.outputs['Result']

    def clamp01(value):
        return op('MINIMUM', op('MAXIMUM', value, 0.0), 1.0)

    x = op('ABSOLUTE', parts.outputs['X'])
    y, z = parts.outputs['Y'], parts.outputs['Z']
    # Azimuth from the front (-Y), 0 to 180 degrees on either side.
    azimuth = op('MULTIPLY', op('ARCTAN2', x, op('MULTIPLY', y, -1.0)), 180 / math.pi)
    # The line's height along the side at this point. The bulge term only
    # raises it in front of the middle (so it does not sink toward the
    # foot), and also lowers it behind, where the line opens downward.
    bulge_from, bulge_rise = LINE_STRAIGHTEN
    bulge = op('MULTIPLY', op('SUBTRACT', x, bulge_from), bulge_rise)
    behind = ramp(y, 0.0, 0.12)
    bulge = op('ADD', op('MAXIMUM', bulge, 0.0),
               op('MULTIPLY', op('MINIMUM', bulge, 0.0), behind))
    rise = op('ADD', op('MULTIPLY', op('MINIMUM', y, 0.0), LINE_RISE[0]),
              op('MULTIPLY', op('MAXIMUM', y, 0.0), LINE_RISE[1]))
    side = op('ADD', op('ADD', rise, LINE_HEIGHT), bulge)
    # The front curve, as the share t of the bend past the foot: the line's
    # height there is side * sqrt(1 - (1 - t)^2), a quarter ellipse falling
    # straight to the ground at the foot and leaving it level at the bend's
    # end.
    t = clamp01(op('DIVIDE', op('SUBTRACT', azimuth, LINE_FOOT), LINE_BEND))
    height = op('MULTIPLY', side, op('SQRT', op('SUBTRACT', 1.0, op(
        'POWER', op('SUBTRACT', 1.0, t), 2.0))))
    # Where the curve is at this point's height, as an azimuth.
    t_here = op('SUBTRACT', 1.0, op('SQRT', op('SUBTRACT', 1.0, op(
        'POWER', clamp01(op('DIVIDE', z, op('MAXIMUM', side, 0.05))), 2.0))))
    curve_azimuth = op('ADD', LINE_FOOT, op('MULTIPLY', t_here, LINE_BEND))
    radius = op('MAXIMUM', 0.05, op('SQRT', op('ADD', op('MULTIPLY', x, x),
                                                    op('MULTIPLY', y, y))))
    # Distances to the line upright (through the skin's slope: it flattens
    # toward the top, where the same height range covers more of it) and
    # across (along the skin round the body); for a straight piece of line
    # crossing both, the distance off it is their product over their
    # hypotenuse.
    steep = op('SQRT', op('MAXIMUM', 0.06, op('SUBTRACT', 1.0, op(
        'POWER', op('DIVIDE', z, BODY_H), 2.0))))
    upright = op('DIVIDE', op('ABSOLUTE', op('SUBTRACT', z, height)), steep)
    across = op('MULTIPLY', op('ABSOLUTE', op('SUBTRACT', azimuth, curve_azimuth)),
                op('MULTIPLY', radius, math.pi / 180))
    # Across only counts on the curve itself: below the line's height on
    # the side, and not past the bend's end.
    on_curve = op('MULTIPLY', ramp(op('SUBTRACT', z, side), 0.0, -0.01),
                  ramp(azimuth, LINE_FOOT + LINE_BEND + 4, LINE_FOOT + LINE_BEND))
    across = op('ADD', across, op('MULTIPLY', op('SUBTRACT', 1.0, on_curve), 10.0))
    off = op('DIVIDE', op('MULTIPLY', upright, across), op('MAXIMUM', 1e-5, op(
        'SQRT', op('ADD', op('MULTIPLY', upright, upright), op('MULTIPLY', across, across)))))
    open_back = op('MAXIMUM', op('SUBTRACT', 1.0, behind), ramp(x, *LINE_BACK_GAP))
    front_w, widest_w, back_w = LINE_HALF_WIDTH
    widest_y, narrow_y = LINE_TAPER
    width = op('SUBTRACT', op('ADD', front_w, op(
        'MULTIPLY', ramp(y, -BODY_R, widest_y), widest_w - front_w)), op(
        'MULTIPLY', ramp(y, widest_y, narrow_y), widest_w - back_w))
    links.new(op('MULTIPLY', op('MULTIPLY', ramp(op('DIVIDE', off, width), 1.0, 0.55),
                                open_back), LINE_GLOW),
              bsdf.inputs['Emission Strength'])


def add_rim(nodes, links, bsdf, out, strength):
    """A violet sheen toward the silhouette, added to the skin."""
    weight = nodes.new('ShaderNodeLayerWeight')
    weight.inputs['Blend'].default_value = 0.35
    rim = nodes.new('ShaderNodeEmission')
    rim.inputs['Color'].default_value = (0.50, 0.16, 0.95, 1)
    links.new(math_node(nodes, links, 'MULTIPLY',
                        math_node(nodes, links, 'POWER', weight.outputs['Facing'], 2.5),
                        strength),
              rim.inputs['Strength'])
    add = nodes.new('ShaderNodeAddShader')
    links.new(bsdf.outputs[0], add.inputs[0])
    links.new(rim.outputs[0], add.inputs[1])
    links.new(add.outputs[0], out.inputs['Surface'])


def eye_material(color=(0.35, 0.0, 0.0), glow=(1.0, 0.0, 0.0), strength=4.0):
    """A glossy red (or `color`) dome glowing `glow` from within: brightest
    at its middle, darker toward its rim."""
    mat = bpy.data.materials.new('Juggernaut eye')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = 0.08
    bsdf.inputs['Coat Weight'].default_value = 1.0
    bsdf.inputs['Coat Roughness'].default_value = 0.03
    bsdf.inputs['Emission Color'].default_value = (*glow, 1)
    weight = nodes.new('ShaderNodeLayerWeight')
    weight.inputs['Blend'].default_value = 0.5
    links.new(math_node(nodes, links, 'MULTIPLY', math_node(
        nodes, links, 'SUBTRACT', 1.0, weight.outputs['Facing']), strength),
              bsdf.inputs['Emission Strength'])
    return mat




def haze_material():
    """Black haze in a shell round the body: patchy noise, thickest just
    off the skin and thinning out, absorbing light (so it darkens what is
    behind it) with a faint violet glow. Nothing below the ground."""
    mat = bpy.data.materials.new('Juggernaut haze')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    out = nodes['Material Output']
    nodes.remove(nodes['Principled BSDF'])
    coords = nodes.new('ShaderNodeTexCoord')
    # Distance out from the middle, measured with the body's squareness in
    # plan so the shell follows its corners.
    parts = nodes.new('ShaderNodeSeparateXYZ')
    links.new(coords.outputs['Object'], parts.inputs[0])

    def powered(value):
        return math_node(nodes, links, 'POWER', math_node(nodes, links, 'ABSOLUTE', value),
                         PLAN_SQUARE)

    across = math_node(nodes, links, 'POWER', math_node(
        nodes, links, 'ADD', powered(parts.outputs['X']), powered(parts.outputs['Y'])),
        1 / PLAN_SQUARE)
    distance = math_node(nodes, links, 'SQRT', math_node(
        nodes, links, 'ADD', math_node(nodes, links, 'MULTIPLY', across, across),
        math_node(nodes, links, 'MULTIPLY', parts.outputs['Z'], parts.outputs['Z'])))
    length = SimpleNamespace(outputs={'Value': distance})
    inner = 1 / HAZE_SCALE

    def ramp(value, a, b):
        node = nodes.new('ShaderNodeMapRange')
        node.interpolation_type = 'SMOOTHSTEP'
        node.inputs['From Min'].default_value = a
        node.inputs['From Max'].default_value = b
        links.new(value, node.inputs['Value'])
        return node.outputs['Result']

    rise = ramp(length.outputs['Value'], inner * 0.85, inner * 1.05)
    fall = ramp(length.outputs['Value'], 1.0, inner * 1.1)
    swirl = nodes.new('ShaderNodeTexNoise')
    swirl.inputs['Scale'].default_value = 2.2
    swirl.inputs['Detail'].default_value = 4.0
    swirl.inputs['Distortion'].default_value = 0.6
    links.new(coords.outputs['Object'], swirl.inputs['Vector'])
    patchy = ramp(swirl.outputs['Fac'], 0.42, 0.68)
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(coords.outputs['Object'], split.inputs[0])
    above = math_node(nodes, links, 'GREATER_THAN', split.outputs['Z'], 0.0)
    density = math_node(nodes, links, 'MULTIPLY', math_node(
        nodes, links, 'MULTIPLY', math_node(nodes, links, 'MULTIPLY', rise, fall), patchy),
        math_node(nodes, links, 'MULTIPLY', above, HAZE_DENSITY))
    volume = nodes.new('ShaderNodeVolumePrincipled')
    volume.inputs['Color'].default_value = (0.0, 0.0, 0.0, 1)
    volume.inputs['Absorption Color'].default_value = (0.0, 0.0, 0.0, 1)
    volume.inputs['Emission Color'].default_value = (0.45, 0.12, 0.9, 1)
    links.new(density, volume.inputs['Density'])
    links.new(math_node(nodes, links, 'MULTIPLY', density, 0.015),
              volume.inputs['Emission Strength'])
    links.new(volume.outputs[0], out.inputs['Volume'])
    return mat


def new_mesh(name, vertices, faces, mat, uvs=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    if uvs:
        layer = data.uv_layers.new()
        for loop in data.loops:
            layer.data[loop.index].uv = uvs[loop.vertex_index]
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def body_surface(direction):
    """The body's surface point in `direction` (a unit vector from the
    centre of a unit sphere): a low block with rounded corners and
    shoulders (superellipses in plan and in profile) on a rounded, nearly
    flat bottom, rippled by noise and slow horizontal bands."""
    x, y, z = direction
    flat = math.hypot(x, y)
    if flat > 1e-6:
        c, s = abs(x) / flat, abs(y) / flat
        plan = (c ** PLAN_SQUARE + s ** PLAN_SQUARE) ** (-1 / PLAN_SQUARE)
    else:
        plan = 1.0
    if z >= 0:
        q = PROFILE_SQUARE
        stretch = (flat ** q + z ** q) ** (-1 / q)
        height = BOTTOM_H + (BODY_H - BOTTOM_H) * z * stretch
        across = BODY_R * flat * stretch
    else:
        height = BOTTOM_H * (1 + z) ** 0.5
        across = BODY_R * flat * (1 - 0.25 * z * z)
    across *= plan / flat if flat > 1e-6 else 0.0
    point = Vector((x * across, y * across, height))
    ripple = sum(amp * noise.noise(direction * scale + Vector((3.1, 1.7, 0.4)))
                 for scale, amp in RIPPLES)
    band = BANDS[1] * math.sin(z * BANDS[0] + 2.5 * noise.noise(direction * 1.2))
    # Keep the ground line flat: no ripple on the underside.
    fade = min(1.0, max(0.0, (z + 0.2) / 0.4))
    outward = Vector((x, y, max(z, 0.0) * 0.6)).normalized()
    return point + outward * (ripple + band) * fade


def body(mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=1.0)
    obj = bpy.context.object
    obj.name = 'Juggernaut body'
    for v in obj.data.vertices:
        v.co = body_surface(v.co.normalized())
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    return obj


def skin_point(skin, azimuth, rise, tilt=0.15):
    """Where a ray from the body's middle at `rise` of its height, toward
    `azimuth` from the front, meets the skin: (point, normal)."""
    a = math.radians(azimuth)
    origin = Vector((0, 0, BODY_H * rise))
    aim = Vector((math.sin(a), -math.cos(a), tilt))
    hit, point, normal, _ = skin.ray_cast(origin + aim * 3, -aim)
    if not hit:
        raise RuntimeError('eye ray missed the body')
    return point, normal


def dome(name, point, normal, radius, flatten, sink, mat, oval=(1.0, 1.0)):
    """A smooth dome of `radius`, flattened along `normal`, stretched by
    `oval` (across, up), and pressed `sink` of its radius into the surface
    at `point`."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=radius)
    obj = bpy.context.object
    obj.name = name
    for v in obj.data.vertices:
        v.co.x *= oval[0]
        v.co.y *= oval[1]
        v.co.z *= flatten
    # Local z along the normal, local x along the image's x as far as the
    # surface allows, so local y (an oval's length) stands upright in the
    # image of the front facing.
    across = Vector((1, 0, 0)) - normal * normal.x
    if across.length < 1e-6:
        across = Vector((0, 1, 0))
    across.normalize()
    obj.rotation_euler = Matrix((across, normal.cross(across), normal)).transposed().to_euler()
    obj.location = point - normal * radius * sink
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    return obj


def eyes(skin, mat):
    """Glossy domes set into the skin where rays from the body's middle at
    each eye's height meet it, each pressed a little into the surface."""
    return [dome('Juggernaut eye', *skin_point(skin, azimuth, rise), radius, 0.75, 0.25, mat)
            for azimuth, rise, radius in EYES]


def mini_eyes(skin):
    """The Mini's two glossy orange eyes, tall ovals glowing softly from
    within, set high and tilted toward the camera so they show mid-face."""
    mat = eye_material(color=(0.60, 0.13, 0.0), glow=(1.0, 0.22, 0.0), strength=1.4)
    return [dome('Juggernaut eye', *skin_point(skin, azimuth, rise, tilt=0.45), radius,
                 0.55, 0.15, mat, oval=EYE_OVAL)
            for azimuth, rise, radius in EYES]


def haze(mat):
    """The volume the haze fills: a box round the body, centred on its
    ground origin (its lower half, below the ground, stays clear). The
    material thins the haze out to nothing before the box's faces."""
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    obj = bpy.context.object
    obj.name = 'Juggernaut haze'
    obj.scale = (BODY_R * HAZE_SCALE, BODY_R * HAZE_SCALE, BODY_H * HAZE_SCALE)
    obj.data.materials.append(mat)
    obj.visible_shadow = False
    return [obj]


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = False
    scene.cycles.sample_clamp_indirect = 2.0
    scene.cycles.transparent_max_bounces = 32
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'Medium High Contrast'
    scene.render.film_transparent = True
    world = bpy.data.worlds.new('Night studio')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.06, 0.08, 1)
    scene.world = world

    skin = body(skin_material())
    bpy.context.view_layer.update()
    if MINI:
        eye_parts, haze_parts = mini_eyes(skin), []
        # Only a soft violet glow from under the body.
        inner_lights = (((0, 0, 0.03), 1.2, (0.6, 0.25, 1.0)),)
    else:
        eye_parts = eyes(skin, eye_material())
        haze_parts = haze(haze_material())
        # Violet light glowing out from under the body, and a faint red glow
        # before the eyes.
        inner_lights = (((0, 0, 0.05), 6.0, (0.6, 0.25, 1.0)),
                        ((0, -BODY_R - 0.15, BODY_H * 0.55), 0.6, (1.0, 0.1, 0.05)))
    lights = []
    for location, energy, color in inner_lights:
        bpy.ops.object.light_add(type='POINT', location=location)
        light = bpy.context.object
        light.data.energy, light.data.color = energy, color
        light.data.shadow_soft_size = 0.2
        lights.append(light)

    model = [skin, *eye_parts, *haze_parts, *lights]
    if MINI:
        bpy.context.view_layer.update()
        for obj in model:
            obj.matrix_world = Matrix.Scale(MINI_SCALE, 4) @ obj.matrix_world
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

    # Ink outline on the body only; the eyes and haze stay soft.
    scene.render.use_freestyle = True
    settings = scene.view_layers[0].freestyle_settings
    lines = settings.linesets[0] if settings.linesets else settings.linesets.new('Outline')
    # The haze volume's mesh surrounds the body, so the body has no external
    # contour and would be hidden by it: take the body's silhouette instead,
    # whatever its visibility.
    lines.select_silhouette = True
    lines.select_border = lines.select_external_contour = False
    lines.select_crease = False
    lines.select_by_visibility = False
    lines.select_by_collection = True
    outlined = bpy.data.collections.new('Outlined')
    scene.collection.children.link(outlined)
    for owner in skin.users_collection:
        owner.objects.unlink(skin)
    outlined.objects.link(skin)
    lines.collection = outlined
    lines.linestyle = bpy.data.linestyles.new('Ink outline')
    lines.linestyle.color = (0.04, 0.05, 0.07)
    lines.linestyle.thickness = 4.0
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    return scene, model, lights


def reach(model, turn):
    """How far the model turned by `turn` reaches past the 2x2 footprint:
    (under, overhang, past each side), in cells."""
    points = [turn @ obj.matrix_world @ v.co for obj in model
              if obj.type == 'MESH' and obj.name != 'Juggernaut haze'
              for v in obj.data.vertices]
    if not MINI:
        points += [turn @ point for point in haze_reach()]
    ups = [p.y * math.sin(ELEVATION) + p.z * math.cos(ELEVATION) for p in points]
    half = FOOTPRINT / 2 * CELL_UP
    margin = 0.03
    under = math.ceil(max(0.0, (-half - min(ups)) / CELL_UP + margin) * 20) / 20
    overhang = math.ceil(max(0.0, (max(ups) - half) / CELL_UP + margin) * 20) / 20
    side = max(abs(p.x) for p in points) / CELL_W - FOOTPRINT / 2
    return under, overhang, side


def haze_reach():
    """Points round where the haze thins to nothing (haze_material's
    distance 1, above the ground), in place of its box's corners."""
    width, height = BODY_R * HAZE_SCALE, BODY_H * HAZE_SCALE
    points = []
    for i in range(72):
        a = 2 * math.pi * i / 72
        c, s = math.cos(a), math.sin(a)
        plan = (abs(c) ** PLAN_SQUARE + abs(s) ** PLAN_SQUARE) ** (-1 / PLAN_SQUARE)
        for j in range(13):
            e = math.pi / 2 * j / 12
            out, up = math.cos(e) * plan, math.sin(e)
            points.append(Vector((c * out * width, s * out * width, up * height)))
    return points


def render(scene, model, lights, facing, under, overhang):
    turn = Matrix.Rotation(math.radians(FACINGS[facing]), 4, 'Z')
    originals = {obj: obj.matrix_world.copy() for obj in model}
    for obj in model:
        obj.matrix_world = turn @ originals[obj]
    scene.render.resolution_x = round(CELL_PIXELS[0] * CELLS)
    scene.render.resolution_y = round(CELL_PIXELS[1] * (under + FOOTPRINT + overhang))
    height = CELL_UP * (under + FOOTPRINT + overhang)
    # The image's bottom is UNDER cells below the footprint's south edge.
    frame_centre = IMAGE_UP * (height / 2 - (under + FOOTPRINT / 2) * CELL_UP)
    for obj in [o for o in scene.objects if o.type == 'CAMERA']:
        bpy.data.objects.remove(obj)
    bpy.ops.object.camera_add(location=frame_centre - VIEW * 20)
    camera = bpy.context.object
    camera.rotation_euler = VIEW.to_track_quat('-Z', 'Y').to_euler()
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = max(height, CELL_W * CELLS)
    scene.camera = camera

    lit_path = OUT / f'{NAME}-{facing}.png'
    scene.render.filepath = str(lit_path)
    bpy.ops.render.render(write_still=True)
    if not QUICK:
        render_light_layer(scene, lights, lit_path, OUT / f'{NAME}-{facing}-light.png')
    for obj in model:
        obj.matrix_world = originals[obj]


def render_light_layer(scene, lights, lit_path, light_path):
    """Again with the inner lights out and the glowing surfaces black, for
    the light layer (see light_layer.py)."""
    energies = [light.data.energy for light in lights]
    saved = []
    for light in lights:
        light.data.energy = 0.0
    for mat in bpy.data.materials:
        for node in mat.node_tree.nodes:
            if node.type == 'EMISSION' or (node.type in ('BSDF_PRINCIPLED',
                                                         'PRINCIPLED_VOLUME')
                                           and mat.name.startswith('Juggernaut')):
                socket = node.inputs['Strength' if node.type == 'EMISSION'
                                     else 'Emission Strength']
                saved.append((mat, socket, [link.from_socket for link in socket.links],
                              socket.default_value))
                for link in list(socket.links):
                    mat.node_tree.links.remove(link)
                socket.default_value = 0.0
    unlit_path = lit_path.with_name(lit_path.stem + '-unlit.png')
    scene.render.filepath = str(unlit_path)
    bpy.ops.render.render(write_still=True)
    write_light_layer(lit_path, unlit_path, light_path)
    unlit_path.unlink()
    for light, energy in zip(lights, energies):
        light.data.energy = energy
    for mat, socket, sources, value in saved:
        socket.default_value = value
        for source in sources:
            mat.node_tree.links.new(source, socket)


scene, model, lights = build()
bpy.context.view_layer.update()
if SAVE_BLEND:
    collection = bpy.data.collections.new(f'Character {NAME} {NAME.upper()}')
    scene.collection.children.link(collection)
    for obj in model:
        for owner in list(obj.users_collection):
            owner.objects.unlink(obj)
        collection.objects.link(obj)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'heroic' / f'{NAME}.blend'))
    sys.exit(0)
reaches = [reach(model, Matrix.Rotation(math.radians(a), 4, 'Z')) for a in FACINGS.values()]
UNDER = max(r[0] for r in reaches)
OVERHANG = max(r[1] for r in reaches)
# The canvas is as wide as the furthest side reach, in steps of 0.1 cell.
CELLS = FOOTPRINT + math.ceil(2 * max(r[2] for r in reaches) * 10) / 10
print(f'{NAME}: under {UNDER}, overhang {OVERHANG}, {CELLS} cells wide')
for name in FACINGS:
    render(scene, model, lights, name, UNDER, OVERHANG)
(OUT / f'{NAME}.json').write_text(json.dumps({'cells': CELLS, 'under': UNDER,
                                                 'overhang': OVERHANG}) + '\n')
