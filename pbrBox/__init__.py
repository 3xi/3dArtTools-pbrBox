bl_info = {
    "name": "PBR Box",
    "author": "3xi",
    "version": (0, 1, 0),
    "blender": (2, 80, 0),
    "location": "View3D > Sidebar > PBR Box",
    "description": "Quick setup of PBR materials from a texture folder, applied to the selected objects",
    "category": "Material",
}

import os
import re

import bpy
from bpy.props import StringProperty, BoolProperty
from bpy.types import Operator, Panel

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".tga", ".bmp"}

# map name -> (keywords, is_color)
MAPS = {
    "base_color": (("basecolor", "base_color", "albedo", "diffuse", "diff", "color", "col"), True),
    "roughness": (("roughness", "rough", "rgh"), False),
    "metallic": (("metallic", "metalness", "metal", "mtl"), False),
    "normal": (("normal", "nrm", "nor"), False),
    "height": (("displacement", "height", "disp", "bump"), False),
    "ao": (("ambientocclusion", "occlusion", "ao"), False),
}


def classify(filename):
    """Return the map type for a texture filename, or None."""
    stem, ext = os.path.splitext(filename)
    if ext.lower() not in IMAGE_EXTS:
        return None
    tokens = [t for t in re.split(r"[^a-z0-9]+", stem.lower()) if t]
    joined = "".join(tokens)
    for name, (keys, _) in MAPS.items():
        for k in keys:
            if k in tokens or (len(k) > 3 and joined.endswith(k)):
                return name
    return None


def gather_textures(directory, variant=""):
    found = {}
    for f in sorted(os.listdir(directory)):
        if variant and variant not in f:
            continue
        kind = classify(f)
        if kind and kind not in found:
            found[kind] = os.path.join(directory, f)
    return found


def build_material(name, textures):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def tex(kind, y, color):
        node = nt.nodes.new("ShaderNodeTexImage")
        node.location = (-500, y)
        node.image = bpy.data.images.load(textures[kind], check_existing=True)
        if not color:
            node.image.colorspace_settings.name = "Non-Color"
        return node

    if "base_color" in textures:
        n = tex("base_color", 300, True)
        if "ao" in textures:
            ao = tex("ao", -900, False)
            mix = nt.nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs["Fac"].default_value = 1.0
            mix.location = (-150, 300)
            nt.links.new(n.outputs["Color"], mix.inputs["Color1"])
            nt.links.new(ao.outputs["Color"], mix.inputs["Color2"])
            nt.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            nt.links.new(n.outputs["Color"], bsdf.inputs["Base Color"])
    if "roughness" in textures:
        n = tex("roughness", 0, False)
        nt.links.new(n.outputs["Color"], bsdf.inputs["Roughness"])
    if "metallic" in textures:
        n = tex("metallic", -300, False)
        nt.links.new(n.outputs["Color"], bsdf.inputs["Metallic"])
    if "normal" in textures:
        n = tex("normal", -600, False)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-150, -600)
        nt.links.new(n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if "height" in textures:
        n = tex("height", -1200, False)
        disp = nt.nodes.new("ShaderNodeDisplacement")
        disp.location = (300, -400)
        nt.links.new(n.outputs["Color"], disp.inputs["Height"])
        nt.links.new(disp.outputs["Displacement"], out.inputs["Displacement"])
    return mat


class PBRBOX_OT_setup_material(Operator):
    """Create a PBR material from a texture folder and assign it to the selected objects"""
    bl_idname = "pbrbox.setup_material"
    bl_label = "Setup PBR Material"
    bl_options = {"REGISTER", "UNDO"}

    directory: StringProperty(name="Texture Folder", subtype="DIR_PATH")
    variant: StringProperty(name="Variant", description="Only use files containing this text (e.g. gfx01)")
    replace: BoolProperty(name="Replace Existing Slots", default=True)

    @classmethod
    def poll(cls, context):
        return any(o.type == "MESH" for o in context.selected_objects)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        directory = bpy.path.abspath(self.directory)
        if not os.path.isdir(directory):
            self.report({"ERROR"}, "Texture folder not found")
            return {"CANCELLED"}
        textures = gather_textures(directory, self.variant)
        if not textures:
            self.report({"ERROR"}, "No PBR textures recognised in folder")
            return {"CANCELLED"}
        name = os.path.basename(os.path.normpath(directory)) or "PBR"
        if self.variant:
            name += "_" + self.variant
        mat = build_material(name, textures)
        for obj in context.selected_objects:
            if obj.type != "MESH":
                continue
            if self.replace or not obj.data.materials:
                obj.data.materials.clear()
            obj.data.materials.append(mat)
        self.report({"INFO"}, "Created %s from %d maps" % (mat.name, len(textures)))
        return {"FINISHED"}


class PBRBOX_PT_panel(Panel):
    bl_label = "PBR Box"
    bl_idname = "PBRBOX_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "PBR Box"

    def draw(self, context):
        self.layout.operator(PBRBOX_OT_setup_material.bl_idname, icon="MATERIAL")


classes = (PBRBOX_OT_setup_material, PBRBOX_PT_panel)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
