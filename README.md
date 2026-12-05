<img width="1900" height="778" alt="Screenshot 2026-12-05 172137" src="https://github.com/user-attachments/assets/6d5b0e02-2616-4045-ab13-92e9cbdcc225" />
# 3dArtTools pbrBox Blender Addon
Author 3dArtTools Sebastian Beindorf

Blender Addon download 
https://drive.google.com/file/d/19jqlPTdEd3Tv0oYWdN3PdbmSq3DST9gd/view?usp=drive_link

## English

Blender add-on for browsing PBR texture libraries, creating materials, packing
UV islands and baking textures. Filenames containing `gfx` numbers identify
material variants.

### Requirements and installation

- Blender **4.2.0 or newer**
- A local or accessible texture library
- A mesh for UV packing and baking; baking also requires a UV map and at least
  one material

1. In Blender, open **Edit > Preferences > Get Extensions**.
2. Select **Install from Disk** and install
   `dist\3dArtTools_pbrBox-1.0.0.zip`.
3. If necessary, enable the extension under **Add-ons**.
4. Open the 3D Viewport sidebar with `N`:
   **3dArtTools > pbrBox**.

Use **README öffnen** in the panel to open this guide. On Windows it opens in
Notepad; on other systems it opens in the associated application.

### Quick start

1. Choose the **Materialbibliothek** folder in the panel or add-on preferences
   and refresh the library.
2. Select an entry and, if desired, switch between its skin variants.
3. Select a mesh and click **Material erstellen & zuweisen**.
4. Optionally click **Vorschau** to display the material on a preview sphere.
5. Edit the active material under **Materialeinstellungen**.
6. Under **Textur-Baking & UV**, pack UV islands and bake textures as needed.

The search field filters the library. Texture rows show filenames and, when
readable, image dimensions. **Öffnen** opens a texture in its associated desktop
application. The quoted controls are the add-on's German UI labels.

### Texture library

pbrBox scans the selected folder and its subfolders. Supported formats are
PNG, JPG/JPEG, TIFF, TGA, BMP, EXR and WebP. Source files are not overwritten.

Map roles are recognized from the filename:

| Map | Recognized names |
| --- | --- |
| Base color | `basecolor`, `base_color`, `base_colour`, `albedo`, `diffuse`, `color`, `colour` |
| Roughness | `roughness`, `rough` |
| Metallic | `metallic`, `metalness`, `metal` |
| Normal | `normal`, `normalgl`, `normaldx`, `nrm`, `nor` |
| Ambient occlusion | `ao`, `occlusion`, `ambientocclusion`, `ambient_occlusion` |
| Height | `height`, `displacement`, `disp` |
| Opacity | `opacity`, `alpha` |

An optional `gfx<number>` before or after the map name identifies a skin.
Files without one use the `default` skin. Files without a recognized map name
are treated as base color.

```text
tractor_albedo_gfx1.png
tractor_roughness_gfx1.png
tractor_metallic_gfx1.png
tractor_normal_gfx1.png
tractor_gfx2_albedo.png
```

These files form the `tractor` material with the `gfx1` and `gfx2` variants.

### Materials and preview

**Material erstellen & zuweisen** creates a Principled BSDF material for the
selected skin. Base color, roughness, metallic and normal are connected to the
shader. AO, height and opacity textures are added as image nodes but are not
connected automatically.

Roughness and metallic each have a Gamma node with a default value of `1.0`.
Edit these values in the Shader Editor or under **Materialeinstellungen**.
An existing pbrBox material is reused when its texture paths are unchanged;
changing the paths rebuilds its shader graph. Unrelated materials with the same
name are not overwritten.

**Vorschau** creates or updates a sphere in the `PBR Box Previews` collection.

#### Material settings

This section edits the active material on the active object, independently of
the selected library skin. Select the desired material slot first when there are
multiple slots.

- Unconnected inputs: base color, roughness, metallic, IOR and alpha
- Connected roughness and metallic: Gamma value when a Gamma node is directly
  connected and its Gamma input is unlinked
- Connected normal map: strength when its Strength input is unlinked

Other connected inputs are marked as node-controlled. The Principled BSDF must
connect directly to the active material output. Read-only materials cannot be
edited here.

### Pack UV islands

Under **Textur-Baking & UV**, set **UV-Rand**, optionally enable
**Inseln drehen**, and select **UVs packen**:

- In Object Mode, all faces of the active mesh are packed.
- In Edit Mode, the selected faces are used.

The UV margin is separate from the pixel-based bake margin.

### Bake textures

Select a mesh with a UV map and material in **Object Mode**. Under
**Textur-Baking & UV**, set the output folder and bake options, then click
**Texturen backen**.

