"""
Power-Enhanced Keyword Classification Engine v2.

Features:
- Full-text normalization with stemming (Porter algorithm, no NLTK needed)
- Negation detection: "no workshop", "not a seminar" → score zeroed
- Positional multi-layer weighting: Title > First-line > First-paragraph > Body
- Multi-word phrase priority: longer phrases matched before single words
- TF-IDF-inspired frequency saturation to prevent keyword stuffing
- Morphological root matching via built-in Porter Stemmer
- Cross-category disambiguation with score margin analysis
- Zero-dependency (pure Python + re)
"""

from typing import Dict, List, Tuple
import re
from config import CONFIDENCE_THRESHOLDS, AMBIGUITY_CONFIG
from modules.keyword_manager import KeywordManager


# ---------------------------------------------------------------------------
# Minimal built-in Porter Stemmer (pure Python, zero external deps)
# ---------------------------------------------------------------------------

class _PorterStemmer:
    """
    Stripped-down Porter Stemmer sufficient for English event vocabulary.
    Only implements the most common suffix rules.
    """

    STEP1A_RULES = [
        (r"sses$", "ss"), (r"ies$", "i"), (r"ss$", "ss"), (r"s$", ""),
    ]
    STEP1B_RULES = [
        (r"eed$", "ee"), (r"(?<=[aeiou].*)ed$", ""), (r"(?<=[aeiou].*)ing$", ""),
    ]
    STEP2_RULES = [
        (r"ational$", "ate"), (r"tional$", "tion"), (r"enci$", "ence"),
        (r"anci$", "ance"), (r"izer$", "ize"), (r"isation$", "ize"),
        (r"ization$", "ize"), (r"isation$", "ize"), (r"alism$", "al"),
        (r"ness$", ""), (r"ment$", ""), (r"ments$", ""), (r"ful$", ""),
        (r"fully$", ""), (r"less$", ""), (r"lessly$", ""), (r"ly$", ""),
        (r"ies$", "y"), (r"izes$", "ize"), (r"ising$", "ize"),
        (r"izing$", "ize"), (r"ers$", "er"), (r"ings$", "ing"),
        (r"ions$", "ion"), (r"ors$", "or"), (r"ors$", "or"),
    ]

    @classmethod
    def stem(cls, word: str) -> str:
        word = word.lower().strip()
        if len(word) <= 3:
            return word
        for pattern, replacement in cls.STEP1A_RULES:
            if re.search(pattern, word):
                word = re.sub(pattern, replacement, word)
                break
        for pattern, replacement in cls.STEP1B_RULES:
            if re.search(pattern, word):
                word = re.sub(pattern, replacement, word)
                break
        for pattern, replacement in cls.STEP2_RULES:
            if re.search(pattern, word):
                word = re.sub(pattern, replacement, word)
                break
        return word

    @classmethod
    def stem_phrase(cls, phrase: str) -> str:
        """Stem each word in a phrase and rejoin."""
        return " ".join(cls.stem(w) for w in phrase.split())


_stemmer = _PorterStemmer()


# ---------------------------------------------------------------------------
# Negation Window
# ---------------------------------------------------------------------------

NEGATION_WORDS = frozenset([
    "no", "not", "without", "none", "neither", "nor", "never",
    "hardly", "barely", "scarcely", "except", "excluding", "non",
])

# How many tokens after a negation word to suppress (sliding window)
NEGATION_WINDOW = 8

# Sentinel that SURVIVES _normalize()'s [^a-z0-9\-\s] strip (pure alphanumeric)
_NEG_SENTINEL = "negx"

# Clause-ending punctuation marks
CLAUSE_BOUNDARIES = frozenset([".", ";", "!", "?"])


def _apply_negation_mask_to_text(text: str) -> str:
    """
    Apply negation masking to text, respecting sentence/clause boundaries.
    Any tokens following a negation word within the same clause (up to 8 tokens)
    are replaced with the sentinel token 'negx' which survives normalization.

    FIX: Previously used '__neg__' which contains underscores stripped by
    re.sub(r'[^a-z0-9\\-\\s]') in _normalize(), making the sentinel invisible
    to the span-containment check in _score_layer. 'negx' is pure alphanumeric
    and survives the normalization pipeline intact.
    """
    if not text:
        return ""

    # Split text into sentences/clauses at hard boundaries
    clauses = re.split(r'([.;!?]+)', text)
    result_clauses = []

    for clause in clauses:
        if not clause or re.match(r'^[.;!?]+$', clause):
            result_clauses.append(clause)
            continue

        # Normalize the clause for token matching (lowercase, strip punctuation)
        norm_clause = re.sub(r"[^a-z0-9\-\s]", " ", clause.lower())
        norm_clause = re.sub(r"\s+", " ", norm_clause).strip()
        tokens = norm_clause.split()

        masked_tokens = []
        neg_countdown = 0
        for tok in tokens:
            if tok in NEGATION_WORDS:
                # Reset window on each new negation word found
                neg_countdown = NEGATION_WINDOW
                masked_tokens.append(_NEG_SENTINEL)
            elif neg_countdown > 0:
                masked_tokens.append(_NEG_SENTINEL)
                neg_countdown -= 1
            else:
                masked_tokens.append(tok)

        result_clauses.append(" ".join(masked_tokens))

    return " ".join(result_clauses)


