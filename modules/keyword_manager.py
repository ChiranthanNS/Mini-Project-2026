"""
Keyword and Category Management Module.
Provides functions to manage categories, keywords, weights, and configurations.
Supports import/export via CSV and JSON for user-driven custom classification.
"""

import csv
import io
import json
from typing import Dict, List, Optional
import copy
from config import DEFAULT_CATEGORIES, DEFAULT_KEYWORDS, CATEGORY_COLORS


class KeywordManager:
    """Manages event categories, keywords, and their scoring weights."""

    def __init__(
        self,
        categories: Optional[List[str]] = None,
        keywords: Optional[Dict[str, Dict[str, int]]] = None,
        colors: Optional[Dict[str, str]] = None,
    ):
        self.categories: List[str] = list(categories) if categories is not None else list(DEFAULT_CATEGORIES)
        self.keywords: Dict[str, Dict[str, int]] = (
            copy.deepcopy(keywords) if keywords is not None else copy.deepcopy(DEFAULT_KEYWORDS)
        )
        self.colors: Dict[str, str] = dict(colors) if colors is not None else dict(CATEGORY_COLORS)
        self._ensure_integrity()

    def _ensure_integrity(self) -> None:
        """Ensure all categories exist in the keywords and colors mapping."""
        for cat in self.categories:
            if cat not in self.keywords:
                self.keywords[cat] = {}
            if cat not in self.colors:
                # Assign a pleasant fallback color
                self.colors[cat] = "#4B5563"

    def get_categories(self) -> List[str]:
        """Return list of current categories."""
        return list(self.categories)

    def add_category(self, category_name: str, color: Optional[str] = None) -> bool:
        """Add a new category."""
        clean_name = category_name.strip()
        if not clean_name or clean_name in self.categories:
            return False
        self.categories.append(clean_name)
        self.keywords[clean_name] = {}
        self.colors[clean_name] = color or "#6366F1"
        return True

    def remove_category(self, category_name: str) -> bool:
        """Remove an existing category (cannot remove 'Other')."""
        if category_name in self.categories and category_name != "Other":
            self.categories.remove(category_name)
            self.keywords.pop(category_name, None)
            self.colors.pop(category_name, None)
            return True
        return False

    def rename_category(self, old_name: str, new_name: str) -> bool:
        """Rename an existing category."""
        new_clean = new_name.strip()
        if not new_clean or old_name not in self.categories or new_clean in self.categories:
            return False

        idx = self.categories.index(old_name)
        self.categories[idx] = new_clean

        if old_name in self.keywords:
            self.keywords[new_clean] = self.keywords.pop(old_name)
        else:
            self.keywords[new_clean] = {}

        if old_name in self.colors:
            self.colors[new_clean] = self.colors.pop(old_name)
        else:
            self.colors[new_clean] = "#6366F1"

        return True

    def get_keywords(self, category: str) -> Dict[str, int]:
        """Return dictionary of keywords and their weights for a category."""
        return dict(self.keywords.get(category, {}))

    def set_keyword(self, category: str, keyword: str, weight: int) -> bool:
        """Add or update a keyword with its weight in a category."""
        clean_kw = keyword.strip().lower()
        if not clean_kw or category not in self.keywords:
            return False
        self.keywords[category][clean_kw] = max(1, int(weight))
        return True

    def remove_keyword(self, category: str, keyword: str) -> bool:
        """Remove a keyword from a category."""
        clean_kw = keyword.strip().lower()
        if category in self.keywords and clean_kw in self.keywords[category]:
            del self.keywords[category][clean_kw]
            return True
        return False

    def get_color(self, category: str) -> str:
        """Get hex color associated with category."""
        return self.colors.get(category, "#4B5563")

    def to_dict(self) -> dict:
        """Serialize configuration to a dictionary."""
        return {
            "categories": self.categories,
            "keywords": self.keywords,
            "colors": self.colors,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "KeywordManager":
        """Instantiate KeywordManager from a dictionary."""
        return cls(
            categories=data.get("categories"),
            keywords=data.get("keywords"),
            colors=data.get("colors"),
        )

    def reset_to_defaults(self) -> None:
        """Reset categories and keywords to default configuration."""
        self.categories = list(DEFAULT_CATEGORIES)
        self.keywords = copy.deepcopy(DEFAULT_KEYWORDS)
        self.colors = dict(CATEGORY_COLORS)
        self._ensure_integrity()

    # -------------------------------------------------------------------------
    # Import / Export
    # -------------------------------------------------------------------------

    def export_to_json(self) -> str:
        """Serialise the current configuration to a JSON string."""
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def export_to_csv(self) -> bytes:
        """
        Export keywords to CSV bytes.
        Format: category,keyword,weight
        One keyword per row; a header row is included.
        """
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["category", "keyword", "weight"])
        for cat in self.categories:
            for kw, weight in self.keywords.get(cat, {}).items():
                writer.writerow([cat, kw, weight])
        return output.getvalue().encode("utf-8")

    @classmethod
    def load_from_csv(cls, csv_bytes: bytes) -> "KeywordManager":
        """
        Parse a CSV file and return a fully populated KeywordManager.

        Expected format:
            category,keyword,weight

        Rules:
        - Header row (case-insensitive) is required.
        - 'weight' is clamped to [1, 10].
        - Empty category names or keywords are skipped.
        - Unknown columns are ignored.
        - Returns a new KeywordManager; does NOT modify the caller.

        Raises ValueError with a descriptive message on format errors.
        """
        text = csv_bytes.decode("utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))

        # Normalise header names
        if reader.fieldnames is None:
            raise ValueError("CSV file appears empty or has no header row.")

        normalised_fields = {f.strip().lower(): f for f in reader.fieldnames}

        if "category" not in normalised_fields:
            raise ValueError(
                "CSV must have a 'category' column. "
                f"Found columns: {list(reader.fieldnames)}"
            )
        if "keyword" not in normalised_fields:
            raise ValueError(
                "CSV must have a 'keyword' column. "
                f"Found columns: {list(reader.fieldnames)}"
            )

        new_categories: List[str] = []
        new_keywords: Dict[str, Dict[str, int]] = {}
        new_colors: Dict[str, str] = {}
        errors = []

        for row_num, row in enumerate(reader, start=2):
            cat_raw = row.get(normalised_fields.get("category", "category"), "").strip()
            kw_raw = row.get(normalised_fields.get("keyword", "keyword"), "").strip().lower()
            weight_raw = row.get(normalised_fields.get("weight", "weight"), "3").strip()

            if not cat_raw:
                continue
            if not kw_raw:
                continue

            try:
                weight = int(weight_raw)
            except (ValueError, TypeError):
                errors.append(f"Row {row_num}: invalid weight '{weight_raw}' — defaulting to 3.")
                weight = 3

            # Clamp weight
            weight = max(1, min(10, weight))

            if cat_raw not in new_categories:
                new_categories.append(cat_raw)
                new_keywords[cat_raw] = {}
                # Reuse existing color or assign a default
                new_colors[cat_raw] = CATEGORY_COLORS.get(cat_raw, "#6366F1")

            new_keywords[cat_raw][kw_raw] = weight

        if not new_categories:
            raise ValueError(
                "No valid category/keyword pairs found in the CSV. "
                "Ensure the file uses columns: category, keyword, weight."
            )

        # Ensure 'Other' is always present as a catch-all
        if "Other" not in new_categories:
            new_categories.append("Other")
            new_keywords["Other"] = copy.deepcopy(DEFAULT_KEYWORDS.get("Other", {}))
            new_colors["Other"] = CATEGORY_COLORS.get("Other", "#6B7280")

        km = cls(
            categories=new_categories,
            keywords=new_keywords,
            colors=new_colors,
        )
        return km

    @classmethod
    def load_from_json(cls, json_str: str) -> "KeywordManager":
        """
        Parse a JSON configuration string and return a KeywordManager.
        Expected format: the output of `KeywordManager.to_dict()`.

        Raises ValueError on malformed input.
        """
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc

        if not isinstance(data, dict):
            raise ValueError("JSON root must be an object with 'categories', 'keywords', 'colors' keys.")

        cats = data.get("categories")
        kws = data.get("keywords")
        clrs = data.get("colors")

        if not isinstance(cats, list) or not cats:
            raise ValueError("JSON must contain a non-empty 'categories' list.")
        if not isinstance(kws, dict):
            raise ValueError("JSON must contain a 'keywords' object.")

        # Validate and clamp weights
        for cat, kw_dict in kws.items():
            if isinstance(kw_dict, dict):
                for kw, w in list(kw_dict.items()):
                    try:
                        kws[cat][kw] = max(1, min(10, int(w)))
                    except (ValueError, TypeError):
                        kws[cat][kw] = 3

        # Ensure 'Other' is present
        if "Other" not in cats:
            cats.append("Other")
            kws["Other"] = copy.deepcopy(DEFAULT_KEYWORDS.get("Other", {}))
            if isinstance(clrs, dict):
                clrs["Other"] = CATEGORY_COLORS.get("Other", "#6B7280")

        return cls(
            categories=cats,
            keywords=kws,
            colors=clrs if isinstance(clrs, dict) else None,
        )
