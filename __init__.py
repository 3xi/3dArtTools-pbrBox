"""3dArtTools pbrBox material library and texture workflow for Blender."""

import json
import os
import re
import subprocess
from pathlib import Path

import bpy
import bpy.utils.previews
from mathutils import Vector
from bpy.props import (
    CollectionProperty,
    EnumProperty,
    IntProperty,
    StringProperty,
)


bl_info = {
    "name": "3dArtTools pbrBox",
    "author": "3dArtTools",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > 3dArtTools > pbrBox",
    "description": "Browse PBR texture libraries, create materials, pack UVs and bake maps",
    "category": "Material",
}

ADDON_ID = __package__ or __name__
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".tga", ".bmp", ".exr", ".webp"}
SKIN_PATTERN = re.compile(r"^gfx\d+$", re.IGNORECASE)
MAP_ALIASES = {
    "BASE_COLOR": {"basecolor", "base_colour", "base_color", "albedo", "diffuse", "color", "colour"},
    "ROUGHNESS": {"roughness", "rough"},
    "METALLIC": {"metallic", "metalness", "metal"},
    "NORMAL": {"normal", "normalgl", "normaldx", "nrm", "nor"},
    "AO": {"ao", "occlusion", "ambientocclusion", "ambient_occlusion"},
    "HEIGHT": {"height", "displacement", "disp"},
    "OPACITY": {"opacity", "alpha"},
}
PREVIEW_COLLECTION = None
BAKE_OPTION_NAMES = (
    "margin", "margin_type", "samples", "file_format", "color_depth",
    "selected_to_active", "max_ray_distance", "cage_extrusion", "normal_space",
)


def _preferences(context):
    addon = context.preferences.addons.get(ADDON_ID)
    if addon is None:
        raise RuntimeError("3dArtTools pbrBox Add-on-Einstellungen sind nicht verfügbar.")
    return addon.preferences


def _classify_texture(path):
    """Return material name, skin name and map role for a texture filename."""
    parts = re.split(r"[._ -]+", Path(path).stem)
    skin = "default"
    if parts and SKIN_PATTERN.fullmatch(parts[-1]):
        skin = parts.pop().lower()

    role = None
    aliases = {
        re.sub(r"[_ -]+", "", alias): map_role
        for map_role, map_aliases in MAP_ALIASES.items()
        for alias in map_aliases
    }
    for token_count in range(min(3, len(parts)), 0, -1):
        candidate = "".join(parts[-token_count:]).lower()
        if candidate in aliases:
            role = aliases[candidate]
            del parts[-token_count:]
            break

    if parts and SKIN_PATTERN.fullmatch(parts[-1]):
        skin = parts.pop().lower()

    material_name = "_".join(parts).strip("_")
    if not material_name:
        material_name = Path(path).stem
    return material_name, skin, role or "BASE_COLOR"


def _scan_library_path(library_path):
    root = Path(bpy.path.abspath(library_path)).expanduser()
    if not root.is_dir():
        raise ValueError("Der Bibliothekspfad ist kein erreichbarer Ordner: {}".format(root))

    grouped = {}

    def raise_walk_error(error):
        raise error

    for folder, _directories, filenames in os.walk(str(root), onerror=raise_walk_error):
        for filename in sorted(filenames, key=str.casefold):
            filepath = Path(folder, filename)
            if filepath.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            material_name, skin_name, map_role = _classify_texture(filepath)
            key = (material_name, skin_name)
            maps = grouped.setdefault(key, {})
            maps.setdefault(map_role, str(filepath.resolve()))

    result = []
    for (material_name, skin_name), maps in sorted(
        grouped.items(), key=lambda item: (item[0][0].casefold(), item[0][1].casefold())
    ):
        preview_file = maps.get("BASE_COLOR") or next(iter(maps.values()))
        result.append({
            "material_name": material_name,
            "skin_name": skin_name,
            "files": maps,
            "preview_file": preview_file,
        })
    return result


def _refresh_previews():
    global PREVIEW_COLLECTION
    if PREVIEW_COLLECTION is not None:
        bpy.utils.previews.remove(PREVIEW_COLLECTION)
    PREVIEW_COLLECTION = bpy.utils.previews.new()


def _load_preview_icon(filepath):
    if PREVIEW_COLLECTION is None or not filepath or not os.path.isfile(filepath):
        return 0
    key = os.path.normcase(os.path.abspath(filepath))
    if key not in PREVIEW_COLLECTION:
        PREVIEW_COLLECTION.load(key, filepath, "IMAGE")
    return PREVIEW_COLLECTION[key].icon_id


def _entry_files(entry):
    try:
        files = json.loads(entry.files_json)
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError("Die Texturzuordnung des Bibliothekseintrags ist beschädigt.") from error
    if not isinstance(files, dict):
        raise ValueError("Die Texturzuordnung muss ein Objekt mit Map-Pfaden sein.")
    return files


def _unique_material_name(name):
    candidate = name
    index = 1
    while candidate in bpy.data.materials:
        candidate = "{}.{:03d}".format(name, index)
        index += 1
    return candidate


def _find_owned_material(entry, base_name):
    def matches_entry(material):
        return (
            material is not None
            and material.get("_pbrbox_material") is True
            and material.get("_pbrbox_source") == entry.material_name
            and material.get("_pbrbox_skin") == entry.skin_name
        )

    existing = bpy.data.materials.get(base_name)
    if matches_entry(existing):
        return existing

    prefix = base_name + "."
    return next(
        (
            material for material in bpy.data.materials
            if material.name.startswith(prefix)
            and material.name[len(prefix):].isdigit()
            and matches_entry(material)
        ),
        None,
    )


