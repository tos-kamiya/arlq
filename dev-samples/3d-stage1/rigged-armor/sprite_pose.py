"""Pose the low head-to-body rig as a top-down sprite figure.

Shared by render-chibi-sprites.py (previews of the rig on its own) and
../build-heroic.py (the player in the heroic scenes the game sprites are
exported from). For a sample pose and facing the figure is turned about its
feet, then the whole body leans back a little about the feet and the head
tilts back further at the neck, so the face reads from the 60-degree camera.
Both are rigid turns about the screen's horizontal axis, applied to baked
copies of the evaluated meshes, so the rig itself is left unchanged. The
collapsed pose is laid out by the rig (head toward screen lower right) and
baked unleaned and without a sword.
"""
import math
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
CHIBI_BLEND = HERE / 'hero-rig-chibi.blend'
BODY_LEAN, HEAD_TILT = 0.1, 0.3    # radians, back from the camera
FACINGS = {'down': 0, 'left': -80, 'right': 80, 'up': 180}    # turn in degrees
SAMURAI_FACINGS = {**FACINGS, 'left': -90, 'right': 90}
POSE_FRAMES = {'rest': 1, 'guard': 40, 'step': 80, 'collapsed': 120}
WALK_POSES = ('rest', 'walk-right', 'walk-left')
# The sword in the right hand: the parts whose names start with each prefix.
SWORDS = {'own': 'Sword ', 'chimera': 'Chimera sword ', 'cursed': 'Cursed sword ',
          'blessed': 'Blessed sword '}


def show_sword(objects, sword):
    """Show the named sword's parts and hide the others (None hides all)."""
    for obj in objects:
        for name, prefix in SWORDS.items():
            if obj.name.startswith(prefix):
                obj.hide_render = obj.hide_viewport = name != sword


def figure_parts(scene, rig):
    """The rig's mesh parts that render: armor, cape and the shown sword."""
    return [o for o in scene.objects if o.type == 'MESH' and o.parent == rig and not o.hide_render]


def standing_extent(scene, rig, parts):
    """Lowest and highest points of the standing figure (rest pose, no sword)."""
    scene.frame_set(POSE_FRAMES['rest'])
    rig.rotation_euler.z = 0
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    heights = []
    for part in parts:
        if part.name.startswith(tuple(SWORDS.values())):
            continue
        evaluated = part.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        heights += [(evaluated.matrix_world @ v.co).z for v in mesh.vertices]
        evaluated.to_mesh_clear()
    return min(heights), max(heights)


def apply_walk_pose(rig, lead):
    """Set one of the two walk poses on top of the standing frame."""
    trail = 'L' if lead == 'R' else 'R'
    bones = rig.pose.bones
    for side, thigh, shin, foot, arm in (
        (lead, 44, -24, -20, -16),
        (trail, -15, -1, 50, 20),
    ):
        for joint, angle in (
            ('thigh', thigh), ('shin', shin), ('foot', foot)
        ):
            bones[f'{joint}.{side}'].rotation_euler.x = math.radians(angle)
        if side == 'L':
            bones['upper_arm.L'].rotation_euler.x = math.radians(arm)
    bones['forearm.L'].rotation_euler.x = math.radians(12)
    # Let the hem swing away from the leading leg so it reads from behind.
    sway = 1 if lead == 'R' else -1
    for chain in 'LCR':
        for section, angle in ((2, 7), (3, 10), (4, 6)):
            cape = bones[f'cape.{chain}.{section}']
            cape.rotation_euler.x = math.radians(-3)
            cape.rotation_euler.z = math.radians(-sway * angle)
    # Lower the body for the step while keeping the sword arm at its rest
    # height. The standing frame supplies all its joint angles.
    for name, dz in (('root', -.025), ('clavicle.R', .025)):
        bone = bones[name]
        bone.location += bone.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, dz))


def apply_kneeling_pose(scene, rig, parts, floor, thigh_angle=35):
    """Kneel with both hands on the floor and the cape falling over the back."""
    rotations = {
        'waist': (48, 0, 0), 'chest': (18, 0, 0),
        'neck': (25, 0, 0), 'head': (18, 0, 0),
        'thigh.L': (thigh_angle, 0, 0), 'thigh.R': (thigh_angle, 0, 0),
        'shin.L': (-140, 0, 0), 'shin.R': (-140, 0, 0),
        'foot.L': (35, 0, 0), 'foot.R': (35, 0, 0),
        'upper_arm.L': (65, 0, 8), 'upper_arm.R': (65, 0, -8),
        'forearm.L': (5, 0, 0), 'forearm.R': (5, 0, 0),
        **{f'cape.{side}.{segment}': (angle, 0, 0) for side in 'LCR'
           for segment, angle in ((1, 0), (2, 35), (3, 20), (4, 10))},
    }
    for name, angles in rotations.items():
        rig.pose.bones[name].rotation_euler = tuple(math.radians(v) for v in angles)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    heights = []
    for part in parts:
        if part.name.startswith(('Cape', *SWORDS.values())):
            continue
        evaluated = part.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        heights.extend((evaluated.matrix_world @ vertex.co).z for vertex in mesh.vertices)
        evaluated.to_mesh_clear()
    rig.pose.bones['root'].location.y += floor - min(heights)


