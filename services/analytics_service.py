# services/analytics_service.py
from collections import Counter

# Baseline engineering hours avoided when reusing an existing CAD part instead of remodeling + drafting
DEFAULT_HOURS_SAVED_PER_REUSE = 4.5


def compute_reuse_kpis(projects, hours_per_reuse: float = DEFAULT_HOURS_SAVED_PER_REUSE) -> dict:
    """Compute portfolio-wide reuse rate and estimated engineering hours saved."""
    total_links = 0
    reused_links = 0
    modified_links = 0
    original_links = 0

    for p in projects:
        for lnk in p.component_links:
            total_links += 1
            ut = lnk.usage_type.value.lower()
            if ut == "reused":
                reused_links += 1
            elif ut == "modified":
                modified_links += 1
            else:
                original_links += 1

    reuse_rate = (reused_links / total_links * 100.0) if total_links > 0 else 0.0
    # Count reused parts at full savings, modified parts at 50% savings
    est_hours_saved = (reused_links * hours_per_reuse) + (modified_links * hours_per_reuse * 0.5)

    return {
        "total_links": total_links,
        "reused_links": reused_links,
        "modified_links": modified_links,
        "original_links": original_links,
        "reuse_rate_pct": round(reuse_rate, 1),
        "est_hours_saved": round(est_hours_saved, 1),
    }


def compute_material_breakdown(components) -> list[dict]:
    """Count latest revisions grouped by material name."""
    counts = Counter()
    for c in components:
        latest = c.revisions[-1] if c.revisions else None
        mat = (latest.material_name if (latest and latest.material_name) else "Unspecified").strip()
        counts[mat] += 1
    return [{"Material": mat, "Count": cnt} for mat, cnt in counts.most_common()]