def _ensure_map_gamma(material):
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    for shader in list(nodes):
        if shader.type != "BSDF_PRINCIPLED":
            continue
        for input_name in ("Roughness", "Metallic"):
            socket = shader.inputs[input_name]
            if not socket.is_linked:
                continue
            link = socket.links[0]
            if link.from_node.type != "TEX_IMAGE":
                continue
            gamma = nodes.new("ShaderNodeGamma")
            gamma.label = "{} Gamma".format(input_name)
            gamma.location = (-180, link.from_node.location.y)
            gamma.inputs["Gamma"].default_value = 1.0
            links.new(link.from_socket, gamma.inputs["Color"])
            links.new(gamma.outputs["Color"], socket)


def _build_material(entry):
    files = _entry_files(entry)
    if not files:
        raise ValueError("Für diesen Skin wurden keine Texturen gefunden.")

    base_name = "PBRBox_{}_{}".format(entry.material_name, entry.skin_name)
    existing = _find_owned_material(entry, base_name)
    if existing is not None and existing.get("_pbrbox_files") == json.dumps(
        files, ensure_ascii=False, sort_keys=True
    ):
        _ensure_map_gamma(existing)
        return existing

    images = {}
    for map_role, filepath in files.items():
        if not os.path.isfile(filepath):
            raise FileNotFoundError("Texturdatei nicht gefunden: {}".format(filepath))
        image = bpy.data.images.load(filepath, check_existing=True)
        image.colorspace_settings.name = "sRGB" if map_role == "BASE_COLOR" else "Non-Color"
        images[map_role] = image

    if existing is not None:
        material = existing
    else:
        material = bpy.data.materials.new(_unique_material_name(base_name))
    if material.node_tree is None:
        material.use_nodes = True
    material["_pbrbox_material"] = True
    material["_pbrbox_source"] = entry.material_name
    material["_pbrbox_skin"] = entry.skin_name
    material["_pbrbox_files"] = json.dumps(files, ensure_ascii=False, sort_keys=True)

    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (520, 80)
    shader = nodes.new("ShaderNodeBsdfPrincipled")
    shader.location = (240, 80)
    material.node_tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])

    map_layout = {
        "BASE_COLOR": (-620, 280),
        "ROUGHNESS": (-620, 60),
        "METALLIC": (-620, -160),
        "NORMAL": (-620, -380),
    }
    for index, (map_role, image) in enumerate(images.items()):
        image_node = nodes.new("ShaderNodeTexImage")
        image_node.image = image
        image_node.label = "{} · {}".format(map_role, entry.skin_name)
        image_node.location = map_layout.get(map_role, (-620, -600 - index * 180))

        if map_role == "BASE_COLOR":
            material.node_tree.links.new(image_node.outputs["Color"], shader.inputs["Base Color"])
        elif map_role == "ROUGHNESS":
            material.node_tree.links.new(image_node.outputs["Color"], shader.inputs["Roughness"])
        elif map_role == "METALLIC":
            material.node_tree.links.new(image_node.outputs["Color"], shader.inputs["Metallic"])
        elif map_role == "NORMAL":
            normal_node = nodes.new("ShaderNodeNormalMap")
            normal_node.location = (-180, -300)
            material.node_tree.links.new(image_node.outputs["Color"], normal_node.inputs["Color"])
            material.node_tree.links.new(normal_node.outputs["Normal"], shader.inputs["Normal"])

    _ensure_map_gamma(material)
    return material


def _active_entry(context):
    scene = context.scene
    if scene.pbrbox_index < 0 or scene.pbrbox_index >= len(scene.pbrbox_entries):
        raise ValueError("Bitte zuerst einen Skin in der Bibliothek auswählen.")
    return scene.pbrbox_entries[scene.pbrbox_index]


def _map_label(map_role):
    return {
        "BASE_COLOR": "Basisfarbe",
        "ROUGHNESS": "Rauheit",
        "METALLIC": "Metall",
        "NORMAL": "Normal",
        "AO": "Ambient Occlusion",
        "HEIGHT": "Höhe",
        "OPACITY": "Deckkraft",
    }.get(map_role, map_role.replace("_", " ").title())


def _skin_title(skin_name):
    title = skin_name.upper()
    if skin_name == "gfx1":
        return "{} · Hauptlack".format(title)
    if skin_name.startswith("gfx") and skin_name[3:].isdigit():
        return "{} · Variante {}".format(title, skin_name[3:])
    return title


class PBRBOX_PG_LibraryEntry(bpy.types.PropertyGroup):
    material_name: StringProperty()
    skin_name: StringProperty()
    files_json: StringProperty()
    preview_file: StringProperty()
    icon_id: IntProperty(default=0)


class PBRBOX_AddonPreferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_ID

    library_path: StringProperty(
        name="Materialbibliothek",
        description="Ordner mit PBR-Texturen; Unterordner werden mit durchsucht",
        subtype="DIR_PATH",
    )
    bake_path: StringProperty(
        name="Bake-Ausgabe",
        description="Zielordner für gebackene Texturen",
        subtype="DIR_PATH",
        default="//pbrbox_bakes",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "library_path")
        layout.prop(self, "bake_path")


