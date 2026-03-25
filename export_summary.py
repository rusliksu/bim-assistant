import ifcopenshell
import ifcopenshell.util.element as el
import sys, json

model = ifcopenshell.open(sys.argv[1])

output = []

# Storeys
output.append("# Этажи")
storeys = model.by_type("IfcBuildingStorey")
storey_map = {}
for s in sorted(storeys, key=lambda x: x.Elevation or 0):
    output.append(f"- {s.Name} (отм. {s.Elevation})")
    storey_map[s.id()] = s.Name

# Get storey for element
def get_storey(elem):
    for rel in getattr(elem, "ContainedInStructure", []) or []:
        if rel.is_a("IfcRelContainedInSpatialStructure"):
            struct = rel.RelatingStructure
            if struct.is_a("IfcBuildingStorey"):
                return struct.Name
    # Try decomposes
    for rel in getattr(elem, "Decomposes", []) or []:
        if hasattr(rel, "RelatingObject"):
            obj = rel.RelatingObject
            if obj.is_a("IfcBuildingStorey"):
                return obj.Name
    return "?"

# Walls summary by type
output.append("\n# Типы стен")
wall_types = {}
for w in model.by_type("IfcWallStandardCase") + model.by_type("IfcWall"):
    mat = el.get_material(w)
    layers = []
    if mat:
        if hasattr(mat, "MaterialLayers"):
            for l in mat.MaterialLayers:
                name = l.Material.Name if l.Material else "?"
                layers.append(f"{name}: {l.LayerThickness}мм")
        elif hasattr(mat, "ForLayerSet"):
            ls = mat.ForLayerSet
            if ls and hasattr(ls, "MaterialLayers"):
                for l in ls.MaterialLayers:
                    name = l.Material.Name if l.Material else "?"
                    layers.append(f"{name}: {l.LayerThickness}мм")
    type_name = w.Name.split(":")[1] if ":" in (w.Name or "") else (w.Name or "?")
    type_name = type_name.strip()
    if type_name not in wall_types:
        wall_types[type_name] = {"count": 0, "layers": layers}
    wall_types[type_name]["count"] += 1

for t, info in sorted(wall_types.items(), key=lambda x: -x[1]["count"]):
    layers_str = " | ".join(info["layers"]) if info["layers"] else "нет данных"
    output.append(f"- **{t}** (x{info[count]}): {layers_str}")

# Slabs summary by type
output.append("\n# Типы перекрытий")
slab_types = {}
for s in model.by_type("IfcSlab"):
    mat = el.get_material(s)
    layers = []
    if mat:
        if hasattr(mat, "MaterialLayers"):
            for l in mat.MaterialLayers:
                name = l.Material.Name if l.Material else "?"
                layers.append(f"{name}: {l.LayerThickness}мм")
        elif hasattr(mat, "ForLayerSet"):
            ls = mat.ForLayerSet
            if ls and hasattr(ls, "MaterialLayers"):
                for l in ls.MaterialLayers:
                    name = l.Material.Name if l.Material else "?"
                    layers.append(f"{name}: {l.LayerThickness}мм")
    type_name = s.Name.split(":")[1] if ":" in (s.Name or "") else (s.Name or "?")
    type_name = type_name.strip()
    if type_name not in slab_types:
        slab_types[type_name] = {"count": 0, "layers": layers}
    slab_types[type_name]["count"] += 1

for t, info in sorted(slab_types.items(), key=lambda x: -x[1]["count"]):
    layers_str = " | ".join(info["layers"]) if info["layers"] else "нет данных"
    output.append(f"- **{t}** (x{info[count]}): {layers_str}")

# Doors summary
output.append("\n# Двери")
door_types = {}
for d in model.by_type("IfcDoor"):
    type_name = d.Name.split(":")[1] if ":" in (d.Name or "") else (d.Name or "?")
    type_name = type_name.strip()
    door_types[type_name] = door_types.get(type_name, 0) + 1
for t, c in sorted(door_types.items(), key=lambda x: -x[1])[:15]:
    output.append(f"- {t} (x{c})")

# Windows summary
output.append("\n# Окна")
win_types = {}
for w in model.by_type("IfcWindow"):
    type_name = w.Name.split(":")[1] if ":" in (w.Name or "") else (w.Name or "?")
    type_name = type_name.strip()
    win_types[type_name] = win_types.get(type_name, 0) + 1
for t, c in sorted(win_types.items(), key=lambda x: -x[1])[:10]:
    output.append(f"- {t} (x{c})")

# Spaces (rooms)
output.append("\n# Помещения (первые 30)")
spaces = model.by_type("IfcSpace")[:30]
for sp in spaces:
    storey = get_storey(sp)
    output.append(f"- {sp.Name or sp.LongName or ?} ({storey})")

print("\n".join(output))
