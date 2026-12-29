# engines/mfg/process_compare.py
from dataclasses import dataclass
from typing import Optional


# Material lookup: density (g/cm3), approximate raw cost ($/kg), family for feasibility gating
MATERIAL_DB: dict[str, dict] = {
    # --- Ferrous Metals ---
    "mild steel": {"density_g_cm3": 7.85, "cost_per_kg": 1.80, "family": "ferrous"},
    "1018": {"density_g_cm3": 7.87, "cost_per_kg": 2.00, "family": "ferrous"},
    "1020": {"density_g_cm3": 7.87, "cost_per_kg": 2.00, "family": "ferrous"},
    "1045": {"density_g_cm3": 7.85, "cost_per_kg": 2.30, "family": "ferrous"},
    "en8": {"density_g_cm3": 7.84, "cost_per_kg": 2.30, "family": "ferrous"},
    "4140": {"density_g_cm3": 7.85, "cost_per_kg": 3.20, "family": "ferrous"},
    "4340": {"density_g_cm3": 7.85, "cost_per_kg": 3.80, "family": "ferrous"},
    "en24": {"density_g_cm3": 7.84, "cost_per_kg": 3.80, "family": "ferrous"},
    "tool steel": {"density_g_cm3": 7.80, "cost_per_kg": 7.50, "family": "ferrous"},
    "d2": {"density_g_cm3": 7.70, "cost_per_kg": 8.00, "family": "ferrous"},
    "h13": {"density_g_cm3": 7.80, "cost_per_kg": 9.00, "family": "ferrous"},
    "p20": {"density_g_cm3": 7.81, "cost_per_kg": 6.00, "family": "ferrous"},
    "304": {"density_g_cm3": 7.93, "cost_per_kg": 4.80, "family": "ferrous"},
    "316": {"density_g_cm3": 7.92, "cost_per_kg": 6.20, "family": "ferrous"},
    "17-4": {"density_g_cm3": 7.80, "cost_per_kg": 10.50, "family": "ferrous"},
    "410": {"density_g_cm3": 7.75, "cost_per_kg": 4.50, "family": "ferrous"},
    "440c": {"density_g_cm3": 7.65, "cost_per_kg": 6.50, "family": "ferrous"},
    "stainless": {"density_g_cm3": 8.00, "cost_per_kg": 5.50, "family": "ferrous"},
    "cast iron": {"density_g_cm3": 7.20, "cost_per_kg": 1.60, "family": "ferrous"},
    "ductile iron": {"density_g_cm3": 7.20, "cost_per_kg": 1.80, "family": "ferrous"},
    "steel": {"density_g_cm3": 7.85, "cost_per_kg": 2.50, "family": "ferrous"},

    # --- Non-Ferrous Metals ---
    "6061": {"density_g_cm3": 2.70, "cost_per_kg": 4.50, "family": "non_ferrous"},
    "7075": {"density_g_cm3": 2.81, "cost_per_kg": 7.50, "family": "non_ferrous"},
    "2024": {"density_g_cm3": 2.78, "cost_per_kg": 7.00, "family": "non_ferrous"},
    "1060": {"density_g_cm3": 2.71, "cost_per_kg": 3.80, "family": "non_ferrous"},
    "aluminum": {"density_g_cm3": 2.70, "cost_per_kg": 4.20, "family": "non_ferrous"},
    "aluminium": {"density_g_cm3": 2.70, "cost_per_kg": 4.20, "family": "non_ferrous"},
    "copper": {"density_g_cm3": 8.94, "cost_per_kg": 11.50, "family": "non_ferrous"},
    "brass": {"density_g_cm3": 8.50, "cost_per_kg": 8.00, "family": "non_ferrous"},
    "bronze": {"density_g_cm3": 8.80, "cost_per_kg": 10.50, "family": "non_ferrous"},
    "zinc": {"density_g_cm3": 7.14, "cost_per_kg": 3.50, "family": "non_ferrous"},
    "magnesium": {"density_g_cm3": 1.74, "cost_per_kg": 5.50, "family": "non_ferrous"},
    "lead": {"density_g_cm3": 11.34, "cost_per_kg": 2.50, "family": "non_ferrous"},
    "tin": {"density_g_cm3": 7.29, "cost_per_kg": 32.00, "family": "non_ferrous"},

    # --- Titanium & Superalloys ---
    "ti-6al-4v": {"density_g_cm3": 4.43, "cost_per_kg": 38.00, "family": "titanium"},
    "titanium": {"density_g_cm3": 4.43, "cost_per_kg": 35.00, "family": "titanium"},
    "inconel": {"density_g_cm3": 8.19, "cost_per_kg": 48.00, "family": "titanium"},
    "monel": {"density_g_cm3": 8.80, "cost_per_kg": 32.00, "family": "titanium"},
    "tungsten": {"density_g_cm3": 19.30, "cost_per_kg": 65.00, "family": "titanium"},

    # --- Engineering Polymers ---
    "peek": {"density_g_cm3": 1.32, "cost_per_kg": 110.00, "family": "polymer"},
    "ptfe": {"density_g_cm3": 2.15, "cost_per_kg": 22.00, "family": "polymer"},
    "teflon": {"density_g_cm3": 2.15, "cost_per_kg": 22.00, "family": "polymer"},
    "delrin": {"density_g_cm3": 1.41, "cost_per_kg": 8.50, "family": "polymer"},
    "acetal": {"density_g_cm3": 1.41, "cost_per_kg": 8.50, "family": "polymer"},
    "pom": {"density_g_cm3": 1.41, "cost_per_kg": 8.50, "family": "polymer"},
    "pa12": {"density_g_cm3": 1.01, "cost_per_kg": 45.00, "family": "polymer"},
    "nylon": {"density_g_cm3": 1.14, "cost_per_kg": 12.00, "family": "polymer"},
    "polycarbonate": {"density_g_cm3": 1.20, "cost_per_kg": 7.50, "family": "polymer"},
    "pmma": {"density_g_cm3": 1.18, "cost_per_kg": 6.00, "family": "polymer"},
    "acrylic": {"density_g_cm3": 1.18, "cost_per_kg": 6.00, "family": "polymer"},
    "abs": {"density_g_cm3": 1.05, "cost_per_kg": 4.50, "family": "polymer"},
    "hdpe": {"density_g_cm3": 0.95, "cost_per_kg": 2.80, "family": "polymer"},
    "uhmw": {"density_g_cm3": 0.93, "cost_per_kg": 6.50, "family": "polymer"},
    "polypropylene": {"density_g_cm3": 0.91, "cost_per_kg": 2.50, "family": "polymer"},
    "pvc": {"density_g_cm3": 1.40, "cost_per_kg": 3.00, "family": "polymer"},
    "polymer": {"density_g_cm3": 1.05, "cost_per_kg": 10.00, "family": "polymer"},
}


