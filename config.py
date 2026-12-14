"""
Configuration settings for the Automated Event Classification and Newsletter PDF Generator.
All default categories, keywords, weights, thresholds, and report settings are defined here.
"""

from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv()

# Base directories
BASE_DIR = Path(__file__).resolve().parent
TEMP_DIR = BASE_DIR / "temp"
ASSETS_DIR = BASE_DIR / "assets"

# Supported input file extensions
SUPPORTED_EXTENSIONS = [".pdf", ".docx", ".jpg", ".jpeg", ".png"]
MAX_FILE_SIZE_MB = 50

# Default Categories (matching Distribution of Activities reference)
DEFAULT_CATEGORIES = [
    "Workshops",
    "Technical Talks",
    "Alumni Interactions",
    "Outreach Activities",
    "Industrial Visits",
    "Codeathons",
    "Technical Symposium",
    "Faculty Achievements",
    "Other",
]

# Category Color Mapping (Hex for UI and PDF — matching reference pie chart)
CATEGORY_COLORS = {
    "Workshops": "#3B6E9C",              # Steel Blue
    "Technical Talks": "#E68A3E",        # Warm Orange
    "Alumni Interactions": "#385E2B",    # Forest Green
    "Outreach Activities": "#2294C9",    # Cerulean Blue
    "Industrial Visits": "#753B7D",      # Plum Purple
    "Codeathons": "#6AA832",             # Leaf Green
    "Technical Symposium": "#2F3E4E",    # Dark Slate
    "Faculty Achievements": "#B45309",   # Rich Amber / Gold
    "Other": "#6B7280",                  # Slate Gray
}

