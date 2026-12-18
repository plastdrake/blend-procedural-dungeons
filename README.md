# Cave Crafter

Cave Crafter is a Blender extension for generating walkable procedural cave
systems. The first version creates a winding cave passage with a level floor,
rocky walls and ceiling, and wider chamber sections.

## Requirements

- Blender 5.2 (the extension manifest supports Blender 4.2 and newer)

## Install in Blender

1. Download or build the extension ZIP.
2. In Blender, open **Edit → Preferences → Get Extensions**, open the menu in
   the top-right, and choose **Install from Disk**.
3. Select the ZIP, install Cave Crafter, and enable it if prompted.
4. In the 3D Viewport, open the **N-panel** and choose the **Cave Crafter** tab.
5. Adjust the settings and click **Generate Cave System**.

To build the ZIP from this directory, run:

```text
blender --command extension build
```

## Generator controls

- **Seed** makes the layout repeatable.
- **Segments** and **Segment Length** control the passage's route and length.
- **Tunnel Width** and **Tunnel Height** set the passage dimensions.
- **Chambers** and **Chamber Scale** widen selected sections of the route.
- **Rockiness** controls the variation in the cave surface.
- **Turn Angle** controls how sharply the route can change direction.

The current MVP creates one continuous, open-ended passage. Branches, entrances,
floor dressing, and richer rock materials are planned for later iterations.

## License

This project is licensed under GPL-3.0-or-later. See the SPDX license
identifier in `blender_manifest.toml`.
