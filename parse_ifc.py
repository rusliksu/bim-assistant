import ifcopenshell
import ifcopenshell.util.element as el
import json, sys, time

print("Loading IFC...")
t0 = time.time()
model = ifcopenshell.open(sys.argv[1] if len(sys.argv) > 1 else "section1.ifc")
print(f"Loaded in {time.time()-t0:.1f}s")

# Basic info
print(f"\nSchema: {model.schema}")
project = model.by_type("IfcProject")
if project:
    p = project[0]
    print(f"Project: {p.Name}")

# Buildings
for b in model.by_type("IfcBuilding"):
    print(f"\nBuilding: {b.Name}")
    
# Storeys (floors)
storeys = model.by_type("IfcBuildingStorey")
print(f"\nStoreys ({len(storeys)}):")
for s in sorted(storeys, key=lambda x: x.Elevation or 0):
    print(f"  {s.Name} (elevation: {s.Elevation})")

# Element summary
types = {}
for e in model.by_type("IfcProduct"):
    t = e.is_a()
    types[t] = types.get(t, 0) + 1

print(f"\nElement types ({sum(types.values())} total):")
for t, c in sorted(types.items(), key=lambda x: -x[1])[:20]:
    print(f"  {t}: {c}")

# Sample: walls with materials
print(f"\n--- Sample: first 5 walls with materials ---")
walls = model.by_type("IfcWall")[:5]
for w in walls:
    print(f"\nWall: {w.Name}")
    mat = el.get_material(w)
    if mat:
        if hasattr(mat, "MaterialLayers"):
            for layer in mat.MaterialLayers:
                name = layer.Material.Name if layer.Material else "?"
                print(f"  Layer: {name} — {layer.LayerThickness}mm")
        elif hasattr(mat, "ForLayerSet"):
            ls = mat.ForLayerSet
            if ls and hasattr(ls, "MaterialLayers"):
                for layer in ls.MaterialLayers:
                    name = layer.Material.Name if layer.Material else "?"
                    print(f"  Layer: {name} — {layer.LayerThickness}mm")
        elif hasattr(mat, "Name"):
            print(f"  Material: {mat.Name}")
    # Property sets
    psets = el.get_psets(w)
    for pname, props in list(psets.items())[:3]:
        print(f"  PSet [{pname}]:")
        for pk, pv in list(props.items())[:5]:
            if pk != "id":
                print(f"    {pk}: {pv}")

# Sample: slabs (floors/ceilings)
print(f"\n--- Sample: first 5 slabs ---")
slabs = model.by_type("IfcSlab")[:5]
for s in slabs:
    print(f"\nSlab: {s.Name}")
    mat = el.get_material(s)
    if mat:
        if hasattr(mat, "MaterialLayers"):
            for layer in mat.MaterialLayers:
                name = layer.Material.Name if layer.Material else "?"
                print(f"  Layer: {name} — {layer.LayerThickness}mm")
        elif hasattr(mat, "ForLayerSet"):
            ls = mat.ForLayerSet
            if ls and hasattr(ls, "MaterialLayers"):
                for layer in ls.MaterialLayers:
                    name = layer.Material.Name if layer.Material else "?"
                    print(f"  Layer: {name} — {layer.LayerThickness}mm")
        elif hasattr(mat, "Name"):
            print(f"  Material: {mat.Name}")

print(f"\nDone in {time.time()-t0:.1f}s total")
