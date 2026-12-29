# services/bom_service.py
from engines.mfg.process_compare import compare_processes, resolve_material


def _estimate_unit_metrics(revision) -> tuple[float, float]:
    """Return (unit_mass_kg, est_unit_cost_usd) for a component revision."""
    mass_kg = float(revision.weight_kg) if revision.weight_kg else 0.0
    g = revision.geometry_features
    if mass_kg == 0.0 and g and g.volume_mm3:
        mat = resolve_material(revision.material_name)
        vol_cm3 = float(g.volume_mm3) / 1000.0
        mass_kg = (vol_cm3 * mat["density_g_cm3"]) / 1000.0

    unit_cost = 0.0
    if g and g.volume_mm3:
        geom_dict = {
            "volume_mm3": g.volume_mm3,
            "surface_area_mm2": g.surface_area_mm2,
            "sorted_bbox_mm": g.sorted_bbox_mm,
            "face_count": g.face_count,
        }
        estimates = compare_processes(
            geom_dict,
            material_name=revision.material_name,
            batch_qty=100,
        )
        feasible = [e for e in estimates if e.feasible]
        if feasible:
            unit_cost = min(e.total_unit_cost_usd for e in feasible)

    return round(mass_kg, 4), round(unit_cost, 2)


def build_bom_tree_rows(component_links) -> tuple[list[dict], float, float]:
    """
    Flatten hierarchical ProjectComponent links into ordered, indented BOM rows.
    Returns (rows, total_project_mass_kg, total_project_cost_usd).
    """
    links_by_id = {lnk.id: lnk for lnk in component_links}
    children_map: dict[int | None, list] = {}

    for lnk in component_links:
        pid = lnk.parent_link_id if lnk.parent_link_id in links_by_id else None
        children_map.setdefault(pid, []).append(lnk)

    rows: list[dict] = []
    total_mass = 0.0
    total_cost = 0.0

    def walk(parent_id: int | None, depth: int, parent_eff_qty: int):
        nonlocal total_mass, total_cost
        for lnk in children_map.get(parent_id, []):
            rev = lnk.revision
            comp = rev.component
            eff_qty = lnk.quantity * parent_eff_qty
            unit_mass, unit_cost = _estimate_unit_metrics(rev)
            ext_mass = round(unit_mass * eff_qty, 4)
            ext_cost = round(unit_cost * eff_qty, 2)

            total_mass += ext_mass
            total_cost += ext_cost

            indent = " " * depth + ("↳ " if depth > 0 else "")
            rows.append({
                "BOM Level": f"L{depth}",
                "Part / Assembly": f"{indent}{comp.component_code} — {comp.name}",
                "Rev": rev.revision_code,
                "Qty (Local)": lnk.quantity,
                "Qty (Total)": eff_qty,
                "Unit Mass (kg)": unit_mass if unit_mass > 0 else "—",
                "Ext. Mass (kg)": ext_mass if ext_mass > 0 else "—",
                "Est. Unit ($)": unit_cost if unit_cost > 0 else "—",
                "Est. Total ($)": ext_cost if ext_cost > 0 else "—",
                "Usage": lnk.usage_type.value.upper(),
            })
            walk(lnk.id, depth + 1, eff_qty)

    walk(None, 0, 1)
    return rows, round(total_mass, 4), round(total_cost, 2)
