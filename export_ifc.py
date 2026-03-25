import ifcopenshell
import ifcopenshell.util.element as el
import sys

model = ifcopenshell.open(sys.argv[1])
out = []

out.append("# Сводка IFC: Тула, ЖуковПарк, Дом 3")
out.append("Revit 2019, IFC2X3, 15919 элементов")
out.append("")

out.append("## Этажи")
for s in sorted(model.by_type("IfcBuildingStorey"), key=lambda x: x.Elevation or 0):
    out.append("- %s (отм. %s)" % (s.Name, s.Elevation))

def get_layers(elem):
    mat = el.get_material(elem)
    layers = []
    if mat:
        ml = getattr(mat, "MaterialLayers", None)
        if not ml:
            fs = getattr(mat, "ForLayerSet", None)
            if fs:
                ml = getattr(fs, "MaterialLayers", None)
        if ml:
            for la in ml:
                n = la.Material.Name if la.Material else "?"
                layers.append("%s: %smm" % (n, la.LayerThickness))
    return layers

out.append("")
out.append("## Типы стен")
wt = {}
for w in model.by_type("IfcWallStandardCase") + model.by_type("IfcWall"):
    layers = get_layers(w)
    tn = w.Name.split(":")[1].strip() if ":" in (w.Name or "") else (w.Name or "?")
    if tn not in wt:
        wt[tn] = {"cnt": 0, "layers": layers}
    wt[tn]["cnt"] += 1
for t in sorted(wt, key=lambda x: -wt[x]["cnt"]):
    info = wt[t]
    ls = " | ".join(info["layers"]) if info["layers"] else "-"
    out.append("- %s (x%d): %s" % (t, info["cnt"], ls))

out.append("")
out.append("## Типы перекрытий")
st = {}
for s in model.by_type("IfcSlab"):
    layers = get_layers(s)
    tn = s.Name.split(":")[1].strip() if ":" in (s.Name or "") else (s.Name or "?")
    if tn not in st:
        st[tn] = {"cnt": 0, "layers": layers}
    st[tn]["cnt"] += 1
for t in sorted(st, key=lambda x: -st[x]["cnt"]):
    info = st[t]
    ls = " | ".join(info["layers"]) if info["layers"] else "-"
    out.append("- %s (x%d): %s" % (t, info["cnt"], ls))

out.append("")
out.append("## Типы дверей (топ-15)")
dt = {}
for d in model.by_type("IfcDoor"):
    tn = d.Name.split(":")[1].strip() if ":" in (d.Name or "") else (d.Name or "?")
    dt[tn] = dt.get(tn, 0) + 1
for t in sorted(dt, key=lambda x: -dt[x])[:15]:
    out.append("- %s (x%d)" % (t, dt[t]))

out.append("")
out.append("## Типы окон")
wnt = {}
for w in model.by_type("IfcWindow"):
    tn = w.Name.split(":")[1].strip() if ":" in (w.Name or "") else (w.Name or "?")
    wnt[tn] = wnt.get(tn, 0) + 1
for t in sorted(wnt, key=lambda x: -wnt[x]):
    out.append("- %s (x%d)" % (t, wnt[t]))

result = "\n".join(out)
with open(sys.argv[1].replace(".ifc", "_summary.md"), "w") as f:
    f.write(result)
print("Done: %d lines" % len(out))
