# ======================================================================
#  JobHuntAI - TEMPLATE. Copy to config.py and fill in your keys.
#  IMPORTANT: keep your config.py OUT OF GIT (it's in .gitignore).
#  GitHub Actions: add keys as repository Secrets (Settings → Secrets → Actions).
# ======================================================================

import os

# ---------- API KEYS (set via GitHub Secrets or local config.py) ----------
FIRECRAWL_API_KEY    = os.environ.get("FIRECRAWL_API_KEY", "")     # https://firecrawl.dev
ANTHROPIC_API_KEY    = os.environ.get("ANTHROPIC_API_KEY", "")     # optional: AI match check

# ---------- EMAIL (Gmail App Password, not your normal password) ----------
EMAIL_FROM         = os.environ.get("EMAIL_FROM") or "r.nishanth2004@gmail.com"
EMAIL_TO           = os.environ.get("EMAIL_TO") or "r.nishanth2004@gmail.com"
GMAIL_APP_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD", "") # 16-char app password
SMTP_HOST, SMTP_PORT = "smtp.gmail.com", 465

# ---------- WHAT TO SEARCH ----------
CITIES = ["Chennai", "Coimbatore", "Bengaluru"]
SEARCH_TERMS = '(PHP OR Laravel OR CodeIgniter OR "Vue.js") (developer OR engineer)'
MIN_EXP, MAX_EXP = 3, 8              # years; jobs outside this range are dropped

BLOCK_WORDS = ["salesforce", "servicenow", "workday", "peoplesoft", "sap abap", "cobol", "pega",
               "oracle apex", "intern ", "internship", "fresher", "10+ years", "12+ years", "15+ years",
               "junior", "entry level", "entry-level", "0-1 year", "0-2 year", "0 to 1", "0 to 2",
               "trainee", "graduate", "campus", "0 year", "1 year exp", "1 yr exp"]
MUST_HAVE_ANY = ["php", "laravel", "codeigniter", "vue"]

# ---------- RESUME DATA ----------
RESUME_SKILLS = ["php", "laravel", "codeigniter", "mysql", "rest api", "javascript", "jquery", "ajax",
                 "html5", "css3", "bootstrap", "react", "git", "node.js", "cloud s3", "payment gateway",
                 "erp", "cms", "billing", "e-commerce", "scrum", "docker", "ci/cd", "vue"]
RESUME_EXPERIENCE_YEARS = 5
RESUME_LOCATION = "Chennai"
RESUME_PREFERRED_ROLES = ["php developer", "laravel developer", "codeigniter developer",
                          "full stack developer", "application developer", "web developer"]

# ---------- MATCHING (weights add up; capped at 99) ----------
SKILL_WEIGHTS = {"php": 20, "laravel": 15, "codeigniter": 10, "mysql": 8, "react": 5, "vue": 5,
                 "rest api": 5, "api": 2, "scrum": 3, "agile": 2, "git": 2, "docker": 2, "ci/cd": 2}
MIN_MATCH_TO_EMAIL = 60
MAX_JOBS_PER_EMAIL = 40
MY_PROFILE = ("Nishanth R, 5 years: PHP 7.4-8.3, Laravel, CodeIgniter, MySQL, React, Vue 3 (basic), "
              "REST APIs, payment gateways, ERP/CMS/billing/e-commerce, Scrum, Git, Docker (basic), CI/CD. "
              "Based in Chennai. Wants mid-level PHP/Full Stack/Application Developer roles (3-8 yrs).")
AI_MAX_PER_RUN = 15                  # AI checks per run (only if ANTHROPIC_API_KEY is set)

# ---------- SCHEDULE / LIMITS ----------
KEEP_DAYS = 45