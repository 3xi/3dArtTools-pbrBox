# 3dArtTools-pbrBox
Blender add-on for browsing PBR texture libraries, creating materials, packing UV islands and baking textures. Filenames containing `gfx` numbers identify material variants.

## Usage
Zip/copy the `pbrBox` folder into Blender's add-ons, enable **PBR Box**, select mesh objects and click *Setup PBR Material* in the 3D View sidebar (N panel). Pick a texture folder; base color, roughness, metallic, normal, height and AO maps are detected by filename and wired into a Principled BSDF assigned to the selection. Use the Variant field (e.g. `gfx01`) to filter files.
