"""The Stage 8 rubble for the sprite GUI: what is left of a wall or a
barricade the Juggernaut broke through (`:` in the terminal).

Run with: blender --factory-startup --background --threads 4 --python dev-samples/3d-stage1/build-rubble.py [-- --quick]

One look serves both walls and barricades: whitish, concrete-like broken
chunks scattered over the cell, a few large and more small, with grit
between them over a thin pale dust. Each chunk is a box with corners cut
off by a few random planes, so it has the flat faces and sharp edges of
broken concrete, and a fine pitted surface. The cell is passable floor, so
the chunks stay low.

It is drawn like the rocks fallen from a pit (build-pit.py): the walls'
60-degree orthographic camera, one world unit per cell width, on a canvas
that covers the cell, SIDE cells past each side and OVERHANG cells north of
it. Unlike those rocks it is meant to be drawn untinted, so its colour is
the concrete's own. The Juggernaut breaks two cells side by side at once,
so two scatterings (VARIANTS) are written; cell (x, y) can take
'ab'[(x + y) % 2].

Writes to OUT (RUBBLE_OUT in the environment, else
src/arlq/assets/rubble):
  rubble-{a,b}.png

With --quick, fewer samples (for trying the look).
"""
from pathlib import Path
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
QUICK = '--quick' in ARGS
ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get('RUBBLE_OUT',
                          ROOT.parents[1] / 'src' / 'arlq' / 'assets' / 'rubble'))
OUT.mkdir(parents=True, exist_ok=True)

# The pit's canvas (see build-pit.py): the cell is CELL_W units wide,
# centred on x = 0, and spans y = 0 (south) to DEPTH on the ground.
CELL_PIXELS = (300, 400)
UNIT_PIXELS = 300
CELL_W = CELL_PIXELS[0] / UNIT_PIXELS
SIDE, OVERHANG = 0.25, 0.25
WIDTH = round(CELL_PIXELS[0] * (1 + 2 * SIDE))
HEIGHT = round(CELL_PIXELS[1] * (1 + OVERHANG))
ELEVATION = math.radians(60)
CELL_UP = CELL_PIXELS[1] / UNIT_PIXELS
DEPTH = CELL_UP / math.sin(ELEVATION)
SAMPLES = 32 if QUICK else 128

# Chunks: (x as a fraction of the cell's width from its centre, y as a
# fraction of its depth from the south edge, size). The large ones keep to
# the middle; GRIT small bits are scattered round them.
CHUNKS = ((-0.12, 0.42, 0.28), (0.18, 0.60, 0.24), (0.14, 0.24, 0.20),
          (-0.20, 0.74, 0.17), (-0.28, 0.20, 0.14), (0.30, 0.40, 0.13))
GRIT = (10, 0.05, 0.09)
# Cuts per chunk, how flat the chunks lie, and how far they may tilt.
CUTS, FLAT, TILT = 3, 0.42, math.radians(14)
# Whitish concrete: the chunks' two shades and the dust's.
CONCRETE = ((0.66, 0.63, 0.58), (0.82, 0.79, 0.74))
DUST = (0.72, 0.69, 0.64)
VARIANTS = {'a': 5, 'b': 17}