def resolve_material(material_name: Optional[str]) -> dict:
    """Fuzzy-match a user-entered material name against MATERIAL_DB (longest key wins)."""
    if not material_name:
        return {
            "name": "Default Steel (assumed)",
            "density_g_cm3": 7.85,
            "cost_per_kg": 2.50,
            "family": "ferrous",
            "matched": False,
        }
    key = material_name.lower()
    # Match longest token first so '316' or 'mild steel' beats generic 'steel'
    for token in sorted(MATERIAL_DB.keys(), key=len, reverse=True):
        if token in key:
            return {"name": material_name, **MATERIAL_DB[token], "matched": True}
    return {
        "name": f"{material_name} (default steel assumed)",
        "density_g_cm3": 7.85,
        "cost_per_kg": 3.00,
        "family": "ferrous",
        "matched": False,
    }


@dataclass
class ProcessEstimate:
    process: str
    category: str
    feasible: bool
    feasibility_note: str
    material_mass_kg: float
    material_utilization_pct: float
    tooling_cost_usd: float
    unit_material_cost_usd: float
    unit_processing_cost_usd: float
    total_unit_cost_usd: float
    total_batch_cost_usd: float
    lead_time_range: str
    tolerance_band: str
    surface_finish_ra: str
    tradeoff_note: str


