"""Validation and OAI-PMH formatting helpers for arXiv categories."""

from .constants import cats, subcats

PHYSICS_RELATED_CATEGORIES = {
    "astro-ph": "physics:astro-ph",
    "cond-mat": "physics:cond-mat",
    "gr-qc": "physics:gr-qc",
    "hep-ex": "physics:hep-ex",
    "hep-lat": "physics:hep-lat",
    "hep-ph": "physics:hep-ph",
    "hep-th": "physics:hep-th",
    "math-ph": "physics:math-ph",
    "nlin": "physics:nlin",
    "nucl-ex": "physics:nucl-ex",
    "nucl-th": "physics:nucl-th",
    "quant-ph": "physics:quant-ph",
}


def validate_category(category: str) -> None:
    """Validate that the category is a valid arXiv category.

    Accepts formats:
    - Base categories: 'cs', 'cond-mat', 'physics', etc.
    - Subcategories: 'cs.SE', 'cs:SE', 'cond-mat.soft', etc.
    - Legacy format: 'physics:cond-mat', 'physics:astro-ph', etc.
    """
    if category in cats:
        return

    if category.startswith("physics:"):
        subcat = category[8:]
        if subcat in PHYSICS_RELATED_CATEGORIES:
            return

    for base in cats:
        if category.startswith(base + ".") or category.startswith(base + ":"):
            subcat_full = category[len(base) + 1 :]
            subcat_name = base + "." + subcat_full
            if subcat_name in subcats.get(base, []):
                return

    available = ", ".join(sorted(cats))
    raise ValueError(
        f"Invalid category: '{category}'. "
        f"Valid base categories are: {available}. "
        f"Use format 'category', 'category:subcategory', 'category.subcategory', or legacy 'physics:subcategory'."
    )


def format_category_for_oai(category: str) -> str:
    """Format category for arXiv OAI-PMH API.

    Converts user-friendly format (cs.SE or cs:SE) to OAI-PMH format.
    - Base category in main fields (cs, math, etc.) -> base_category:base_category
    - Physics subcategories (astro-ph, cond-mat, etc.) -> physics:subcategory
    - Legacy physics format (physics:cond-mat) -> already formatted, return as-is
    - Other subcategories (cs.SE) -> base:base:subcat
    """
    if category in PHYSICS_RELATED_CATEGORIES:
        return PHYSICS_RELATED_CATEGORIES[category]

    if category.startswith("physics:"):
        return category

    if category in cats:
        return f"{category}:{category}"

    for base in cats:
        if category.startswith(base + ".") or category.startswith(base + ":"):
            subcat = category[len(base) + 1 :]
            return f"{base}:{base}:{subcat}"

    return category
