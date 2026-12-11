"""Export the heroic character models as cropped transparent 60-degree PNGs.

`-- --only n o` re-exports just the listed characters.
`-- --player-walk` re-exports all player walk poses.
"""
from pathlib import Path
import math
import os
import sys
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from heroic_groups import MEMBER_MODELS, blend_path, group_of
sys.path.insert(0, str(ROOT / 'rigged-armor'))
from sprite_pose import HEROIC_PLAYER_SIZE, heroic_player
from robot_iris import EXPRESSIONS as IRIS_EXPRESSIONS, show_expression

# CHARACTERS_OUT writes the sprites elsewhere (to try a model out).
OUT = Path(os.environ.get('CHARACTERS_OUT', ROOT.parents[1] / 'src' / 'arlq' / 'assets' / 'characters'))
OUT.mkdir(parents=True, exist_ok=True)
RATION_OUT = ROOT.parents[1] / 'src' / 'arlq' / 'assets' / 'rations'
RATION_OUT.mkdir(parents=True, exist_ok=True)
models = [('a', 'amoeba', (-2, 1.5)), ('A', 'rare-amoeba', (2, 1.5)),
          ('b', 'bison', (-2, -1.5)), ('d', 'comodo-dragon', (2, -1.5)),
          ('@', 'player', (0, 0)), ('@c', 'player-sword', (0, 0)),
          ('@C', 'player-cursed-sword', (0, 0)), ('@K', 'player-blessed', (0, 0)),
          ('@_', 'player-collapsed', (0, 0))]
# The player turned up, left and right in each sword state, e.g. '@c<' is
# player-sword-left.png.
player_swords = (('@', 'player', None), ('@c', 'player-sword', 'c'),
                 ('@C', 'player-cursed-sword', 'C'), ('@K', 'player-blessed', 'blessed'))
models += [(char + suffix, name + '-' + facing, (0, 0))
           for char, name, _ in player_swords
           for facing, suffix in (('up', '^'), ('left', '<'), ('right', '>'))]
walk_models = {
    f'{char}-{facing}-{pose}': (f'{name}-{facing}-{pose}', sword, facing, pose)
    for char, name, sword in player_swords
    for facing in ('down', 'up', 'left', 'right')
    for pose in ('walk-right', 'walk-left')
}
models += [(char, name, (0, 0)) for char, (name, _, _, _) in walk_models.items()]
models.append(('@-kneeling', 'player-kneeling', (0, 0)))
# Resolve both side facings from the rig, including the standing sprite.
player_poses = {'@-kneeling': ('player-kneeling', None, 'down', 'kneeling'), **walk_models, **{
    char + suffix: (name + '-' + facing, sword, facing, 'rest')
    for char, name, sword in player_swords
    for facing, suffix in (('left', '<'), ('right', '>'))
}}
models += [('c', 'chimera', (0, 0)), ('T', 'treasure', (0, 0)), ('T-toy', 'treasure-toy', (0, 0)), ('M', 'mimic', (0, 0)),
           ('D', 'dragon', (0, 0)), ('l', 'loop-watch', (0, 0)), ('n', 'nomicon', (0, 0)), ('o', 'ocular', (0, 0)),
           ('C', 'rare-chimera', (0, 0)), ('F', 'fire-drake', (0, 0)), ('f', 'flame-cobra', (0, 0)),
           ("'", 'mark-rank2', (0, 0)), ('"', 'mark-rank3', (0, 0)),
           ('g', 'golem', (0, 0)), ('B', 'buffalo', (0, 0)), ('h', 'hurlhorn', (0, 0)), ('shard', 'core-shard', (0, 0)),
           *[(f'shard{k}', f'core-shard-{k}', (0, 0)) for k in range(1, 6)], ('m', 'spore', (0, 0)), ('k', 'marksman', (0, 0)), ('V', 'vortex', (0, 0)), ('w', 'wyrm', (0, 0)), ('W', 'dread-wyrm', (0, 0)), ('e', 'erebus', (0, 0)), ('E', 'rare-erebus', (0, 0)),
           ('X', 'caltrop-plant', (0, 0)), ('i', 'ivy', (0, 0)), ('p', 'pegasus', (0, 0)),
           ('H', 'high-elf', (0, 0)), ('I', 'isolated-elf', (0, 0)),
           ('J', 'javelin-elf', (0, 0)), ('K', 'collector-elf', (0, 0)),
           ('L', 'lifebringer-elf', (0, 0)), ('S', 'sylvan-elf', (0, 0)),
           ('rock', 'golem-rock', (0, 0)),
           ('?', 'unknown-question', (0, 0)), ('!', 'unknown-exclamation', (0, 0)),
           ('&', 'unknown-ampersand', (0, 0)),
           *[(model, model, (0, 0)) for model in MEMBER_MODELS],
           # The Stage 9 wounded Knight, lying on its back.
           *[(f'knight-wounded-{tone}', f'knight-wounded-{tone}', (0, 0)) for tone in 'lmd'],
           ('cat', 'yawning-cat', (0, 0)),
           # The Stage 8 researcher of the intro skit.
           ('researcher', 'researcher', (0, 0)),
           *[(f'researcher-{facing}', f'researcher-{facing}', (0, 0))
             for facing in ('left', 'right', 'up')],
           # Iris in every expression: robot-iris.png (neutral) and
           # robot-iris-<expression>.png, from the one model.
           *[('iris' if expr == 'neutral' else 'iris-' + expr,
              'robot-iris' if expr == 'neutral' else 'robot-iris-' + expr, (0, 0))
             for expr in IRIS_EXPRESSIONS],
           # Iris.v2 (Stage 7) in her neutral eyes only.
           ('iris2', 'robot-iris-v2', (0, 0)),
           # Iris.v3 (Stage 9), likewise.
           ('iris3', 'robot-iris-v3', (0, 0)),
           ('ration-hyorogan', 'ration-hyorogan', (0, 0)),
           ('ration-hardtack', 'ration-hardtack', (0, 0)),
           ('ration-jerky', 'ration-jerky', (0, 0))]