# ---------------------------------------------------------------------------
# Text Layers — split input into positional zones for weighted scoring
# ---------------------------------------------------------------------------

def _extract_layers(text: str) -> Dict[str, str]:
    """
    Split raw text into positional layers for weight differentiation.
    Returns:
        title_line: very first non-empty line (highest weight)
        first_para: lines 2–4 of non-empty content (medium-high weight)
        body: remainder
    """
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not lines:
        return {"title_line": "", "first_para": "", "body": ""}

    title_line = lines[0]
    first_para = " ".join(lines[1:4]) if len(lines) > 1 else ""
    body = " ".join(lines[4:]) if len(lines) > 4 else ""

    return {"title_line": title_line, "first_para": first_para, "body": body}


# ---------------------------------------------------------------------------
# Main Classifier
# ---------------------------------------------------------------------------

class EventClassifier:
    """
    Power-enhanced event classifier using weighted keyword scoring,
    stemming, negation detection, and positional layer weighting.
    """

    # Layer weights for scoring (title gets maximum signal)
    LAYER_WEIGHTS = {
        "title_line": 4.0,
        "first_para": 2.0,
        "body":        1.0,
    }

    def __init__(self, keyword_manager: KeywordManager):
        self.km = keyword_manager
        # Pre-compile stemmed keyword patterns for all categories
        self._compiled: Dict[str, List[Tuple[re.Pattern, str, int, int]]] = {}
        self._build_patterns()

    def _build_patterns(self):
        """
        Pre-compile regex patterns for all keywords.
        Each pattern entry: (compiled_pattern, original_kw, weight, num_words)
        Sorted longest-phrase-first for greedy multi-word matching.
        """
        self._compiled = {}
        for cat in self.km.get_categories():
            kw_dict = self.km.get_keywords(cat)
            entries = []
            for kw, weight in kw_dict.items():
                kw_norm = self._normalize(kw)
                if not kw_norm:
                    continue
                num_words = len(kw_norm.split())
                # Build pattern that handles plural/verb forms at the END of phrase
                pattern_str = r"\b" + re.escape(kw_norm) + r"(?:s|es|ing|ed|ion|ions|er|ers|ment|ments|al|ally|ity|ies)?\b"
                try:
                    compiled = re.compile(pattern_str, re.IGNORECASE)
                    entries.append((compiled, kw, weight, num_words))
                except re.error:
                    continue
            # Sort: longer phrases first (greedy matching preference)
            entries.sort(key=lambda x: x[3], reverse=True)
            self._compiled[cat] = entries

    def _normalize(self, text: str) -> str:
        """
        Normalize text: lowercase, strip punctuation, collapse whitespace.
        Does NOT stem — stemmed matching is done separately via pattern.
        """
        if not text:
            return ""
        text = text.lower()
        text = re.sub(r"[^a-z0-9\-\s]", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def _tokenize(self, text: str) -> List[str]:
        return self._normalize(text).split()

    def _prepare_phrase_patterns(self, category: str) -> List[Tuple[str, int, re.Pattern]]:
        """
        Prepare sorted phrase patterns for a category with word boundary regex.
        Uses KeywordManager._pattern_cache when available to avoid recompiling.
        """
        cache = getattr(self.km, "_pattern_cache", None)
        if cache is not None and category in cache:
            return cache[category]

        keywords = self.km.get_keywords(category)
        
        patterns = []
        for phrase, weight in keywords.items():
            # Normalize the phrase
            phrase_normalized = phrase.strip().lower()
            if not phrase_normalized:
                continue
            
            # Escape special regex characters and build word boundary pattern
            escaped_phrase = re.escape(phrase_normalized)
            suffix_opt = (
                r'(?:s|es|ing|ed)?'
                if phrase_normalized[-1].isalpha() and len(phrase_normalized) >= 4
                else ""
            )
            pattern_str = r'\b' + escaped_phrase + suffix_opt + r'\b'
            
            try:
                compiled_pattern = re.compile(pattern_str, re.IGNORECASE)
                patterns.append((phrase_normalized, weight, compiled_pattern))
            except re.error:
                # Skip patterns that fail to compile
                continue
        
        # Sort by word count descending (multi-word phrases first)
        patterns.sort(key=lambda x: len(x[0].split()), reverse=True)

        if cache is not None:
            cache[category] = patterns
        
        return patterns

    def _extract_text_layers(self, event_name: str, description: str) -> Dict[str, str]:
        """
        Extract three distinct text layers from an event for downstream processing.
        
        Args:
            event_name: The name/title of the event
            description: The event description text
            
        Returns:
            Dictionary with three layers:
            - title_line: The event name as-is
            - first_para: First paragraph of description (up to first double-newline 
                         or first 300 characters, whichever comes first)
            - body: Remaining description text after the first paragraph
            
        Edge cases:
        - Empty description: first_para and body are empty strings
        - No paragraph breaks: first_para gets whole description, body is empty
        - All layers have whitespace stripped
        """
        # Title layer is always the event name as-is
        title_line = event_name.strip()
        
        # Handle empty description
        if not description or not description.strip():
            return {
                "title_line": title_line,
                "first_para": "",
                "body": ""
            }
        
        description = description.strip()
        
        # Split on double-newline to find paragraph boundaries
        double_newline_match = re.search(r'\n\s*\n', description)
        
        if double_newline_match:
            # Found double-newline: split at that position
            split_pos = double_newline_match.start()
            
            # Apply 300-character limit to first paragraph
            first_para_end = min(split_pos, 300)
            first_para = description[:first_para_end].strip()
            
            # Body is everything after first_para_end so no characters are dropped
            body = description[first_para_end:].strip()
        else:
            # No paragraph break found
            # Apply 300-character limit
            if len(description) <= 300:
                # Whole description fits in first_para
                first_para = description
                body = ""
            else:
                # Description exceeds 300 chars, split at 300
                first_para = description[:300].strip()
                body = description[300:].strip()
        
        return {
            "title_line": title_line,
            "first_para": first_para,
            "body": body
        }

    def _score_layer_with_phrases(
        self,
        text: str,
        patterns: List[Tuple[str, int, re.Pattern]],
        layer_weight: float
    ) -> Tuple[float, List[str]]:
        """
        Score a text layer with phrase priority matching and position tracking.
        
        Multi-word phrases are matched first (patterns are pre-sorted by word count
        descending), and matched positions are marked as consumed to prevent
        double-counting when single words are matched.
        
        Args:
            text: Normalized text to search in
            patterns: List of (phrase, weight, compiled_regex) tuples sorted by
                     word count descending
            layer_weight: Multiplier for this layer (e.g., 2.5 for title, 1.5 for
                         first_para, 1.0 for body)
        
        Returns:
            Tuple of (total_score, matched_keywords_list)
            - total_score: Sum of (keyword_weight × layer_weight × occurrence_count)
                          where occurrence_count is capped at 3
            - matched_keywords_list: List of matched phrase strings
        
        Position tracking algorithm:
        - Maintains list of consumed ranges: [(start1, end1), (start2, end2), ...]
        - Before scoring a match at (start, end), checks if it overlaps any consumed range
        - If overlaps: skip this match
        - If not: add score and append (start, end) to consumed ranges
        
        Example:
            text = "competitive programming contest"
            patterns = [
                ("competitive programming", 5, compiled_regex1),
                ("programming", 2, compiled_regex2),
                ("contest", 4, compiled_regex3)
            ]
            layer_weight = 1.5
            
            # "competitive programming" matches at (0, 23), score = 5 * 1.5 = 7.5
            # "programming" at (12, 23) overlaps consumed range, skipped
            # "contest" matches at (24, 31), score = 4 * 1.5 = 6.0
            # Total score = 13.5
            
            result = (13.5, ["competitive programming", "contest"])
        
        Validates: Requirements 2.7, 2.8, 2.17
        """
        if not text:
            return 0.0, []
        
        # Apply negation masking and normalize text for matching
        normalized_text = _apply_negation_mask_to_text(text)
        
        total_score = 0.0
        matched_keywords = []
        
        # Track consumed position ranges to prevent double-counting
        consumed_ranges: List[Tuple[int, int]] = []
        
        def is_position_consumed(start: int, end: int) -> bool:
            """Check if the range [start, end) overlaps any consumed range."""
            for c_start, c_end in consumed_ranges:
                # Ranges overlap if NOT (end <= c_start OR start >= c_end)
                if not (end <= c_start or start >= c_end):
                    return True
            return False
        
        # patterns is already sorted by word count descending (multi-word phrases first)
        for phrase, weight, pattern in patterns:
            # Find all matches of this pattern in the text
            matches = list(pattern.finditer(normalized_text))
            
            # Count total occurrences for this phrase (cap at 3 to prevent keyword stuffing)
            occurrence_count = min(3, len(matches))
            
            # Track if we've scored this phrase (only score once per phrase, not per match)
            phrase_scored = False
            
            for match in matches:
                start, end = match.span()
                
                # Check if this position is already consumed by a longer phrase
                if not is_position_consumed(start, end):
                    # This position is free - consume it
                    consumed_ranges.append((start, end))
                    
                    # Score this phrase only once (using total occurrence count)
                    if not phrase_scored:
                        score_contribution = weight * layer_weight * occurrence_count
                        total_score += score_contribution
                        matched_keywords.append(phrase)
                        phrase_scored = True
        
        return total_score, matched_keywords

    def _score_layer(
        self,
        layer_text: str,
        cat: str,
        layer_weight: float,
    ) -> Tuple[float, List[str]]:
        """
        Score a single text layer against one category.
        Returns (total_weighted_score, list_of_matched_keywords).
        """
        if not layer_text:
            return 0.0, []

        clean_text = _apply_negation_mask_to_text(layer_text)

        entries = self._compiled.get(cat, [])
        matched = []
        total_score = 0.0

        # Track already-matched spans to avoid double-counting sub-phrases
        matched_spans: List[Tuple[int, int]] = []

        for compiled_pat, orig_kw, weight, num_words in entries:
            for m in compiled_pat.finditer(clean_text):
                start, end = m.start(), m.end()

                # Skip if negated sentinel is in this span.
                # 'negx' survives _normalize()'s strip (pure alphanumeric).
                if _NEG_SENTINEL in clean_text[start:end]:
                    continue

                # Skip if already covered by a longer phrase match
                overlaps = any(
                    not (end <= ms or start >= me)
                    for ms, me in matched_spans
                )
                if overlaps:
                    continue

                matched_spans.append((start, end))
                # Frequency saturation: each additional hit of the same keyword yields diminishing return
                hit_count = sum(1 for kw in matched if kw == orig_kw)
                saturation = 1.0 / (1 + hit_count * 0.5)

                score = weight * layer_weight * saturation
                total_score += score
                matched.append(orig_kw)

        return total_score, matched

    def classify_event(self, event_data: Dict) -> Dict:
        """
        Classify a single event using three-layer multi-word phrase priority analysis.
        
        This method implements the enhanced classification algorithm that:
        1. Extracts text layers (title_line, first_para, body)
        2. Imports layer weights from config (title: 2.5x, first_para: 1.5x, body: 1.0x)
        3. For each category:
           - Prepares phrase patterns sorted by word count descending
           - Scores each layer with multi-word phrase priority matching
           - Sums scores across all three layers
        4. Ranks categories by total score
        5. Calculates confidence using dominance + magnitude formula
        6. Flags ambiguity if score_diff <= 3 or top_score < 4
        
        Updates and returns event_data with:
        - category: str (assigned category or "Other")
        - confidence: float (0.0 to 1.0)
        - confidence_level: "HIGH" | "MEDIUM" | "LOW"
        - classification_source: "keyword"
        - needs_review: bool
        - suggested_categories: List[str]
        - matched_keywords: List[str]
        - category_scores: Dict[str, float]
        
        Edge cases:
        - If top_score == 0: assign "Other", confidence=0.20, needs_review=TRUE
        - If only one category: dominance defaults to 0.6
        - Confidence levels: HIGH >= 0.80, MEDIUM >= 0.50, LOW < 0.50
        
        Validates: Requirements 2.1, 2.8, 2.9, 2.10, 2.11, 2.12, 2.13, 2.14, 2.15, 2.16, 2.18
        """
        from config import LAYER_WEIGHTS
        
        event_name = (
            event_data.get("event_name")
            or event_data.get("title")
            or event_data.get("header")
            or ""
        )
        description = event_data.get("description") or ""
        
        # Step 1: Extract text layers using _extract_text_layers()
        layers = self._extract_text_layers(event_name, description)

        # Include any additional header/body/metadata fields not already in event_name/description
        # so keywords in headers, raw_text, organizer, club, venue, or department are also searched.
        existing_lower = f"{event_name}\n{description}".lower()
        extra_parts = []
        for field in ("header", "raw_text", "organizer", "club", "venue", "department", "category_hint"):
            val = (event_data.get(field) or "").strip()
            if val and val.lower() not in existing_lower:
                extra_parts.append(val)
        if extra_parts:
            layers["body"] = (layers["body"] + " " + " ".join(extra_parts)).strip()
        
        # Step 2: Import LAYER_WEIGHTS from config
        # layer_weights = {"title_line": 2.5, "first_para": 1.5, "body": 1.0}
        layer_weights = LAYER_WEIGHTS
        
        # Step 3: Initialize scoring structures
        category_scores: Dict[str, float] = {}
        all_matched_keywords: Dict[str, List[str]] = {}
        
        # For each category, score all three layers
        for category in self.km.get_categories():
            # Get phrase patterns using _prepare_phrase_patterns()
            phrase_patterns = self._prepare_phrase_patterns(category)
            
            total_score = 0.0
            matched_kws = []
            
            # Score each layer (title_line, first_para, body)
            for layer_name in ["title_line", "first_para", "body"]:
                layer_text = layers.get(layer_name, "")
                layer_multiplier = layer_weights.get(layer_name, 1.0)
                
                # Score this layer using _score_layer_with_phrases()
                score, keywords = self._score_layer_with_phrases(
                    layer_text,
                    phrase_patterns,
                    layer_multiplier
                )
                
                total_score += score
                matched_kws.extend(keywords)
            
            # Deduplicate matched keywords while preserving order
            seen = set()
            deduped_kws = []
            for kw in matched_kws:
                if kw not in seen:
                    seen.add(kw)
                    deduped_kws.append(kw)
            
            category_scores[category] = round(total_score, 2)
            all_matched_keywords[category] = deduped_kws
        
        # Step 4: Rank categories by total score descending
        ranked = sorted(category_scores.items(), key=lambda x: x[1], reverse=True)
        top_cat, top_score = ranked[0]
        second_cat, second_score = ranked[1] if len(ranked) > 1 else ("Other", 0.0)
        
        # Step 5: Calculate confidence and determine assignment
        needs_review = False
        suggested_cats = []
        
        # Edge case: If top_score == 0, assign "Other"
        if top_score <= 0:
            assigned_category = "Other"
            confidence = 0.20
            confidence_level = "LOW"
            needs_review = True
            suggested_cats = [c for c in self.km.get_categories() if c != "Other"][:3]
        else:
            assigned_category = top_cat
            
            # Calculate dominance: top_score / (top_score + second_score)
            # When second_score is 0 (no competing category), dominance is 1.0 unless only 1 category exists.
            if second_score > 0:
                dominance = top_score / (top_score + second_score)
            elif len(ranked) == 1:
                dominance = 0.6
            else:
                dominance = 1.0
            
            # Calculate magnitude: min(1.0, top_score / 20.0)
            magnitude = min(1.0, top_score / 20.0)
            
            # Confidence formula: (0.55 * dominance) + (0.45 * magnitude)
            confidence = (0.55 * dominance) + (0.45 * magnitude)
            confidence = round(confidence, 2)
            
            # Step 6: Flag ambiguity if score_diff <= 3 or top_score < 4
            score_diff = top_score - second_score
            
            # Ambiguity check 1: score difference <= 3
            if score_diff <= 3:
                needs_review = True
                suggested_cats = [top_cat, second_cat]
            
            # Ambiguity check 2: top_score < 4
            if top_score < 4:
                needs_review = True
                # Suggest top 2-3 categories with non-zero scores
                suggested_cats = [c for c, s in ranked if s > 0][:3]
                if not suggested_cats:
                    suggested_cats = [top_cat, second_cat]
            
            # Determine confidence level
            if confidence >= 0.80:
                confidence_level = "HIGH"
            elif confidence >= 0.50:
                confidence_level = "MEDIUM"
            else:
                confidence_level = "LOW"
        
        # Step 7: Update event_data with classification results
        event_data["category"] = assigned_category
        event_data["confidence"] = confidence
        event_data["confidence_level"] = confidence_level
        event_data["classification_source"] = "keyword"
        event_data["needs_review"] = needs_review
        event_data["suggested_categories"] = suggested_cats
        event_data["matched_keywords"] = all_matched_keywords.get(assigned_category, [])
        event_data["category_scores"] = category_scores
        
        return event_data

    def reclassify_with_new_keywords(self, event_data: Dict) -> Dict:
        """Force rebuild of patterns then reclassify. Used after keyword manager updates."""
        if hasattr(self.km, "invalidate_pattern_cache"):
            self.km.invalidate_pattern_cache()
        self._build_patterns()
        return self.classify_event(event_data)