# Default Keywords and Weights — MASSIVELY EXPANDED (50+ per category)
DEFAULT_KEYWORDS = {
    "Workshops": {
        "workshop": 5,
        "workshops": 5,
        "training workshop": 5,
        "hands-on workshop": 5,
        "skill development workshop": 5,
        "hands-on": 4,
        "hands on": 4,
        "training": 4,
        "training program": 4,
        "training session": 4,
        "interactive training": 4,
        "technical training": 4,
        "practical session": 4,
        "lab session": 4,
        "laboratory session": 4,
        "demo session": 3,
        "demonstration session": 3,
        "interactive session": 3,
        "skill development": 4,
        "skill building": 4,
        "tutorial": 3,
        "tutorials": 3,
        "masterclass": 4,
        "bootcamp": 4,
        "boot camp": 4,
        "crash course": 3,
        "intensive course": 3,
        "short course": 3,
        "workshop on": 4,
        "software training": 4,
        "hardware workshop": 4,
        "maker workshop": 4,
        "coding workshop": 3,
        "faculty development": 4,
        "fdp": 4,
        "certification": 3,
        "certificate course": 3,
        "value-added course": 3,
        "value added course": 3,
    },
    "Technical Talks": {
        "technical talk": 5,
        "technical talks": 5,
        "tech talk": 5,
        "guest lecture": 5,
        "guest lectures": 5,
        "expert lecture": 5,
        "expert talk": 5,
        "expert session": 4,
        "invited talk": 5,
        "keynote": 4,
        "keynote address": 5,
        "keynote speaker": 4,
        "seminar": 5,
        "seminars": 5,
        "webinar": 5,
        "webinars": 5,
        "distinguished lecture": 5,
        "industry talk": 4,
        "industry expert": 4,
        "resource person": 3,
        "speaker": 3,
        "lecture": 4,
        "talk on": 4,
        "panel discussion": 4,
        "fireside chat": 4,
        "colloquium": 4,
        "knowledge sharing": 3,
        "awareness talk": 3,
        "career guidance": 3,
        "orientation talk": 3,
        "motivational talk": 3,
        "session on": 3,
        "delivered a talk": 4,
        "delivered a lecture": 4,
        "addressed the gathering": 2,
    },
    "Alumni Interactions": {
        "alumni": 5,
        "alumni interaction": 5,
        "alumni interactions": 5,
        "alumni talk": 5,
        "alumni meet": 5,
        "alumni connect": 5,
        "alumni session": 5,
        "alumni lecture": 5,
        "alumni mentoring": 5,
        "alumni mentorship": 5,
        "alumni day": 4,
        "alumni reunion": 5,
        "alumnus": 5,
        "alumna": 5,
        "former student": 4,
        "former students": 4,
        "passed out batch": 4,
        "graduated batch": 4,
        "reunion": 3,
        "homecoming": 4,
        "interaction with alumni": 5,
        "senior alumni": 5,
        "distinguished alumnus": 5,
        "distinguished alumni": 5,
        "alumni association": 5,
    },
    "Outreach Activities": {
        "outreach": 5,
        "outreach activity": 5,
        "outreach activities": 5,
        "outreach program": 5,
        "community outreach": 5,
        "social outreach": 5,
        "rural outreach": 5,
        "school outreach": 5,
        "nss": 5,
        "national service scheme": 5,
        "blood donation": 5,
        "blood donation camp": 5,
        "plantation": 4,
        "tree plantation": 5,
        "swachh bharat": 5,
        "cleanliness drive": 5,
        "awareness drive": 4,
        "awareness camp": 4,
        "community service": 5,
        "social service": 5,
        "social responsibility": 4,
        "village": 4,
        "rural school": 5,
        "government school": 5,
        "digital literacy": 4,
        "charity": 4,
        "donation drive": 4,
        "health camp": 5,
        "medical camp": 5,
        "orphanage": 4,
        "old age home": 4,
        "unnat bharat": 5,
        "rotaract": 4,
        "volunteer": 3,
        "volunteering": 3,
        "civic": 3,
    },
    "Industrial Visits": {
        "industrial visit": 5,
        "industrial visits": 5,
        "industry visit": 5,
        "field visit": 5,
        "factory visit": 5,
        "plant visit": 5,
        "company visit": 5,
        "corporate visit": 5,
        "site visit": 4,
        "study tour": 4,
        "industrial tour": 5,
        "industry tour": 5,
        "technical visit": 4,
        "visited the company": 4,
        "visited the industry": 4,
        "visited the plant": 4,
        "manufacturing unit": 4,
        "software park": 3,
        "tech park": 3,
        "research center visit": 4,
        "isro": 3,
        "drdo": 3,
        "infosys": 2,
        "wipro": 2,
        "bosch": 2,
        "industrial exposure": 4,
    },
    "Codeathons": {
        "codeathon": 5,
        "codeathons": 5,
        "codathon": 5,
        "codathons": 5,
        "code-a-thon": 5,
        "code a thon": 5,
        "hackathon": 5,
        "hackathons": 5,
        "hack": 4,
        "buildathon": 5,
        "ideathon": 5,
        "designathon": 5,
        "innovathon": 5,
        "coding contest": 5,
        "coding competition": 5,
        "coding challenge": 5,
        "competitive programming": 5,
        "programming contest": 5,
        "programming competition": 5,
        "algorithm challenge": 5,
        "debugging contest": 5,
        "bug hunt": 4,
        "code sprint": 5,
        "coding sprint": 5,
        "hackerrank": 4,
        "leetcode": 4,
        "codeforces": 4,
        "codechef": 4,
        "24-hour": 4,
        "12-hour": 4,
        "36-hour": 4,
        "48-hour": 4,
        "prototype challenge": 4,
        "innovation challenge": 4,
        "working prototype": 3,
        "mvp": 3,
        "problem solving": 3,
        "programming": 3,
        "coding": 3,
    },
    "Technical Symposium": {
        "technical symposium": 5,
        "symposium": 5,
        "national symposium": 5,
        "state level symposium": 5,
        "tech fest": 5,
        "techfest": 5,
        "technical fest": 5,
        "technical festival": 5,
        "project exhibition": 5,
        "project expo": 5,
        "tech expo": 5,
        "paper presentation": 5,
        "poster presentation": 5,
        "conference": 4,
        "national conference": 5,
        "international conference": 5,
        "conclave": 4,
        "summit": 4,
        "technical quiz": 4,
        "quiz competition": 4,
        "debate competition": 3,
        "competition": 3,
        "contest": 3,
        "championship": 3,
        "robotics": 3,
        "expo": 4,
        "exhibition": 4,
        "annual tech": 4,
        "inter-collegiate": 3,
        "intercollegiate": 3,
        "state-level": 3,
        "national-level": 3,
    },
    "Faculty Achievements": {
        "faculty achievement": 6,
        "faculty achievements": 6,
        "faculty award": 6,
        "faculty recognition": 6,
        "faculty publication": 6,
        "faculty": 3,
        "professor": 3,
        "assistant professor": 4,
        "associate professor": 4,
        "dr.": 2,
        "hod": 3,
        "head of department": 3,
        "published a paper": 5,
        "published paper": 5,
        "research paper": 5,
        "journal publication": 5,
        "scopus": 5,
        "scopus indexed": 5,
        "web of science": 5,
        "sci indexed": 5,
        "ieee transaction": 5,
        "springer": 4,
        "elsevier": 4,
        "book chapter": 5,
        "authored a book": 5,
        "patent": 5,
        "patent granted": 6,
        "patent published": 6,
        "patent filed": 5,
        "indian patent": 5,
        "copyright": 4,
        "research grant": 6,
        "funded project": 6,
        "funding": 4,
        "grant sanctioned": 6,
        "vgst": 5,
        "kscst": 4,
        "dst": 4,
        "aicte": 4,
        "best paper award": 6,
        "best paper": 5,
        "best teacher": 5,
        "best faculty": 6,
        "awarded": 4,
        "honored": 4,
        "honoured": 4,
        "felicitated": 5,
        "achievement": 4,
        "achievements": 4,
        "phd awarded": 6,
        "doctoral degree": 5,
        "conferred phd": 6,
        "session chair": 5,
        "editorial board": 5,
        "reviewer": 4,
        "invited as resource person": 5,
        "delivered keynote": 4,
        "fellowship": 5,
        "nptel topper": 5,
        "elite gold": 4,
        "topper": 3,
    },
    "Other": {},
}