if '--only' in sys.argv:
    only = sys.argv[sys.argv.index('--only') + 1:]
    models = [model for model in models if model[0] in only]
elif '--player-walk' in sys.argv:
    models = [model for model in models if model[0] in walk_models]
for char, name, (x, y) in models:
    bpy.ops.wm.open_mainfile(filepath=str(blend_path(group_of(char))))
    scene = bpy.context.scene
    if char == '@_':
        selected = set(heroic_player(x, y, collapsed=True))
        for obj in selected:
            obj.data.transform(Matrix.Scale(1.6, 4))
    elif char in player_poses:
        _, sword, facing, pose = player_poses[char]
        selected = set(heroic_player(x, y, sword, facing, pose=pose))
        for obj in selected:
            obj.data.transform(Matrix.Scale(HEROIC_PLAYER_SIZE, 4))
    else:
        # Iris's expressions are one model with every set of eyes.
        model = 'iris' if char.startswith('iris-') else char
        x, y = scene['sprite_centers'][model]
        selected = {obj for obj in scene.objects if obj.get('sprite')
                    and obj.users_collection[0].name.startswith('Character ' + model + ' ')}
    for obj in scene.objects:
        obj.hide_render = obj not in selected and obj.type not in ('LIGHT', 'CAMERA')
    if char in ('iris', 'iris2', 'iris3') or char.startswith('iris-'):
        show_expression(selected, char[len('iris-'):] if char.startswith('iris-') else 'neutral')
    camera = scene.camera
    # The lights are aimed at the scene origin; move them with the
    # character so every sprite is lit the same way wherever it stands.
    for light in (obj for obj in scene.objects if obj.type == 'LIGHT'):
        light.location += Vector((x, y, 0))
    target = Vector((x, y, 0.35))
    camera.location = target + Vector((0, -7.5, 15 * math.sin(math.radians(60))))
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    # Same 256 px per 2.6 units for every sprite, on a canvas large enough for
    # the biggest model; the model's size alone decides the trimmed image size.
    camera.data.ortho_scale = 4.6
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = round(
        256 * camera.data.ortho_scale / 2.6)
    scene.cycles.samples = 64
    # Add ink contours over the existing Cycles shading; leave materials intact.
    scene.render.use_freestyle = True
    settings = scene.view_layers[0].freestyle_settings
    lines = settings.linesets[0] if settings.linesets else settings.linesets.new('Outline')
    lines.select_silhouette = True
    lines.select_border = True
    lines.select_external_contour = True
    lines.select_crease = False
    if lines.linestyle is None:
        lines.linestyle = bpy.data.linestyles.new('Ink outline')
    lines.linestyle.color = (0.015, 0.02, 0.03)
    lines.linestyle.thickness = 4.0
    # Bold outer contour; thinner, softer lines between overlapping parts.
    lines.select_silhouette = lines.select_border = False
    inner = settings.linesets.new('Inner parts')
    inner.select_silhouette = inner.select_border = True
    inner.select_external_contour = inner.select_crease = False
    inner.linestyle = bpy.data.linestyles.new('Thin ink')
    inner.linestyle.color = (0.04, 0.05, 0.07)
    inner.linestyle.thickness = 1.5
    inner.linestyle.alpha = 0.7
    # No ink round glowing parts whose faces carry Freestyle marks (Iris's
    # eyes and hover ring).
    for lineset in (lines, inner):
        lineset.select_by_face_marks = True
        lineset.face_mark_negation = 'EXCLUSIVE'
        lineset.face_mark_condition = 'ONE'
    scene.cycles.samples = 256
    if char in ('L', 'V'):
        scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    # The Stage 6 emergency rations go in their own directory.
    path = (RATION_OUT if char.startswith('ration-') else OUT) / (name + '.png')
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    # Trim empty space using Blender itself; no extra imaging dependency.
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    pixels = list(image.pixels)
    occupied = [(i % width, i // width) for i in range(width * height)
                if pixels[i * 4 + 3] > 0.01]
    left = max(0, min(p[0] for p in occupied) - 2)
    right = min(width, max(p[0] for p in occupied) + 3)
    bottom = max(0, min(p[1] for p in occupied) - 2)
    top = min(height, max(p[1] for p in occupied) + 3)
    # Keep the crop symmetric about the render centre, so the camera target
    # (0.35 above the model's ground origin) stays at the image centre and the
    # GUI can find each character's feet at one fixed offset.
    left = min(left, width - right)
    right = width - left
    bottom = min(bottom, height - top)
    top = height - bottom
    trimmed = bpy.data.images.new(name, right - left, top - bottom, alpha=True)
    trimmed.pixels = [value for row in range(bottom, top)
                      for value in pixels[(row * width + left) * 4:(row * width + right) * 4]]
    trimmed.filepath_raw = str(path)
    trimmed.file_format = 'PNG'
    trimmed.save()