def concrete_material():
    """Rough whitish concrete, each chunk a shade of its own between
    CONCRETE's two, with fine pits and a little mottling."""
    mat = bpy.data.materials.new('Concrete')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.95
    info = nodes.new('ShaderNodeObjectInfo')
    shade = nodes.new('ShaderNodeValToRGB')
    shade.color_ramp.elements[0].color = (*CONCRETE[0], 1)
    shade.color_ramp.elements[1].color = (*CONCRETE[1], 1)
    links.new(info.outputs['Random'], shade.inputs['Fac'])
    coords = nodes.new('ShaderNodeTexCoord')
    mottle = nodes.new('ShaderNodeTexNoise')
    mottle.inputs['Scale'].default_value = 12.0
    mottle.inputs['Detail'].default_value = 3.0
    links.new(coords.outputs['Object'], mottle.inputs['Vector'])
    mix = nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs['Factor'].default_value = 0.25
    links.new(shade.outputs['Color'], mix.inputs['A'])
    links.new(mottle.outputs['Color'], mix.inputs['B'])
    links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])
    pits = nodes.new('ShaderNodeTexNoise')
    pits.inputs['Scale'].default_value = 70.0
    pits.inputs['Detail'].default_value = 6.0
    links.new(coords.outputs['Object'], pits.inputs['Vector'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.4
    bump.inputs['Distance'].default_value = 0.01
    links.new(pits.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def dust_material():
    """A thin pale dust over the floor: opaque nowhere, thickest in the
    middle of the cell and patchy, fading out before the cell's edges."""
    mat = bpy.data.materials.new('Dust')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    out = nodes['Material Output']
    nodes.remove(nodes['Principled BSDF'])
    diffuse = nodes.new('ShaderNodeBsdfDiffuse')
    diffuse.inputs['Color'].default_value = (*DUST, 1)
    clear = nodes.new('ShaderNodeBsdfTransparent')
    coords = nodes.new('ShaderNodeTexCoord')
    # The plane spans -0.5..0.5: doubled, the gradient fades to nothing
    # at its edges.
    doubled = nodes.new('ShaderNodeVectorMath')
    doubled.operation = 'SCALE'
    doubled.inputs['Scale'].default_value = 2.0
    links.new(coords.outputs['Object'], doubled.inputs[0])
    gradient = nodes.new('ShaderNodeTexGradient')
    gradient.gradient_type = 'SPHERICAL'
    links.new(doubled.outputs[0], gradient.inputs['Vector'])
    patch = nodes.new('ShaderNodeTexNoise')
    patch.inputs['Scale'].default_value = 5.0
    patch.inputs['Detail'].default_value = 4.0
    links.new(coords.outputs['Object'], patch.inputs['Vector'])
    amount = nodes.new('ShaderNodeMath')
    amount.operation = 'MULTIPLY'
    links.new(gradient.outputs['Fac'], amount.inputs[0])
    links.new(patch.outputs['Fac'], amount.inputs[1])
    opacity = nodes.new('ShaderNodeMath')
    opacity.operation = 'MULTIPLY'
    opacity.inputs[1].default_value = 1.1
    opacity.use_clamp = True
    links.new(amount.outputs[0], opacity.inputs[0])
    mix = nodes.new('ShaderNodeMixShader')
    links.new(opacity.outputs[0], mix.inputs['Fac'])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(diffuse.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs['Surface'])
    return mat


def chunk(name, rng, location, size, mat):
    """A broken chunk: a box with CUTS corners sliced off by random planes,
    lying flat, turned and tilted a little."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for _ in range(CUTS):
        normal = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
        normal.normalize()
        point = normal * rng.uniform(0.25, 0.42)
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        result = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=point, plane_no=normal,
                                        clear_outer=True)
        edges = [e for e in result['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            bmesh.ops.edgeloop_fill(bm, edges=edges)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.scale = (size * rng.uniform(1.0, 1.4), size * rng.uniform(0.8, 1.1),
                 size * FLAT * rng.uniform(0.8, 1.2))
    obj.rotation_euler = (rng.uniform(-TILT, TILT), rng.uniform(-TILT, TILT),
                          rng.uniform(0, 2 * math.pi))
    # Rest on the ground: sunk a little so no chunk floats.
    obj.location = (location[0], location[1], obj.scale.z * 0.3)
    bevel = obj.modifiers.new('Chipped edges', 'BEVEL')
    bevel.width = 0.006
    return obj


def scatter(rng, concrete, dust):
    parts = []
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, DEPTH / 2, 0.002))
    floor = bpy.context.object
    floor.name = 'Dust'
    floor.scale = (CELL_W * 0.95, DEPTH * 0.9, 1)
    floor.data.materials.append(dust)
    floor.visible_shadow = False
    parts.append(floor)
    for n, (x, y, size) in enumerate(CHUNKS):
        location = (CELL_W * x + rng.uniform(-0.05, 0.05), DEPTH * y + rng.uniform(-0.06, 0.06))
        parts.append(chunk('Chunk %d' % n, rng, location, size * rng.uniform(0.85, 1.15),
                           concrete))
    count, small, large = GRIT
    for n in range(count):
        location = (CELL_W * rng.uniform(-0.42, 0.42), DEPTH * rng.uniform(0.1, 0.85))
        parts.append(chunk('Grit %d' % n, rng, location, rng.uniform(small, large), concrete))
    return parts


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
scene.cycles.sample_clamp_indirect = 2.0
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'Medium High Contrast'
scene.render.resolution_x, scene.render.resolution_y = WIDTH, HEIGHT
scene.render.film_transparent = True
world = bpy.data.worlds.new('Night studio')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.06, 0.08, 1)
scene.world = world

# The pit's lights: the key light above and slightly behind the cell.
for pos, power, size, color in [((-3, 3, 9), 420, 5, (1.0, 0.93, 0.85)),
                                 ((6, -3, 4), 120, 6, (0.6, 0.75, 1.0)),
                                 ((-6, 6, 4), 300, 3, (0.55, 0.8, 1.0)),
                                 ((6, 6, 4), 300, 3, (1.0, 0.7, 0.9))]:
    bpy.ops.object.light_add(type='AREA', location=pos)
    light = bpy.context.object
    light.data.energy, light.data.size, light.data.color = power, size, color
    light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat(
        '-Z', 'Y').to_euler()

# Frame the canvas from the cell's south edge on the ground (image-plane
# up = 0) to OVERHANG cells above its north edge, SIDE cells past each side.
height = CELL_UP * (1 + OVERHANG)
view = Vector((0, math.cos(ELEVATION), -math.sin(ELEVATION)))
image_up = Vector((0, math.sin(ELEVATION), math.cos(ELEVATION)))
bpy.ops.object.camera_add(location=image_up * (height / 2) - view * 20)
camera = bpy.context.object
camera.rotation_euler = view.to_track_quat('-Z', 'Y').to_euler()
camera.data.type = 'ORTHO'
camera.data.ortho_scale = max(height, CELL_W * (1 + 2 * SIDE))
scene.camera = camera

# A thin ink outline round the chunks, so they read on the floor; the dust
# has none. The dust lies behind every chunk, so they have no external
# contour: their silhouettes are drawn instead.
scene.render.use_freestyle = True
settings = scene.view_layers[0].freestyle_settings
lines = settings.linesets[0] if settings.linesets else settings.linesets.new('Outline')
lines.select_silhouette = True
lines.select_border = lines.select_external_contour = False
lines.select_crease = False
lines.select_by_collection = True
outlined = bpy.data.collections.new('Outlined')
scene.collection.children.link(outlined)
lines.collection = outlined
lines.linestyle = bpy.data.linestyles.new('Ink outline')
lines.linestyle.color = (0.04, 0.05, 0.07)
lines.linestyle.thickness = 3.0
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'

concrete, dust = concrete_material(), dust_material()
for name, seed in VARIANTS.items():
    parts = scatter(random.Random(seed), concrete, dust)
    for obj in parts:
        if obj.name != 'Dust':
            for owner in obj.users_collection:
                owner.objects.unlink(obj)
            outlined.objects.link(obj)
    scene.render.filepath = str(OUT / f'rubble-{name}.png')
    bpy.ops.render.render(write_still=True)
    for obj in parts:
        bpy.data.objects.remove(obj)