# Classification Confidence Thresholds
CONFIDENCE_THRESHOLDS = {
    "HIGH": 0.80,    # >= 80%
    "MEDIUM": 0.50,  # 50% - 79%
    "LOW": 0.00,     # < 50%
}

# Ambiguity Detection Configuration
AMBIGUITY_CONFIG = {
    "MAX_SCORE_DIFFERENCE": 3,       # If diff between 1st and 2nd rank <= 3, flag ambiguous
    "MIN_CONFIDENCE_FOR_SURE": 0.60,
    "MIN_SCORE_THRESHOLD": 4,        # Below this, mark needs_review
}

# Layer Weights for Text Classification
# Controls how much keyword matches in each text layer contribute to the category score
LAYER_WEIGHTS = {
    "title_line": 2.5,   # Title matches are most important (2.5x weight)
    "first_para": 1.5,   # First paragraph matches are moderately important (1.5x weight)
    "body": 1.0,         # Body matches have baseline weight (1.0x)
}

# Default Report Settings
DEFAULT_REPORT_SETTINGS = {
    "institution_name": "Vidyavardhaka College of Engineering",
    "department_name": "Department of Computer Science & Engineering",
    "report_title": "Department Event Newsletter",
    "subtitle": "Comprehensive Academic & Co-Curricular Activity Report",
    "academic_year": "2026–2027",
    "reporting_period": "June 2026 – September 2026",
    "logo_path": None,
    "use_default_cover": True,
    "primary_color": "#156082", # Reference Newsletter Teal-Blue
    "secondary_color": "#E68A3E", # Warm Accent Orange
}

# Gemini API Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-1.5-flash"

# OCR Configuration
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")
