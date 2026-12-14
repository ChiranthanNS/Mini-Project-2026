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
        self._pattern_cache: Dict[str, list] = {}
        self._ensure_integrity()

    def invalidate_pattern_cache(self, category: Optional[str] = None) -> None:
        """Clear cached compiled phrase patterns for one or all categories."""
        if category is None:
            self._pattern_cache.clear()
        else:
            self._pattern_cache.pop(category, None)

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
            self.invalidate_pattern_cache(category_name)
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
        
        # Validate and convert weight to integer
        try:
            weight_int = int(weight)
        except (ValueError, TypeError):
            raise TypeError(f"Weight must be an integer, got {type(weight).__name__}")
        
        # Validate weight range
        if weight_int < 1:
            raise ValueError("Weight must be at least 1")
        if weight_int > 10:
            raise ValueError("Weight must be at most 10")
        
        self.keywords[category][clean_kw] = weight_int
        self.invalidate_pattern_cache(category)
        return True

    def remove_keyword(self, category: str, keyword: str) -> bool:
        """Remove a keyword from a category."""
        clean_kw = keyword.strip().lower()
        if category in self.keywords and clean_kw in self.keywords[category]:
            del self.keywords[category][clean_kw]
            self.invalidate_pattern_cache(category)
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
        """
        Serialise the current configuration to a JSON string with metadata.
        
        Returns JSON structure:
        {
            "categories": ["Workshop", "Hackathon", ...],
            "keywords": {
                "Workshop": {
                    "hands-on workshop": {"weight": 5, "word_count": 3},
                    "workshop": {"weight": 4, "word_count": 1},
                    ...
                },
                ...
            }
        }
        """
        # Build enhanced keywords structure with metadata
        keywords_with_metadata = {}
        for category in self.categories:
            keywords_with_metadata[category] = {}
            for keyword, weight in self.keywords.get(category, {}).items():
                # Count words in the keyword/phrase
                word_count = len(keyword.split())
                keywords_with_metadata[category][keyword] = {
                    "weight": weight,
                    "word_count": word_count
                }
        
        output_data = {
            "categories": self.categories,
            "keywords": keywords_with_metadata
        }
        
        return json.dumps(output_data, indent=2, ensure_ascii=False)

    def export_to_csv(self) -> bytes:
        """
        Export keywords to CSV bytes with all metadata.
        Format: category,keyword,weight,word_count
        One keyword per row; a header row is included.
        Word count represents the number of words in the keyword phrase.
        """
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["category", "keyword", "weight", "word_count"])
        for cat in self.categories:
            for kw, weight in self.keywords.get(cat, {}).items():
                # Calculate word count for the keyword phrase
                word_count = len(kw.split())
                writer.writerow([cat, kw, weight, word_count])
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
        
        Supports two formats:
        1. New format (from export_to_json()):
           {"categories": [...], "keywords": {cat: {kw: {"weight": int, "word_count": int}}}}
        2. Legacy format (backward compatibility):
           {"categories": [...], "keywords": {cat: {kw: int}}, "colors": {...}}

        Raises ValueError on malformed input.
        """
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc

        if not isinstance(data, dict):
            raise ValueError("JSON root must be an object with 'categories', 'keywords' keys.")

        cats = data.get("categories")
        kws = data.get("keywords")
        clrs = data.get("colors")

        if not isinstance(cats, list) or not cats:
            raise ValueError("JSON must contain a non-empty 'categories' list.")
        if not isinstance(kws, dict):
            raise ValueError("JSON must contain a 'keywords' object.")

        # Normalize keywords: handle both new format (with metadata) and legacy format (simple ints)
        normalized_kws = {}
        for cat, kw_dict in kws.items():
            if isinstance(kw_dict, dict):
                normalized_kws[cat] = {}
                for kw, w in kw_dict.items():
                    # Check if w is a dict with metadata (new format) or a simple int (legacy)
                    if isinstance(w, dict):
                        # New format: {"weight": int, "word_count": int}
                        try:
                            weight = max(1, min(10, int(w.get("weight", 3))))
                        except (ValueError, TypeError):
                            weight = 3
                        normalized_kws[cat][kw] = weight
                    else:
                        # Legacy format: simple int
                        try:
                            normalized_kws[cat][kw] = max(1, min(10, int(w)))
                        except (ValueError, TypeError):
                            normalized_kws[cat][kw] = 3
            else:
                normalized_kws[cat] = {}

        # Ensure 'Other' is present
        if "Other" not in cats:
            cats.append("Other")
            normalized_kws["Other"] = copy.deepcopy(DEFAULT_KEYWORDS.get("Other", {}))
            if isinstance(clrs, dict):
                clrs["Other"] = CATEGORY_COLORS.get("Other", "#6B7280")

        return cls(
            categories=cats,
            keywords=normalized_kws,
            colors=clrs if isinstance(clrs, dict) else None,
        )