| Setting | Options |
| --- | --- |
| Bake map | Base color, roughness, normal, emission, combined |
| Resolution | 512, 1024, 2048 or 4096 px |
| Format | PNG, TIFF or OpenEXR |
| Bit depth | PNG/TIFF: 8 or 16 bits; OpenEXR: 16-bit float |
| Color space | sRGB or Non-Color; normal and roughness always use Non-Color |
| Normal format | OpenGL or DirectX, with different Y directions |
| Normal space | Tangent or object |
| Samples | Cycles samples; `0` uses the scene setting |
| Bake margin | Pixel margin and method: Extend or Adjacent Faces |

For **Selected to Active**, select the source meshes first and the UV-mapped
target mesh last so that it is active. A ray distance of `0` is unlimited; cage
extrusion expands the projection surface. A separate cage object is not used.

Bakes are saved in the selected output folder; a numbered filename is used
instead of overwriting an existing file. Temporary bake nodes are removed and
the render engine and samples are restored. Additional operator options are
available through `F9` after execution.

### Build the package

Run from the shared Blender project directory with Python 3.11 or newer:

```powershell
python build_all.py
```

The script builds and verifies the project add-ons in `dist`. Optionally,
`python build_all.py --clean` removes listed obsolete archives and generated
Python caches after successful verification.

### Tests

Run the smoke test in Blender from the shared project directory. If necessary,
use the full path to the Blender executable:

```powershell
blender --background --factory-startup --python-exit-code 1 --python "3dArtTools pbrBox\tests\test_pbrbox.py"
```

### License

GPL-3.0-or-later

---

## Deutsch

Blender-Add-on zum Verwalten von PBR-Texturbibliotheken, Erstellen von
Materialien, Packen von UV-Inseln und Backen von Texturen. Dateinamen mit
`gfx`-Nummern werden als Materialvarianten erkannt.

## Voraussetzungen und Installation

- Blender **4.2.0 oder neuer**
- Eine lokale oder erreichbare Texturbibliothek
- Für UV-Packing und Baking: ein Mesh; fürs Baking zusätzlich eine UV-Map und
  mindestens ein Material

1. In Blender **Edit > Preferences > Get Extensions** öffnen.
2. Im Menü **Install from Disk** wählen und
   `dist\3dArtTools_pbrBox-1.0.0.zip` installieren.
3. Die Erweiterung gegebenenfalls unter **Add-ons** aktivieren.
4. Im 3D-Viewport mit `N` die Seitenleiste öffnen:
   **3dArtTools > pbrBox**.

Mit **README öffnen** im Panel wird diese Anleitung geöffnet: unter Windows
in Notepad, auf anderen Systemen in der zugehörigen Anwendung.

## Schnellstart

1. Im Panel oder in den Add-on-Einstellungen den Ordner der
   **Materialbibliothek** wählen und die Bibliothek aktualisieren.
2. Einen Eintrag auswählen und gegebenenfalls zwischen dessen Skin-Varianten
   wechseln.
3. Ein Mesh auswählen und **Material erstellen & zuweisen** anklicken.
4. Optional über **Vorschau** das Material auf einer Vorschaukugel anzeigen.
5. Unter **Materialeinstellungen** das aktive Material bearbeiten.
6. Unter **Textur-Baking & UV** bei Bedarf UV-Inseln packen und Texturen backen.

Die Bibliothek kann über das Suchfeld gefiltert werden. Die Texturliste zeigt
Dateinamen und, sofern lesbar, Bildabmessungen. **Öffnen** startet die
zugehörige Desktop-Anwendung für die jeweilige Textur.

## Texturbibliothek

pbrBox durchsucht den gewählten Ordner und seine Unterordner. Unterstützt werden
PNG, JPG/JPEG, TIFF, TGA, BMP, EXR und WebP. Die Quelldateien werden nicht
überschrieben.

Die Map-Rolle wird anhand des Dateinamens erkannt:

| Map | Erkannte Bezeichnungen |
| --- | --- |
| Basisfarbe | `basecolor`, `base_color`, `base_colour`, `albedo`, `diffuse`, `color`, `colour` |
| Rauheit | `roughness`, `rough` |
| Metall | `metallic`, `metalness`, `metal` |
| Normal | `normal`, `normalgl`, `normaldx`, `nrm`, `nor` |
| Ambient Occlusion | `ao`, `occlusion`, `ambientocclusion`, `ambient_occlusion` |
| Höhe | `height`, `displacement`, `disp` |
| Deckkraft | `opacity`, `alpha` |

Ein optionales `gfx<number>` vor oder nach der Map-Bezeichnung kennzeichnet den
Skin. Ohne `gfx`-Kennzeichnung wird der Skin `default` verwendet. Dateien ohne
erkannte Map-Bezeichnung gelten als Basisfarbe.

```text
tractor_albedo_gfx1.png
tractor_roughness_gfx1.png
tractor_metallic_gfx1.png
tractor_normal_gfx1.png
tractor_gfx2_albedo.png
```

