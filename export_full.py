import ifcopenshell
import ifcopenshell.util.element as el
import sys
from collections import defaultdict

model = ifcopenshell.open(sys.argv[1])
out = []

out.append("# Полные данные IFC: Тула, ЖуковПарк, Дом 3")
out.append("Revit 2019, IFC2X3, 15919 элементов")
out.append("")

# Storey mapping
storeys = sorted(model.by_type("IfcBuildingStorey"), key=lambda x: x.Elevation or 0)
storey_names = {s.id(): s.Name for s in storeys}

def get_storey(elem):
    for rel in model.get_inverse(elem):
        if rel.is_a("IfcRelContainedInSpatialStructure"):
            s = rel.RelatingStructure
            if s.is_a("IfcBuildingStorey"):
                return s.Name
    return "?"

def get_layers(elem):
    mat = el.get_material(elem)
    if not mat:
        return "-"
    ml = getattr(mat, "MaterialLayers", None)
    if not ml:
        fs = getattr(mat, "ForLayerSet", None)
        if fs:
            ml = getattr(fs, "MaterialLayers", None)
    if not ml:
        if hasattr(mat, "Name"):
            return mat.Name
        return "-"
    parts = []
    for la in ml:
        n = la.Material.Name if la.Material else "?"
        parts.append("%s: %smm" % (n, la.LayerThickness))
    return " | ".join(parts)

# Walls per storey
out.append("## Стены по этажам")
walls_by_storey = defaultdict(lambda: defaultdict(int))
wall_layers = {}
for w in model.by_type("IfcWallStandardCase") + model.by_type("IfcWall"):
    storey = get_storey(w)
    tn = w.Name.split(":")[1].strip() if ":" in (w.Name or "") else (w.Name or "?")
    walls_by_storey[storey][tn] += 1
    if tn not in wall_layers:
        wall_layers[tn] = get_layers(w)

for s in storeys:
    sn = s.Name
    if sn not in walls_by_storey:
        continue
    out.append("")
    out.append("### %s" % sn)
    for tn, cnt in sorted(walls_by_storey[sn].items(), key=lambda x: -x[1]):
        out.append("- %s (x%d): %s" % (tn, cnt, wall_layers.get(tn, "-")))

# Slabs per storey
out.append("")
out.append("## Перекрытия по этажам")
slabs_by_storey = defaultdict(lambda: defaultdict(int))
slab_layers = {}
for sl in model.by_type("IfcSlab"):
    storey = get_storey(sl)
    tn = sl.Name.split(":")[1].strip() if ":" in (sl.Name or "") else (sl.Name or "?")
    slabs_by_storey[storey][tn] += 1
    if tn not in slab_layers:
        slab_layers[tn] = get_layers(sl)

for s in storeys:
    sn = s.Name
    if sn not in slabs_by_storey:
        continue
    out.append("")
    out.append("### %s" % sn)
    for tn, cnt in sorted(slabs_by_storey[sn].items(), key=lambda x: -x[1]):
        out.append("- %s (x%d): %s" % (tn, cnt, slab_layers.get(tn, "-")))

# Doors per storey
out.append("")
out.append("## Двери по этажам")
doors_by_storey = defaultdict(lambda: defaultdict(int))
for d in model.by_type("IfcDoor"):
    storey = get_storey(d)
    tn = d.Name.split(":")[1].strip() if ":" in (d.Name or "") else (d.Name or "?")
    doors_by_storey[storey][tn] += 1

for s in storeys:
    sn = s.Name
    if sn not in doors_by_storey:
        continue
    out.append("")
    out.append("### %s" % sn)
    for tn, cnt in sorted(doors_by_storey[sn].items(), key=lambda x: -x[1]):
        out.append("- %s (x%d)" % (tn, cnt))

# Windows per storey
out.append("")
out.append("## Окна по этажам")
wins_by_storey = defaultdict(lambda: defaultdict(int))
for w in model.by_type("IfcWindow"):
    storey = get_storey(w)
    tn = w.Name.split(":")[1].strip() if ":" in (w.Name or "") else (w.Name or "?")
    wins_by_storey[storey][tn] += 1

for s in storeys:
    sn = s.Name
    if sn not in wins_by_storey:
        continue
    out.append("")
    out.append("### %s" % sn)
    for tn, cnt in sorted(wins_by_storey[sn].items(), key=lambda x: -x[1]):
        out.append("- %s (x%d)" % (tn, cnt))

result = "\n".join(out)
outfile = sys.argv[1].replace(".ifc", "_full.md")
with open(outfile, "w") as f:
    f.write(result)
print("Done: %d lines" % len(out))
