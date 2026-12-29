# engines/cad/similarity.py
from dataclasses import dataclass
from typing import Sequence


@dataclass
class SimilarityBreakdown:
    overall_score: float       # 0.0 to 100.0
    volume_score: float        # 0.0 to 100.0
    bbox_score: float          # 0.0 to 100.0
    surface_area_score: float  # 0.0 to 100.0
    inertia_score: float       # 0.0 to 100.0
    topology_score: float      # 0.0 to 100.0
    match_label: str           # e.g., "Exact / Near-Identical", "High Similarity", etc.


def _rel_sim(a: float, b: float) -> float:
    """Return similarity in [0, 1] for two non-negative scalars."""
    denom = max(abs(a), abs(b))
    if denom == 0:
        return 1.0
    return max(0.0, 1.0 - abs(a - b) / denom)


def _vec_sim(va: Sequence[float], vb: Sequence[float]) -> float:
    """Return mean element-wise relative similarity in [0, 1] for two equal-length vectors."""
    if not va or not vb or len(va) != len(vb):
        return 0.0
    return sum(_rel_sim(float(x), float(y)) for x, y in zip(va, vb)) / len(va)


def compute_similarity(query: dict, target: dict) -> SimilarityBreakdown:
    """
    Compare two CAD geometry descriptor dicts (from CADGeometryResult.to_dict()
    or a CADGeometryFeature ORM row converted to dict).
    """
    vol_s = _rel_sim(query["volume_mm3"], target["volume_mm3"])
    area_s = _rel_sim(query["surface_area_mm2"], target["surface_area_mm2"])
    bbox_s = _vec_sim(query["sorted_bbox_mm"], target["sorted_bbox_mm"])
    inertia_s = _vec_sim(query["principal_moments"], target["principal_moments"])

    topo_s = (
        0.5 * _rel_sim(query["face_count"], target["face_count"])
        + 0.25 * _rel_sim(query["cylindrical_face_count"], target["cylindrical_face_count"])
        + 0.25 * _rel_sim(query["planar_face_count"], target["planar_face_count"])
    )

    overall = (
        0.30 * vol_s
        + 0.25 * bbox_s
        + 0.20 * area_s
        + 0.15 * inertia_s
        + 0.10 * topo_s
    ) * 100.0

    if overall >= 98.0:
        label = "Exact / Near-Identical"
    elif overall >= 85.0:
        label = "High Similarity"
    elif overall >= 65.0:
        label = "Moderate Similarity"
    else:
        label = "Low Similarity"

    return SimilarityBreakdown(
        overall_score=round(overall, 2),
        volume_score=round(vol_s * 100.0, 1),
        bbox_score=round(bbox_s * 100.0, 1),
        surface_area_score=round(area_s * 100.0, 1),
        inertia_score=round(inertia_s * 100.0, 1),
        topology_score=round(topo_s * 100.0, 1),
        match_label=label,
    )


def rank_matches(
    query_geom: dict,
    candidates: list[tuple[dict, dict]],
    min_score: float = 0.0,
) -> list[tuple[dict, SimilarityBreakdown]]:
    """
    Score and rank candidate components against a query geometry dict.

    Args:
        query_geom: geometry descriptor dict for the uploaded query STEP file.
        candidates: list of (metadata_dict, geometry_dict) tuples.
        min_score: optional minimum overall_score threshold (0-100).
    """
    results: list[tuple[dict, SimilarityBreakdown]] = []
    for meta, target_geom in candidates:
        breakdown = compute_similarity(query_geom, target_geom)
        if breakdown.overall_score >= min_score:
            results.append((meta, breakdown))

    results.sort(key=lambda item: item[1].overall_score, reverse=True)
    return results
