import re
import math
from typing import Dict, List, Tuple
from sqlalchemy.orm import Session
from app.models.skill import Skill

# ---------------------------------------------------------------------------
# Skill Aliases Map
# ---------------------------------------------------------------------------
SKILL_ALIASES = {
    "python": ["python", "python3"],
    "c": ["c"],
    "c++": ["c++", "cpp"],
    "java": ["java"],
    "javascript": ["javascript", "js"],
    "typescript": ["typescript", "ts"],
    "sql": ["sql"],
    "arrays": ["arrays", "array"],
    "hashing": ["hashing", "hash map", "hashmap", "hash table"],
    "linked lists": ["linked lists", "linked list"],
    "stacks": ["stacks", "stack"],
    "queues": ["queues", "queue"],
    "trees": ["trees", "tree"],
    "graphs": ["graphs", "graph"],
    "dynamic programming": ["dynamic programming", "dp"],
    "object oriented programming": ["object oriented programming", "oop", "oops"],
    "dbms": ["dbms", "database management system", "rdbms"],
    "postgresql": ["postgresql", "postgres", "postgres db"],
    "mysql": ["mysql"],
    "mongodb": ["mongodb", "mongo db", "mongo"],
    "html": ["html", "html5"],
    "css": ["css", "css3"],
    "react": ["react", "reactjs", "react.js"],
    "next.js": ["next.js", "nextjs"],
    "node.js": ["node.js", "nodejs"],
    "fastapi": ["fastapi"],
    "django": ["django"],
    "operating systems": ["operating systems", "operating system"],
    "linux": ["linux"],
    "computer networks": ["computer networks", "computer network", "networking"],
    "tcp/ip": ["tcp/ip", "tcp"],
    "http": ["http", "https"],
    "machine learning": ["machine learning"],
    "deep learning": ["deep learning"],
    "natural language processing": ["natural language processing", "nlp"],
    "computer vision": ["computer vision"],
    "pytorch": ["pytorch"],
    "tensorflow": ["tensorflow"],
    "scikit-learn": ["scikit-learn", "sklearn"],
    "docker": ["docker", "docker container"],
    "azure": ["azure", "microsoft azure"],
    "aws": ["aws", "amazon web services"],
    "gcp": ["gcp", "google cloud", "google cloud platform"],
    "git": ["git"],
    "github": ["github"]
}

# ---------------------------------------------------------------------------
# Ambiguous / short tokens that need STRICT context-only matching.
# These will only be detected when they appear in an explicit skill-list
# context (inside a skills/technologies section or comma-separated list).
# ---------------------------------------------------------------------------
STRICT_MATCH_SKILLS = {
    "c",          # single letter — too noisy without context
    "r",          # statistical language — too noisy
    "go",         # too common as English word
    "os",         # operating systems alias — too generic
    "sql",        # appears in column names, etc. — keep but score lower
    "ai",         # too generic
    "ml",         # too generic
    "ts",         # typescript alias, too short
    "js",         # short alias for javascript
    "dp",         # short alias for dynamic programming
    "tf",         # short alias for tensorflow
    "dl",         # short alias for deep learning
}

# ---------------------------------------------------------------------------
# Regex patterns for skill-list context detection
# A skill-list is signalled by a colon-separated heading OR comma-adjacent tokens
# e.g.  "Technical Skills: C, C++, Python"
# e.g.  "Languages: C | C++ | Java"
# ---------------------------------------------------------------------------
_SKILL_HEADING_PATTERN = re.compile(
    r'(skills|technical skills|technologies|languages?|tools?|frameworks?|proficient in|expertise)\s*[:\-]',
    re.IGNORECASE
)

_SKILLS_SECTION_PATTERN = re.compile(
    r'\b(skills|technical skills|technologies)\b',
    re.IGNORECASE
)


def build_regex_for_alias(alias: str) -> re.Pattern:
    """
    Builds a word-boundary aware regex for an alias.
    Handles special characters like ++, #, . correctly.

    Uses lookarounds instead of \\b because \\b fails at boundaries
    involving non-word characters such as '+' in 'C++'.
    """
    escaped = re.escape(alias)
    start_bound = r'(?:^|[\s\(\[\{,\.\;\:\/\-\|])'
    end_bound   = r'(?=$|[\s\)\]\},\.\;\:\/\-\|])'
    return re.compile(f"{start_bound}({escaped}){end_bound}", re.IGNORECASE)


def _in_skill_list_context(text: str, alias: str) -> bool:
    """
    Returns True if the alias appears immediately after a skill-list heading
    or in a comma/pipe-separated list that begins with a skill-list heading.
    Used to validate strict-match skills.
    """
    # Find all positions of the alias
    pattern = build_regex_for_alias(alias)
    for m in pattern.finditer(text):
        start = m.start()
        # Look at the text on the same line, before the match
        line_start = text.rfind('\n', 0, start) + 1
        prefix = text[line_start:start]
        if _SKILL_HEADING_PATTERN.search(prefix):
            return True
        # Also accept if there's a skill heading anywhere within 200 chars before
        surrounding = text[max(0, start - 200):start]
        if _SKILL_HEADING_PATTERN.search(surrounding):
            return True
    return False


def extract_skills_from_text(db: Session, text: str) -> List[Skill]:
    """
    Deterministically extracts skills from the cleaned resume text.
    Returns a list of detected Skill objects.
    
    Skill detection simply answers: "Is this skill supported by the resume text?"
    """
    if not text:
        return []

    detected_skills = []

    # Fetch all skills from the taxonomy
    all_skills = db.query(Skill).all()

    for skill in all_skills:
        skill_name_lower = skill.name.lower()
        aliases = SKILL_ALIASES.get(skill_name_lower, [skill_name_lower])

        total_occurrences = 0
        is_strict = skill_name_lower in STRICT_MATCH_SKILLS

        # For strict-match skills, require contextual evidence
        if is_strict:
            # Check whether any alias appears inside a skill-list context
            context_found = any(
                _in_skill_list_context(text, alias) for alias in aliases
            )
            if not context_found:
                continue  # Skip — not enough evidence

        for alias in aliases:
            # Skip strict aliases during normal counting
            # (they already passed the context gate above)
            pattern = build_regex_for_alias(alias)
            matches = pattern.findall(text)
            count = len(matches)
            total_occurrences += count

        if total_occurrences > 0:
            detected_skills.append(skill)

    return detected_skills