Diese Dateien bilden das Material `tractor` mit den Varianten `gfx1` und `gfx2`.

## Materialien und Vorschau

**Material erstellen & zuweisen** erzeugt ein Material mit Principled BSDF für
den ausgewählten Skin. Basisfarbe, Rauheit, Metall und Normal werden mit dem
Shader verbunden. AO-, Höhen- und Deckkraft-Texturen werden als Bild-Nodes
angelegt, aber nicht automatisch mit dem Shader verbunden.

Rauheit und Metall erhalten jeweils einen Gamma-Node mit dem Standardwert `1.0`.
Die Werte lassen sich im Shader Editor oder unter **Materialeinstellungen**
anpassen. Ein vorhandenes pbrBox-Material mit unveränderten Texturpfaden wird
wiederverwendet; Änderungen an den Quellpfaden bauen dessen Shader-Netzwerk neu
auf. Fremde Materialien mit gleichem Namen werden nicht überschrieben.

**Vorschau** erstellt oder aktualisiert eine Kugel in der Collection
`PBR Box Previews`.

### Materialeinstellungen

Der Bereich bearbeitet das aktive Material des aktiven Objekts, unabhängig vom
ausgewählten Bibliotheks-Skin. Bei mehreren Material-Slots zuerst den
gewünschten Slot auswählen.

- Nicht verbundene Eingänge: Basisfarbe, Rauheit, Metall, IOR und Alpha
- Verbundene Rauheit und Metall: Gamma-Wert, sofern ein Gamma-Node direkt
  angeschlossen und dessen Gamma-Eingang nicht verbunden ist
- Verbundene Normal Map: Stärke, sofern deren Stärke-Eingang nicht verbunden ist

Andere verbundene Eingänge werden als node-gesteuert angezeigt. Der Principled
BSDF muss direkt am aktiven Materialausgang angeschlossen sein. Schreibgeschützte
Materialien können dort nicht bearbeitet werden.

## UV-Inseln packen

Unter **Textur-Baking & UV** den **UV-Rand** und optional **Inseln drehen**
einstellen und **UVs packen** wählen:

- Im Object Mode werden alle Flächen des aktiven Meshes gepackt.
- Im Edit Mode werden die ausgewählten Flächen verwendet.

Der UV-Rand ist unabhängig vom pixelbasierten Bake-Rand.

## Texturen backen

Ein Mesh mit UV-Map und Material im **Object Mode** auswählen. Unter
**Textur-Baking & UV** den Ausgabeordner und die Bake-Optionen einstellen und
**Texturen backen** anklicken.

| Einstellung | Optionen |
| --- | --- |
| Bake-Map | Basisfarbe, Rauheit, Normal, Emission, Kombiniert |
| Auflösung | 512, 1024, 2048 oder 4096 px |
| Format | PNG, TIFF oder OpenEXR |
| Farbtiefe | PNG/TIFF: 8 oder 16 Bit; OpenEXR: 16-Bit-Float |
| Farbraum | sRGB oder Non-Color; Normal und Rauheit immer Non-Color |
| Normalformat | OpenGL oder DirectX, mit unterschiedlicher Y-Richtung |
| Normalraum | Tangentenraum oder Objektraum |
| Samples | Cycles-Samples; `0` übernimmt die Szeneneinstellung |
| Bake-Rand | Pixelabstand und Methode: Erweitern oder Angrenzende Flächen |

Für **Selected to Active** zuerst die Quell-Meshes und zuletzt das UV-gemappte
Ziel-Mesh auswählen, sodass es aktiv ist. Ray-Distanz `0` bedeutet unbegrenzt;
der Cage-Abstand vergrößert die Projektionsoberfläche. Ein separates Cage-Objekt
wird nicht verwendet.

Die Bake-Dateien werden im gewählten Ausgabeordner gespeichert; vorhandene
Dateien erhalten stattdessen einen nummerierten Nachfolger. Temporäre Bake-Nodes
werden entfernt und Render-Engine sowie Samples wiederhergestellt. Weitere
Operatoroptionen sind nach der Ausführung über `F9` erreichbar.

## Paket bauen

Im gemeinsamen Blender-Projektordner mit Python 3.11 oder neuer:

```powershell
python build_all.py
```

Das Skript baut und prüft die Projekt-Add-ons im Verzeichnis `dist`.
Optional entfernt `python build_all.py --clean` nach erfolgreicher Prüfung
aufgelistete veraltete Archive und generierte Python-Caches.

## Tests

Der Smoke-Test läuft in Blender. Den Befehl im gemeinsamen Projektordner
ausführen; bei Bedarf den vollständigen Pfad zur Blender-EXE verwenden:

```powershell
blender --background --factory-startup --python-exit-code 1 --python "3dArtTools pbrBox\tests\test_pbrbox.py"
```

## Lizenz

GPL-3.0-or-later