def bake(scene, rig, parts, pose, facing, floor, place=Matrix.Identity(4), *,
         kneeling_thigh_angle=35, facings=FACINGS):
    """Baked mesh copies of the posed, turned and leaned figure, each with its
    world shape in its mesh, transformed by `place` (applied last)."""
    collapsed = pose == 'collapsed'
    kneeling = pose == 'kneeling'
    rig.rotation_euler.z = (math.radians(45) if kneeling else
                            0 if collapsed else math.radians(facings[facing]))
    scene.frame_set(POSE_FRAMES['rest' if pose in WALK_POSES or kneeling else pose])
    if kneeling:
        apply_kneeling_pose(scene, rig, parts, floor, kneeling_thigh_angle)
    clavicle = rig.pose.bones['clavicle.R']
    shoulder_location = clavicle.location.copy()
    if pose in WALK_POSES[1:]:
        apply_walk_pose(rig, 'R' if pose == 'walk-right' else 'L')
    if facing == 'left' and pose in WALK_POSES:
        # Show the blade beyond the silhouette on the side where each
        # sword is easiest to see, using the same grip throughout the gait.
        long_sword = any(part.name.startswith((SWORDS['chimera'], SWORDS['cursed']))
                         for part in parts)
        upper_arm, forearm = (20, 14) if long_sword else (-16, 30)
        rig.pose.bones['upper_arm.R'].rotation_euler.x = math.radians(upper_arm)
        rig.pose.bones['forearm.R'].rotation_euler.x = math.radians(forearm)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    feet = Vector((0, 0, floor))
    body = (Matrix.Identity(4) if collapsed or kneeling else
            Matrix.Translation(feet) @ Matrix.Rotation(-BODY_LEAN, 4, 'X') @ Matrix.Translation(-feet))
    neck = body @ (rig.matrix_world @ rig.pose.bones['head'].head)
    head = body if collapsed or kneeling else (Matrix.Translation(neck) @ Matrix.Rotation(-HEAD_TILT, 4, 'X')
                                   @ Matrix.Translation(-neck) @ body)
    copies, still = [], {}
    for part in parts:
        if (collapsed or kneeling) and part.name.startswith(tuple(SWORDS.values())):
            continue
        evaluated = part.evaluated_get(depsgraph)
        mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True,
                                               depsgraph=depsgraph)
        on_head = part.parent_type == 'BONE' and part.parent_bone == 'head'
        mesh.transform(place @ (head if on_head else body) @ evaluated.matrix_world)
        # Materials keyed per pose (the visor dims while collapsed) are
        # replaced with still copies holding this pose's values, so the
        # copies look the same rendered at any frame.
        for index, material in enumerate(mesh.materials):
            if material and material.node_tree and material.node_tree.animation_data:
                if material.name not in still:
                    still[material.name] = material.copy()
                    still[material.name].node_tree.animation_data_clear()
                mesh.materials[index] = still[material.name]
        copy = bpy.data.objects.new(part.name + ' sprite', mesh)
        scene.collection.objects.link(copy)
        copies.append(copy)
    clavicle.location = shoulder_location
    return copies


# Height of the player before its sprite size (SIZES['@'] in
# ../build-heroic.py) is applied; the chibi figure is scaled to it: 1.05
# times the previous player model's 1.33, a little larger on screen.
HEROIC_PLAYER_HEIGHT = 1.33 * 1.05
HEROIC_PLAYER_SIZE = 1.42
# The heroic scenes' sword states.
HEROIC_SWORDS = {None: 'own', 'c': 'chimera', 'C': 'cursed', 'blessed': 'blessed'}


def heroic_player(x, y, sword=None, facing='down', collapsed=False, *, pose='rest'):
    """Build the player for ../build-heroic.py: bring in the chibi rig, pose
    it, bake the sprite figure standing on the floor at (x, y) at the heroic
    player's height, and remove the rig again."""
    scene = bpy.context.scene
    with bpy.data.libraries.load(str(CHIBI_BLEND)) as (source, loaded):
        loaded.objects = list(source.objects)
    rig = next(o for o in loaded.objects if o.type == 'ARMATURE')
    kept = [o for o in loaded.objects if o is rig or o.parent == rig
            or o.name.startswith('Cape drape target')]
    for obj in kept:
        scene.collection.objects.link(obj)
    show_sword(kept, None if collapsed or pose == 'kneeling' else HEROIC_SWORDS[sword])
    parts = figure_parts(scene, rig)
    floor, top = standing_extent(scene, rig, parts)
    scale = HEROIC_PLAYER_HEIGHT / (top - floor)
    place = (Matrix.Translation((x, y, 0)) @ Matrix.Scale(scale, 4)
             @ Matrix.Translation((0, 0, -floor)))
    copies = bake(scene, rig, parts, 'collapsed' if collapsed else pose, facing, floor, place)
    scene.frame_set(1)
    for obj in loaded.objects:
        if obj is not None:
            bpy.data.objects.remove(obj)
    return copies