def compare_processes(
    geom: dict,
    material_name: Optional[str] = None,
    batch_qty: int = 100,
) -> list[ProcessEstimate]:
    """
    Evaluate all 5 manufacturing processes against extracted OpenCascade CAD geometry.
    Does not force a single winner—returns an objective side-by-side comparison.
    """
    batch_qty = max(1, int(batch_qty))
    vol_mm3 = float(geom.get("volume_mm3", 0.0))
    area_mm2 = float(geom.get("surface_area_mm2", 0.0))
    sorted_bbox = geom.get("sorted_bbox_mm", [0.0, 0.0, 0.0])
    face_count = int(geom.get("face_count", 0))

    bbox_vol_mm3 = (
        sorted_bbox[0] * sorted_bbox[1] * sorted_bbox[2]
        if len(sorted_bbox) == 3
        else vol_mm3
    )
    bbox_vol_mm3 = max(bbox_vol_mm3, vol_mm3, 1.0)
    vol_cm3 = max(vol_mm3 / 1000.0, 0.001)
    bbox_cm3 = bbox_vol_mm3 / 1000.0

    mat = resolve_material(material_name)
    density = mat["density_g_cm3"]
    cost_per_kg = mat["cost_per_kg"]
    family = mat["family"]

    net_mass_kg = (vol_cm3 * density) / 1000.0
    bbox_mass_kg = (bbox_cm3 * density) / 1000.0

    # Complexity factor from face count & surface-area-to-volume ratio
    sa_vol_ratio = area_mm2 / max(vol_mm3, 1.0)
    complexity = 1.0 + min(face_count / 120.0, 2.5) + min(sa_vol_ratio * 0.8, 1.5)

    results: list[ProcessEstimate] = []

    # 1. CNC Machining
    cnc_util = (vol_mm3 / bbox_vol_mm3) * 100.0
    cnc_mat_cost = bbox_mass_kg * cost_per_kg * 1.15
    cnc_tooling = 150.0  # soft jaws / fixture setup
    cnc_proc_cost = (12.0 + (bbox_vol_mm3 - vol_mm3) / 1500.0 + face_count * 0.25) * (0.85 + 0.15 * complexity)
    cnc_unit_total = cnc_mat_cost + cnc_proc_cost + (cnc_tooling / batch_qty)
    results.append(ProcessEstimate(
        process="CNC Machining",
        category="Subtractive",
        feasible=True,
        feasibility_note="Suitable for nearly all metals & engineering plastics",
        material_mass_kg=round(net_mass_kg, 4),
        material_utilization_pct=round(cnc_util, 1),
        tooling_cost_usd=round(cnc_tooling, 2),
        unit_material_cost_usd=round(cnc_mat_cost, 2),
        unit_processing_cost_usd=round(cnc_proc_cost, 2),
        total_unit_cost_usd=round(cnc_unit_total, 2),
        total_batch_cost_usd=round(cnc_unit_total * batch_qty, 2),
        lead_time_range="3–10 days",
        tolerance_band="±0.025 to ±0.125 mm",
        surface_finish_ra="0.8–3.2 µm",
        tradeoff_note="Fast turnaround & tight tolerances; higher billet scrap on complex parts.",
    ))

    # 2. Die Casting (non-ferrous only)
    dc_feasible = family == "non_ferrous"
    dc_note = (
        "Compatible with non-ferrous alloys (Al, Zn, Mg, Cu)"
        if dc_feasible
        else f"Not feasible for {family} materials (melting point too high for steel dies)"
    )
    dc_util = 90.0
    dc_mat_cost = (net_mass_kg / (dc_util / 100.0)) * cost_per_kg
    dc_tooling = 8000.0 + (area_mm2 * 0.45) if dc_feasible else 0.0
    dc_proc_cost = (1.8 + net_mass_kg * 3.0) if dc_feasible else 0.0
    dc_unit_total = (dc_mat_cost + dc_proc_cost + (dc_tooling / batch_qty)) if dc_feasible else 0.0
    results.append(ProcessEstimate(
        process="Die Casting",
        category="Formative (Pressure)",
        feasible=dc_feasible,
        feasibility_note=dc_note,
        material_mass_kg=round(net_mass_kg, 4),
        material_utilization_pct=dc_util if dc_feasible else 0.0,
        tooling_cost_usd=round(dc_tooling, 2),
        unit_material_cost_usd=round(dc_mat_cost, 2) if dc_feasible else 0.0,
        unit_processing_cost_usd=round(dc_proc_cost, 2),
        total_unit_cost_usd=round(dc_unit_total, 2),
        total_batch_cost_usd=round(dc_unit_total * batch_qty, 2),
        lead_time_range="6–16 weeks" if dc_feasible else "N/A",
        tolerance_band="±0.1 to ±0.5 mm",
        surface_finish_ra="0.8–3.2 µm",
        tradeoff_note="Lowest unit cost at high volume; prohibitive die cost for small batches.",
    ))

    # 3. Investment Casting (metals only)
    ic_feasible = family != "polymer"
    ic_note = (
        "Handles ferrous & non-ferrous alloys with high complexity"
        if ic_feasible
        else "Not applicable to polymers"
    )
    ic_util = 88.0
    ic_mat_cost = (net_mass_kg / (ic_util / 100.0)) * cost_per_kg
    ic_tooling = 2500.0 + (area_mm2 * 0.12) if ic_feasible else 0.0
    ic_proc_cost = (8.0 + net_mass_kg * 14.0 + complexity * 2.0) if ic_feasible else 0.0
    ic_unit_total = (ic_mat_cost + ic_proc_cost + (ic_tooling / batch_qty)) if ic_feasible else 0.0
    results.append(ProcessEstimate(
        process="Investment Casting",
        category="Formative (Lost-Wax)",
        feasible=ic_feasible,
        feasibility_note=ic_note,
        material_mass_kg=round(net_mass_kg, 4),
        material_utilization_pct=ic_util if ic_feasible else 0.0,
        tooling_cost_usd=round(ic_tooling, 2),
        unit_material_cost_usd=round(ic_mat_cost, 2) if ic_feasible else 0.0,
        unit_processing_cost_usd=round(ic_proc_cost, 2),
        total_unit_cost_usd=round(ic_unit_total, 2),
        total_batch_cost_usd=round(ic_unit_total * batch_qty, 2),
        lead_time_range="4–10 weeks" if ic_feasible else "N/A",
        tolerance_band="±0.1 to ±0.3 mm",
        surface_finish_ra="3.2–6.3 µm",
        tradeoff_note="Near-net-shape for intricate metal geometries; longer shell-building lead time.",
    ))

    # 4. Forging (ductile metals only)
    fg_feasible = family in {"ferrous", "non_ferrous", "titanium"}
    fg_note = (
        "High mechanical strength; often requires post-machining on mating faces"
        if fg_feasible
        else "Not applicable to polymers"
    )
    fg_util = 82.0
    fg_mat_cost = (net_mass_kg / (fg_util / 100.0)) * cost_per_kg
    fg_tooling = 6000.0 + (area_mm2 * 0.30) if fg_feasible else 0.0
    fg_proc_cost = (5.0 + net_mass_kg * 8.0) if fg_feasible else 0.0
    fg_unit_total = (fg_mat_cost + fg_proc_cost + (fg_tooling / batch_qty)) if fg_feasible else 0.0
    results.append(ProcessEstimate(
        process="Forging",
        category="Formative (Deformation)",
        feasible=fg_feasible,
        feasibility_note=fg_note,
        material_mass_kg=round(net_mass_kg, 4),
        material_utilization_pct=fg_util if fg_feasible else 0.0,
        tooling_cost_usd=round(fg_tooling, 2),
        unit_material_cost_usd=round(fg_mat_cost, 2) if fg_feasible else 0.0,
        unit_processing_cost_usd=round(fg_proc_cost, 2),
        total_unit_cost_usd=round(fg_unit_total, 2),
        total_batch_cost_usd=round(fg_unit_total * batch_qty, 2),
        lead_time_range="6–12 weeks" if fg_feasible else "N/A",
        tolerance_band="±0.5 to ±2.0 mm",
        surface_finish_ra="6.3–25 µm",
        tradeoff_note="Best fatigue strength & grain flow; coarser tolerances need finish machining.",
    ))

    # 5. 3D Printing (SLS for polymers, DMLS for metals)
    is_polymer = family == "polymer"
    am_name = "3D Printing (SLS)" if is_polymer else "3D Printing (DMLS)"
    am_util = 94.0
    powder_cost_kg = cost_per_kg * (2.5 if is_polymer else 18.0)
    am_mat_cost = (net_mass_kg / (am_util / 100.0)) * powder_cost_kg
    am_tooling = 0.0
    build_height_mm = min(sorted_bbox) if len(sorted_bbox) == 3 else 10.0
    am_proc_cost = (15.0 + vol_cm3 * (1.2 if is_polymer else 4.8) + build_height_mm * 0.4)
    am_unit_total = am_mat_cost + am_proc_cost
    results.append(ProcessEstimate(
        process=am_name,
        category="Additive",
        feasible=True,
        feasibility_note="Zero tooling; virtually no penalty for high geometric complexity",
        material_mass_kg=round(net_mass_kg, 4),
        material_utilization_pct=am_util,
        tooling_cost_usd=am_tooling,
        unit_material_cost_usd=round(am_mat_cost, 2),
        unit_processing_cost_usd=round(am_proc_cost, 2),
        total_unit_cost_usd=round(am_unit_total, 2),
        total_batch_cost_usd=round(am_unit_total * batch_qty, 2),
        lead_time_range="1–5 days",
        tolerance_band="±0.1 to ±0.3 mm",
        surface_finish_ra="3.2–12 µm",
        tradeoff_note="Fastest lead time & max design freedom; flat, high per-unit cost at scale.",
    ))

    return results