class PBRBOX_UL_library(bpy.types.UIList):
    def filter_items(self, context, data, property_name):
        items = getattr(data, property_name)
        search = context.scene.pbrbox_search.casefold().strip()
        flags = [
            self.bitflag_filter_item
            if not search or search in "{} {}".format(item.material_name, item.skin_name).casefold()
            else 0
            for item in items
        ]
        return flags, []

    def draw_item(self, context, layout, data, item, icon, active_data, active_property, index):
        row = layout.row(align=True)
        row.label(text=item.material_name, icon_value=item.icon_id or 0)
        row.label(text=item.skin_name.upper(), icon="MATERIAL")


class PBRBOX_OT_refresh_library(bpy.types.Operator):
    bl_idname = "pbrbox.refresh_library"
    bl_label = "Bibliothek aktualisieren"
    bl_description = "Texturen im gewählten Bibliotheksordner neu einlesen"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            preferences = _preferences(context)
            entries = _scan_library_path(preferences.library_path)
            _refresh_previews()
        except (OSError, RuntimeError, ValueError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        scene = context.scene
        scene.pbrbox_entries.clear()
        for data in entries:
            item = scene.pbrbox_entries.add()
            item.material_name = data["material_name"]
            item.skin_name = data["skin_name"]
            item.files_json = json.dumps(data["files"], ensure_ascii=False)
            item.preview_file = data["preview_file"]
            try:
                item.icon_id = _load_preview_icon(item.preview_file)
            except (OSError, RuntimeError) as error:
                item.icon_id = 0
                self.report(
                    {"WARNING"},
                    "Vorschau konnte nicht geladen werden: {} ({})".format(
                        os.path.basename(item.preview_file), error
                    ),
                )

        scene.pbrbox_index = 0 if entries else -1
        if entries:
            self.report({"INFO"}, "{} Skin(s) gefunden.".format(len(entries)))
        else:
            self.report({"WARNING"}, "Im Bibliotheksordner wurden keine Bilddateien gefunden.")
        return {"FINISHED"}


class PBRBOX_OT_select_skin(bpy.types.Operator):
    bl_idname = "pbrbox.select_skin"
    bl_label = "Skin auswählen"
    bl_description = "Diesen Skin für Material- und Bake-Aktionen auswählen"

    index: IntProperty()

    def execute(self, context):
        if self.index < 0 or self.index >= len(context.scene.pbrbox_entries):
            self.report({"ERROR"}, "Der ausgewählte Skin ist nicht mehr verfügbar.")
            return {"CANCELLED"}
        context.scene.pbrbox_index = self.index
        return {"FINISHED"}


class PBRBOX_OT_open_texture(bpy.types.Operator):
    bl_idname = "pbrbox.open_texture"
    bl_label = "Textur öffnen"
    bl_description = "Texturdatei mit der zugehörigen Desktop-Anwendung öffnen"

    filepath: StringProperty(subtype="FILE_PATH")

    def execute(self, context):
        if not os.path.isfile(self.filepath):
            self.report({"ERROR"}, "Texturdatei nicht gefunden: {}".format(self.filepath))
            return {"CANCELLED"}
        try:
            bpy.ops.wm.path_open(filepath=self.filepath)
        except RuntimeError as error:
            self.report({"ERROR"}, "Textur konnte nicht geöffnet werden: {}".format(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class PBRBOX_OT_open_readme(bpy.types.Operator):
    bl_idname = "pbrbox.open_readme"
    bl_label = "README öffnen"
    bl_description = "Anleitung für 3dArtTools pbrBox öffnen"

    def execute(self, context):
        readme = Path(__file__).resolve().parent / "README.md"
        if not readme.is_file():
            self.report({"ERROR"}, "README nicht gefunden: {}".format(readme))
            return {"CANCELLED"}
        try:
            if os.name == "nt":
                subprocess.Popen(["notepad.exe", str(readme)])
            elif bpy.ops.wm.path_open(filepath=str(readme)) != {"FINISHED"}:
                self.report({"ERROR"}, "README konnte nicht geöffnet werden.")
                return {"CANCELLED"}
        except (OSError, RuntimeError) as error:
            self.report({"ERROR"}, "README konnte nicht geöffnet werden: {}".format(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class PBRBOX_OT_create_material(bpy.types.Operator):
    bl_idname = "pbrbox.create_material"
    bl_label = "Material erstellen & zuweisen"
    bl_description = "PBR-Material für den gewählten Skin erstellen und dem aktiven Mesh zuweisen"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.active_object.type == "MESH"

    def execute(self, context):
        try:
            entry = _active_entry(context)
            material = _build_material(entry)
        except (FileNotFoundError, OSError, RuntimeError, ValueError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        obj = context.active_object
        if obj.active_material_index < len(obj.data.materials):
            obj.data.materials[obj.active_material_index] = material
        else:
            obj.data.materials.append(material)
        self.report({"INFO"}, "Material '{}' wurde zugewiesen.".format(material.name))
        return {"FINISHED"}


class PBRBOX_OT_preview_material(bpy.types.Operator):
    bl_idname = "pbrbox.preview_material"
    bl_label = "Vorschau auf Kugel"
    bl_description = "Material auf einer Vorschau-Kugel in der Szene anzeigen"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            material = _build_material(_active_entry(context))
        except (FileNotFoundError, OSError, RuntimeError, ValueError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        collection = bpy.data.collections.get("PBR Box Previews")
        if collection is None:
            collection = bpy.data.collections.new("PBR Box Previews")
            context.scene.collection.children.link(collection)
        elif collection.name not in {child.name for child in context.scene.collection.children}:
            context.scene.collection.children.link(collection)

        preview = next(
            (obj for obj in bpy.data.objects if obj.get("_pbrbox_preview") is True),
            None,
        )
        if preview is None:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16)
            preview = context.object
            preview.name = "PBR Box Material Preview"
            preview["_pbrbox_preview"] = True
            for owner in list(preview.users_collection):
                owner.objects.unlink(preview)
            collection.objects.link(preview)
            for polygon in preview.data.polygons:
                polygon.use_smooth = True
        elif collection not in preview.users_collection:
            for owner in list(preview.users_collection):
                owner.objects.unlink(preview)
            collection.objects.link(preview)

        preview.data.materials.clear()
        preview.data.materials.append(material)
        source = context.active_object
        if source is not None and source != preview:
            preview.location = source.location + source.dimensions.x * Vector((1.5, 0.0, 0.0))
        else:
            preview.location = (2.0, 0.0, 0.0)
        context.view_layer.objects.active = preview
        preview.select_set(True)
        self.report({"INFO"}, "Materialvorschau wurde in der Szene erstellt.")
        return {"FINISHED"}


class PBRBOX_OT_pack_uvs(bpy.types.Operator):
    bl_idname = "pbrbox.pack_uvs"
    bl_label = "UV-Inseln packen"
    bl_description = "UV-Inseln des aktiven Meshes mit dem eingestellten Rand packen"
    bl_options = {"REGISTER", "UNDO"}

    margin: bpy.props.FloatProperty(
        name="Rand",
        description="Abstand der UV-Inseln zueinander und zum Rand",
        default=0.02,
        min=0.0,
        max=0.25,
    )
    rotate: bpy.props.BoolProperty(
        name="Inseln drehen",
        description="UV-Inseln beim Packen drehen, um den Platz besser auszunutzen",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        return (
            context.active_object is not None
            and context.active_object.type == "MESH"
            and context.mode in {"OBJECT", "EDIT_MESH"}
        )

    def execute(self, context):
        obj = context.active_object
        if not obj.data.uv_layers:
            self.report({"ERROR"}, "Das aktive Mesh besitzt keinen UV-Map-Layer.")
            return {"CANCELLED"}

        entered_edit_mode = context.mode == "OBJECT"
        try:
            if entered_edit_mode:
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.pack_islands(margin=self.margin, rotate=self.rotate)
        except RuntimeError as error:
            self.report({"ERROR"}, "UV-Packing fehlgeschlagen: {}".format(error))
            return {"CANCELLED"}
        finally:
            if entered_edit_mode and obj.mode == "EDIT":
                bpy.ops.object.mode_set(mode="OBJECT")

        self.report({"INFO"}, "UV-Inseln wurden gepackt.")
        return {"FINISHED"}


class PBRBOX_OT_bake_texture(bpy.types.Operator):
    bl_idname = "pbrbox.bake_texture"
    bl_label = "Textur backen"
    bl_description = "Bake-Map für das aktive Mesh in eine neue Bilddatei backen"
    bl_options = {"REGISTER", "UNDO"}

    bake_type: EnumProperty(
        name="Map",
        items=(
            ("DIFFUSE", "Basisfarbe", "Diffuse color pass"),
            ("ROUGHNESS", "Rauheit", "Roughness pass"),
            ("NORMAL", "Normal", "Tangent-space normal map"),
            ("EMIT", "Emission", "Emission pass"),
            ("COMBINED", "Kombiniert", "Combined surface result"),
        ),
        default="DIFFUSE",
    )
    resolution: EnumProperty(
        name="Auflösung",
        items=(
            ("512", "512", ""),
            ("1024", "1024", ""),
            ("2048", "2048", ""),
            ("4096", "4096", ""),
        ),
        default="2048",
    )
    margin: IntProperty(name="Bake-Rand (px)", default=8, min=0, max=256)
    margin_type: EnumProperty(
        name="Rand-Methode",
        items=(
            ("EXTEND", "Erweitern", "Randpixel nach außen erweitern"),
            ("ADJACENT_FACES", "Angrenzende Flächen", "Benachbarte Flächen für den Rand nutzen"),
        ),
        default="EXTEND",
    )
    samples: IntProperty(
        name="Samples",
        description="Cycles-Samples; 0 verwendet die bestehende Szeneneinstellung",
        default=0, min=0, max=4096,
    )
    file_format: EnumProperty(
        name="Dateiformat",
        items=(("PNG", "PNG", ""), ("TIFF", "TIFF", ""), ("OPEN_EXR", "OpenEXR", "")),
        default="PNG",
    )
    color_depth: EnumProperty(
        name="Farbtiefe",
        description="PNG/TIFF: 8 oder 16 Bit; OpenEXR verwendet immer 16-Bit-Float",
        items=(("8", "8 Bit", ""), ("16", "16 Bit", "")),
        default="8",
    )
    selected_to_active: bpy.props.BoolProperty(
        name="Selected to Active",
        description="Ausgewählte Quell-Meshes auf das aktive Ziel-Mesh backen",
        default=False,
    )
    max_ray_distance: bpy.props.FloatProperty(
        name="Ray-Distanz",
        description="Maximale Entfernung zur Quelloberfläche; 0 bedeutet unbegrenzt",
        default=0.0, min=0.0, subtype="DISTANCE",
    )
    cage_extrusion: bpy.props.FloatProperty(
        name="Cage-Abstand",
        description="Abstand der automatisch aufgeblähten Zieloberfläche",
        default=0.0, min=0.0, subtype="DISTANCE",
    )
    normal_space: EnumProperty(
        name="Normalraum",
        items=(("TANGENT", "Tangentenraum", ""), ("OBJECT", "Objektraum", "")),
        default="TANGENT",
    )

    @classmethod
    def poll(cls, context):
        return (
            context.active_object is not None
            and context.active_object.type == "MESH"
            and context.mode == "OBJECT"
        )

    def execute(self, context):
        obj = context.active_object
        if not obj.data.uv_layers:
            self.report({"ERROR"}, "Das aktive Mesh besitzt keinen UV-Map-Layer.")
            return {"CANCELLED"}
        materials = list(dict.fromkeys(slot.material for slot in obj.material_slots if slot.material))
        if not materials:
            self.report({"ERROR"}, "Das aktive Mesh besitzt keine Materialien.")
            return {"CANCELLED"}
        if self.selected_to_active and (
            obj not in context.selected_objects
            or not any(source != obj and source.type == "MESH" for source in context.selected_objects)
        ):
            self.report(
                {"ERROR"},
                "Selected to Active benötigt ausgewählte Quell-Meshes und ein aktives, ausgewähltes Ziel-Mesh.",
            )
            return {"CANCELLED"}

        try:
            preferences = _preferences(context)
            output_directory = Path(bpy.path.abspath(preferences.bake_path)).expanduser()
            output_directory.mkdir(parents=True, exist_ok=True)
        except (OSError, RuntimeError, ValueError) as error:
            self.report({"ERROR"}, "Bake-Ausgabeordner konnte nicht vorbereitet werden: {}".format(error))
            return {"CANCELLED"}

        resolution = int(self.resolution)
        image = bpy.data.images.new(
            "PBRBox_Bake_{}_{}".format(obj.name, self.bake_type.lower()),
            width=resolution,
            height=resolution,
            alpha=True,
            float_buffer=self.color_depth == "16" or self.file_format == "OPEN_EXR",
        )
        bake_nodes = []
        prior_nodes = []
        scene = context.scene
        old_engine = scene.render.engine
        old_samples = scene.cycles.samples
        export_scene = None
        bake_settings = scene.render.bake
        old_normal_channels = (
            bake_settings.normal_r,
            bake_settings.normal_g,
            bake_settings.normal_b,
        )

        try:
            data_pass = self.bake_type in {"NORMAL", "ROUGHNESS"}
            image.colorspace_settings.name = (
                "Non-Color" if data_pass or self.file_format == "OPEN_EXR"
                else scene.pbrbox_color_space
            )
            for material in materials:
                if material.node_tree is None:
                    material.use_nodes = True
                tree = material.node_tree
                previous_active = tree.nodes.active
                previous_selection = [(node, node.select) for node in tree.nodes]
                prior_nodes.append((tree, previous_active, previous_selection))
                for node in tree.nodes:
                    node.select = False
                target = tree.nodes.new("ShaderNodeTexImage")
                target.name = "PBRBox Bake Target"
                target.label = "3dArtTools pbrBox Bake Target"
                target.image = image
                target.select = True
                tree.nodes.active = target
                bake_nodes.append((tree, target))

            scene.render.engine = "CYCLES"
            if self.samples:
                scene.cycles.samples = self.samples
            bake_options = {
                "type": self.bake_type,
                "use_clear": True,
                "margin": self.margin,
                "margin_type": self.margin_type,
                "use_selected_to_active": self.selected_to_active,
                "max_ray_distance": self.max_ray_distance,
                "cage_extrusion": self.cage_extrusion,
                "use_cage": False,
                "normal_space": self.normal_space,
                "normal_r": "POS_X",
                "normal_g": "NEG_Y" if scene.pbrbox_normal_format == "DIRECTX" else "POS_Y",
                "normal_b": "POS_Z",
                "target": "IMAGE_TEXTURES",
                "save_mode": "INTERNAL",
            }
            if self.bake_type == "DIFFUSE":
                bake_options["pass_filter"] = {"COLOR"}
            if bpy.ops.object.bake(**bake_options) != {"FINISHED"}:
                raise RuntimeError("Blender hat den Bake-Vorgang abgebrochen.")

            safe_object_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", obj.name).strip("._")
            safe_object_name = safe_object_name or "object"
            extension = {"PNG": "png", "TIFF": "tif", "OPEN_EXR": "exr"}[self.file_format]
            base_name = "{}_{}_{}.{}".format(
                safe_object_name, self.bake_type.lower(), resolution, extension
            )
            output_path = output_directory / base_name
            suffix = 1
            while output_path.exists():
                output_path = output_directory / "{}_{}_{}_{:03d}.{}".format(
                    safe_object_name, self.bake_type.lower(), resolution, suffix, extension
                )
                suffix += 1
            image.filepath_raw = str(output_path)
            image.file_format = self.file_format
            if self.file_format == "PNG" and self.color_depth == "8":
                image.save()
            else:
                export_scene = bpy.data.scenes.new("pbrBox Bake Export")
                export_scene.render.image_settings.file_format = self.file_format
                export_scene.render.image_settings.color_mode = "RGBA"
                export_scene.render.image_settings.color_depth = (
                    "16" if self.file_format == "OPEN_EXR" else self.color_depth
                )
                export_scene.view_settings.view_transform = (
                    "Raw" if image.colorspace_settings.name == "Non-Color" else "Standard"
                )
                image.save_render(str(output_path), scene=export_scene)
        except (RuntimeError, OSError, ValueError) as error:
            bpy.data.images.remove(image)
            self.report({"ERROR"}, "Texture Baking fehlgeschlagen: {}".format(error))
            return {"CANCELLED"}
        finally:
            for tree, node in bake_nodes:
                if node.name in tree.nodes:
                    tree.nodes.remove(node)
            for tree, previous_active, previous_selection in prior_nodes:
                for node, selected in previous_selection:
                    if node.name in tree.nodes:
                        node.select = selected
                if previous_active is not None and previous_active.name in tree.nodes:
                    tree.nodes.active = previous_active
            scene.render.engine = old_engine
            scene.cycles.samples = old_samples
            if export_scene is not None:
                bpy.data.scenes.remove(export_scene)
            (
                bake_settings.normal_r,
                bake_settings.normal_g,
                bake_settings.normal_b,
            ) = old_normal_channels

        self.report({"INFO"}, "Bake gespeichert: {}".format(output_path))
        return {"FINISHED"}


class PBRBOX_PT_library(bpy.types.Panel):
    bl_label = "pbrBox"
    bl_idname = "PBRBOX_PT_library"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3dArtTools"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.operator("pbrbox.open_readme", icon="HELP")
        try:
            preferences = _preferences(context)
        except RuntimeError as error:
            layout.label(text=str(error), icon="ERROR")
            return

        path_row = layout.row(align=True)
        path_row.prop(preferences, "library_path", text="")
        path_row.operator("pbrbox.refresh_library", text="", icon="FILE_REFRESH")
        layout.prop(scene, "pbrbox_search", text="", icon="VIEWZOOM")
        layout.template_list(
            "PBRBOX_UL_library",
            "",
            scene,
            "pbrbox_entries",
            scene,
            "pbrbox_index",
            rows=2,
        )

        if scene.pbrbox_index < 0 or scene.pbrbox_index >= len(scene.pbrbox_entries):
            layout.label(text="Bibliothek aktualisieren, um Texturen zu laden.", icon="INFO")
            PBRBOX_PT_library.draw_tools(context, layout, preferences)
            return

        entry = scene.pbrbox_entries[scene.pbrbox_index]
        try:
            files = _entry_files(entry)
        except ValueError as error:
            layout.label(text=str(error), icon="ERROR")
            PBRBOX_PT_library.draw_tools(context, layout, preferences)
            return

        siblings = [
            (index, item)
            for index, item in enumerate(scene.pbrbox_entries)
            if item.material_name == entry.material_name
        ]
        active_position = next(
            (position for position, (index, _item) in enumerate(siblings, 1)
             if index == scene.pbrbox_index),
            1,
        )
        layout.label(
            text="SKIN-VORSCHAU   {:02d} / {:02d}".format(active_position, len(siblings)),
            icon="IMAGE_DATA",
        )
        preview_card = layout.box()
        preview_row = preview_card.row(align=True)
        if entry.icon_id:
            preview_row.template_icon(icon_value=entry.icon_id, scale=4)
        preview_details = preview_row.column(align=True)
        preview_details.label(text="AKTIVE SKIN-VORSCHAU")
        preview_details.label(text=_skin_title(entry.skin_name), icon="MATERIAL")
        connected_count = sum(os.path.isfile(filepath) for filepath in files.values())
        preview_details.label(
            text="{} PBR-Maps verbunden".format(connected_count)
        )
        preview_details.label(text="{} · {}".format(entry.material_name, entry.skin_name))

        skin_grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True)
        for index, item in siblings:
            skin_card = skin_grid.box()
            select = skin_card.operator(
                "pbrbox.select_skin",
                text=item.skin_name.upper(),
                depress=index == scene.pbrbox_index,
            )
            select.index = index
            skin_card.label(text="AKTIV" if index == scene.pbrbox_index else "BEREIT")

        layout.separator()
        layout.label(
            text="TEXTUREN  ·  NAMENSMUSTER: {}".format(entry.skin_name.upper()),
            icon="IMAGE_DATA",
        )
        for map_role, filepath in files.items():
            map_row = layout.row(align=True)
            map_row.label(text=_map_label(map_role))
            details = map_row.column(align=True)
            details.label(text=os.path.basename(filepath))
            image = next(
                (
                    candidate for candidate in bpy.data.images
                    if bpy.path.abspath(candidate.filepath) == bpy.path.abspath(filepath)
                ),
                None,
            )
            file_exists = os.path.isfile(filepath)
            if image is None and file_exists:
                try:
                    image = bpy.data.images.load(filepath, check_existing=True)
                except (OSError, RuntimeError) as error:
                    details.label(text="Nicht lesbar: {}".format(error), icon="ERROR")
            if image is not None:
                details.label(
                    text="{} · {} × {}".format(
                        Path(filepath).suffix[1:].upper(),
                        image.size[0],
                        image.size[1],
                    )
                )
            elif not file_exists:
                details.label(text="Datei fehlt", icon="ERROR")
            open_button = map_row.operator("pbrbox.open_texture", text="Öffnen", icon="FILE_FOLDER")
            open_button.filepath = filepath

        PBRBOX_PT_library.draw_tools(context, layout, preferences, connected_count, len(files))

    @staticmethod
    def draw_tools(context, layout, preferences, connected_count=0, map_count=0):
        actions = layout.column(align=True)
        actions.operator("pbrbox.create_material", icon="MATERIAL")
        actions.operator("pbrbox.preview_material", text="Vorschau", icon="SHADING_SOLID")

        layout.separator()
        header, body = layout.panel("pbrbox_material_settings", default_closed=True)
        header.label(text="Materialeinstellungen", icon="MATERIAL")
        if body is not None:
            PBRBOX_PT_library.draw_material_settings(context, body)
        header, body = layout.panel("pbrbox_texture_baking", default_closed=True)
        header.label(text="Textur-Baking & UV", icon="UV")
        if body is not None:
            PBRBOX_PT_library.draw_baking(
                context, body, preferences, connected_count, map_count
            )

    @staticmethod
    def draw_baking(context, layout, preferences, connected_count, map_count):
        scene = context.scene
        layout.prop(scene, "pbrbox_bake_resolution", text="Auflösung")
        layout.prop(scene, "pbrbox_color_space", text="Farbraum")
        layout.prop(scene, "pbrbox_normal_format", text="Normal")
        options_row = layout.row(align=True)
        options_row.prop(scene, "pbrbox_uv_margin", text="UV-Rand")
        options_row.prop(scene, "pbrbox_rotate_uvs", text="Inseln drehen")
        layout.prop(scene, "pbrbox_bake_type", text="Bake-Map")
        bake_settings_box = layout.column(align=True)
        bake_settings_box.label(text="Bake-Optionen", icon="RENDER_STILL")
        bake_settings_box.prop(preferences, "bake_path", text="Ausgabeordner")
        format_row = bake_settings_box.row(align=True)
        format_row.prop(scene, "pbrbox_bake_file_format")
        depth_column = format_row.column()
        depth_column.enabled = scene.pbrbox_bake_file_format != "OPEN_EXR"
        depth_column.prop(scene, "pbrbox_bake_color_depth")
        if scene.pbrbox_bake_file_format == "OPEN_EXR":
            bake_settings_box.label(text="OpenEXR: linear, 16-Bit-Float")
        if scene.pbrbox_bake_type in {"NORMAL", "ROUGHNESS"}:
            bake_settings_box.label(text="Daten-Maps werden ohne Farbkorrektur gespeichert.")
        quality_row = bake_settings_box.row(align=True)
        quality_row.prop(scene, "pbrbox_bake_samples")
        quality_row.prop(scene, "pbrbox_bake_margin")
        bake_settings_box.prop(scene, "pbrbox_bake_margin_type")
        if scene.pbrbox_bake_type == "NORMAL":
            bake_settings_box.prop(scene, "pbrbox_bake_normal_space")
        bake_settings_box.prop(scene, "pbrbox_bake_selected_to_active")
        projection = bake_settings_box.column(align=True)
        projection.enabled = scene.pbrbox_bake_selected_to_active
        projection.prop(scene, "pbrbox_bake_max_ray_distance")
        projection.prop(scene, "pbrbox_bake_cage_extrusion")

        layout.separator()
        button_row = layout.column(align=True)
        pack = button_row.operator("pbrbox.pack_uvs", text="UVs packen", icon="UV")
        pack.margin = scene.pbrbox_uv_margin
        pack.rotate = scene.pbrbox_rotate_uvs
        bake = button_row.operator(
            "pbrbox.bake_texture",
            text="Texturen backen",
            icon="RENDER_STILL",
        )
        bake.bake_type = scene.pbrbox_bake_type
        bake.resolution = scene.pbrbox_bake_resolution
        for option_name in BAKE_OPTION_NAMES:
            setattr(bake, option_name, getattr(scene, "pbrbox_bake_" + option_name))
        ready = (
            context.active_object is not None
            and context.active_object.type == "MESH"
            and bool(context.active_object.data.uv_layers)
            and any(slot.material for slot in context.active_object.material_slots)
        )
        layout.label(
            text="Bereit · {} von {} Maps verbunden".format(connected_count, map_count)
            if ready else "Mesh mit UV-Map und Material auswählen",
            icon="CHECKMARK" if ready else "INFO",
        )


    @staticmethod
    def draw_material_settings(context, layout):
        obj = context.active_object
        material = obj.active_material if obj is not None else None
        if material is None:
            layout.label(text="Objekt mit Material auswählen.", icon="INFO")
            return
        if len(obj.material_slots) > 1:
            layout.prop(obj, "active_material_index", text="Material-Slot")
        layout.label(text=material.name, icon="MATERIAL")
        if material.node_tree is None:
            layout.label(text="Material verwendet keine Shader-Nodes.", icon="INFO")
            return
        output = next(
            (
                node for node in material.node_tree.nodes
                if node.type == "OUTPUT_MATERIAL" and node.is_active_output
            ),
            None,
        )
        surface = output.inputs["Surface"] if output is not None else None
        shader = surface.links[0].from_node if surface is not None and surface.is_linked else None
        if shader is None or shader.type != "BSDF_PRINCIPLED":
            layout.label(text="Principled BSDF am Material-Ausgang benötigt.", icon="INFO")
            return
        controls = layout.column(align=True)
        controls.enabled = material.is_editable
        for input_name, label in (
            ("Base Color", "Basisfarbe"),
            ("Roughness", "Rauheit"),
            ("Metallic", "Metall"),
            ("IOR", "Brechungsindex (IOR)"),
            ("Alpha", "Alpha"),
        ):
            socket = shader.inputs[input_name]
            if not socket.is_linked:
                controls.prop(socket, "default_value", text=label)
                continue
            node = socket.links[0].from_node
            if input_name in {"Roughness", "Metallic"} and node.type == "GAMMA":
                gamma = node.inputs["Gamma"]
                if not gamma.is_linked:
                    controls.prop(gamma, "default_value", text=label + " Gamma")
                    continue
            controls.label(text=label + ": durch Nodes gesteuert", icon="NODETREE")
        normal = shader.inputs["Normal"]
        if normal.is_linked:
            node = normal.links[0].from_node
            if node.type == "NORMAL_MAP" and not node.inputs["Strength"].is_linked:
                controls.prop(node.inputs["Strength"], "default_value", text="Normal-Stärke")
            else:
                controls.label(text="Normal: durch Nodes gesteuert", icon="NODETREE")


class PBRBOX_OT_create_node_group(bpy.types.Operator):
    bl_idname = "pbrbox.create_node_group"
    bl_label = "PBR Node-Group erstellen"
    bl_description = "Erstellt eine wiederverwendbare Shader-Node-Group mit PBR-Texture-Slots"

    def execute(self, context):
        group = bpy.data.node_groups.new("PBR Box Skin", "ShaderNodeTree")
        group.interface.new_socket("Base Color", in_out="OUTPUT", socket_type="NodeSocketColor")
        # Minimal: add Principled BSDF + Group Output
        nodes = group.nodes
        links = group.links
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (0, 0)
        out = nodes.new("ShaderNodeOutputMaterial")
        out.location = (300, 0)
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        self.report({"INFO"}, "Node-Group 'PBR Box Skin' erstellt.")
        return {"FINISHED"}


CLASSES = (
    PBRBOX_PG_LibraryEntry,
    PBRBOX_AddonPreferences,
    PBRBOX_UL_library,
    PBRBOX_OT_refresh_library,
    PBRBOX_OT_select_skin,
    PBRBOX_OT_open_texture,
    PBRBOX_OT_open_readme,
    PBRBOX_OT_create_material,
    PBRBOX_OT_preview_material,
    PBRBOX_OT_pack_uvs,
    PBRBOX_OT_bake_texture,
    PBRBOX_OT_create_node_group,
    PBRBOX_PT_library,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.pbrbox_entries = CollectionProperty(type=PBRBOX_PG_LibraryEntry)
    bpy.types.Scene.pbrbox_index = IntProperty(default=-1)
    bpy.types.Scene.pbrbox_search = StringProperty(name="Suche")
    for option_name in BAKE_OPTION_NAMES:
        setattr(
            bpy.types.Scene,
            "pbrbox_bake_" + option_name,
            PBRBOX_OT_bake_texture.__annotations__[option_name],
        )
    bpy.types.Scene.pbrbox_bake_resolution = EnumProperty(
        name="Bake-Auflösung",
        items=(
            ("512", "512 px", ""),
            ("1024", "1024 px", ""),
            ("2048", "2048 px", ""),
            ("4096", "4096 px", ""),
        ),
        default="2048",
    )
    bpy.types.Scene.pbrbox_color_space = EnumProperty(
        name="Farbraum",
        items=(
            ("sRGB", "sRGB", "Für Farbtexturen"),
            ("Non-Color", "Non-Color", "Für Daten- und Normal-Maps"),
        ),
        default="sRGB",
    )
    bpy.types.Scene.pbrbox_normal_format = EnumProperty(
        name="Normalformat",
        items=(
            ("OPENGL", "OpenGL", "Positive Y-Achse"),
            ("DIRECTX", "DirectX", "Negative Y-Achse"),
        ),
        default="OPENGL",
    )
    bpy.types.Scene.pbrbox_uv_margin = bpy.props.FloatProperty(
        name="UV-Rand",
        default=0.02,
        min=0.0,
        max=0.25,
        precision=3,
    )
    bpy.types.Scene.pbrbox_rotate_uvs = bpy.props.BoolProperty(
        name="Inseln drehen",
        default=True,
    )
    bpy.types.Scene.pbrbox_bake_type = EnumProperty(
        name="Bake-Map",
        items=(
            ("DIFFUSE", "Basisfarbe", "Nur die diffuse Farbkomponente backen"),
            ("ROUGHNESS", "Rauheit", "Rauheit backen"),
            ("NORMAL", "Normal", "Tangentenraum-Normale backen"),
            ("EMIT", "Emission", "Emission backen"),
            ("COMBINED", "Kombiniert", "Gesamtes Oberflächenergebnis backen"),
        ),
        default="DIFFUSE",
    )


def unregister():
    global PREVIEW_COLLECTION
    if PREVIEW_COLLECTION is not None:
        bpy.utils.previews.remove(PREVIEW_COLLECTION)
        PREVIEW_COLLECTION = None
    for option_name in BAKE_OPTION_NAMES:
        delattr(bpy.types.Scene, "pbrbox_bake_" + option_name)
    for property_name in (
        "pbrbox_bake_type",
        "pbrbox_rotate_uvs",
        "pbrbox_uv_margin",
        "pbrbox_normal_format",
        "pbrbox_color_space",
        "pbrbox_bake_resolution",
        "pbrbox_search",
        "pbrbox_index",
        "pbrbox_entries",
    ):
        delattr(bpy.types.Scene, property_name)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
