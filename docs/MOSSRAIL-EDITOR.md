# Mossrail Scene Editor

The 2D editor is a self-contained HTML file. It opens offline and does not need a cloud service. Desktop shows the hierarchy on the left, the scene in the middle, the inspector to the right, and Assets / Animation / Console below. On narrow screens it stacks the panels and provides large navigation targets.

- **Scene:** edit node transforms and move sprite nodes on the canvas. **Preview** shows an animation pose without editing the scene. The top transport runs, pauses, or stops a take; it is not a playable game runtime.
- **Project:** searchable thumbnails come from actual sheets linked to the scene. Click a sprite to select its owner. If the scene has a map, palette entries set the brush for tile painting.
- **Inspector:** local transforms, world matrix, spritesheets and frame timing. The Static Collider 2D section creates and removes a box and edits its local offset, dimensions, layer and mask. The world AABB is read-only. It participates in scene undo/redo and round-trips from JSON. [Native preview and transactional operations](SCENE-PHYSICS-PREVIEW.md) are available from agent tools.
- **Console:** records editor actions and validation errors for the current session. It is not a debugger for external scripts.
- **Interoperability:** the JSON schema, existing storage key, and CLI remain compatible. Open/import JSON and use Export to carry changes across files and environments.

To recreate the illustrated demo with Python and Pillow:

```sh
python3 demos/scene-visual/moon-garden/build_demo.py --out /tmp/mossrail-editor.html
CHROMIUM=/path/to/chromium python3 tests/scene_editor_dock.py /tmp/mossrail-editor.html
```

The Moon Garden demo contains original character, animated gem and trail sign assets. The illustrated distant landscape and terrain are one PNG layer; they are not a set of collision tiles. Other visible scene layers are independently editable. The background image was AI-generated for this demo. The other pixel art is generated from the original pixel grid and drawing instructions in the demo script.
