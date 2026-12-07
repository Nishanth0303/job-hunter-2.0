#!/usr/bin/env python3
"""JobHuntAI - finds new PHP/Laravel jobs across Indian portals, emails only NEW ones.
Usage: python scan_jobs.py [--force] [--dry-run] [--test-email]"""
import argparse, datetime as dt, html, importlib.util, json, os, re, smtplib, sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import urlparse, parse_qs
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import config as C
except ModuleNotFoundError:
    _tpl_path = os.path.join(HERE, "config.template.py")
    _spec = importlib.util.spec_from_file_location("config", _tpl_path)
    C = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(C)
STATE = os.path.join(HERE, "jobs.json")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}

# portal -> (site filter for Google, regex that ONLY matches an exact job-post URL)
PORTALS = {
 "Naukri":    ("naukri.com/job-listings",     r"naukri\.com/job-listings-"),
 "LinkedIn":  ("linkedin.com/jobs/view",      r"linkedin\.com/jobs/view/"),
 "Indeed":    ("in.indeed.com/viewjob",       r"indeed\.com/(viewjob|rc/clk)"),
 "Foundit":   ("foundit.in/job",              r"foundit\.in/job/"),
 "Hirist":    ("hirist.tech/j",               r"hirist\.(tech|com)/j/"),
 "Instahyre": ("instahyre.com/job",           r"instahyre\.com/job"),
 "Cutshort":  ("cutshort.io/job",             r"cutshort\.io/job"),
 "Wellfound": ("wellfound.com/jobs",          r"wellfound\.com/(jobs/\d+|company/[^/]+/jobs/\d+)"),
 "Glassdoor": ("glassdoor.co.in/job-listing", r"glassdoor\.co\.in/job-listing/"),
 "Shine":     ("shine.com/jobs",              r"shine\.com/jobs/[^/?]+/[^/?]+/\d+"),
 "TimesJobs": ("timesjobs.com/job-detail",    r"timesjobs\.com/job-detail"),
 "Apna":      ("apna.co/job",                 r"apna\.co/job/"),
}
CAREER_HINT = re.compile(r"(jobdetails|job-details|/job/|/jobs/|jobid|requisition|/position)", re.I)
LIST_PAGE = re.compile(r"(/search|[?&](q|keyword|query|text)=|jobs-in-|-jobs-in|/jobs/?$|job-vacancies|/results?\b)", re.I)
NO_LIVENESS = ("naukri.com", "linkedin.com", "indeed.com", "glassdoor", "jooble.org")


def now(): return dt.datetime.now(IST)


# ---------------------------------------------------------------- helpers
KEEP_PARAMS = ("jk", "id", "jobid", "job_id", "jid", "reqid", "requisitionid", "positionid", "jobreqid")

def canon(url):
    p = urlparse(url)
    host = re.sub(r"^(www|in|m)\.", "", p.netloc.lower())
    q = parse_qs(p.query)
    keep = "&".join(f"{k}={v[0]}" for k, v in sorted(q.items()) if k.lower() in KEEP_PARAMS)
    return f"https://{host}{p.path.rstrip('/')}" + (f"?{keep}" if keep else "")

def strip_html(s): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def job_key(title, company):
    return re.sub(r"[^a-z0-9]", "", (title + company).lower())

def portal_of(url):
    for name in C.ENABLED_PORTALS:
        if name in PORTALS and re.search(PORTALS[name][1], url, re.I): return name
    host = urlparse(url).netloc.lower()
    for site in C.CAREER_SITES:
        if site.split("/")[0] in host and CAREER_HINT.search(url) and not LIST_PAGE.search(url):
            return "Career Page"
    return None

def clean_title(raw):
    t = re.sub(r"\s*[-|\u2013]\s*(Naukri|LinkedIn|Indeed|Foundit|Hirist|Glassdoor|Shine|TimesJobs|Apna|Instahyre|Cutshort|Wellfound)[^|]*$", "", raw or "", flags=re.I).strip()
    company = ""
    # Pattern: "Company hiring Title"
    m = re.match(r"^(.+?) hiring (.+?)(?: in .+)?$", t, re.I)
    if m: company, t = m.group(1), m.group(2)
    # Pattern: "Title at Company"
    elif " at " in t:
        t, company = t.rsplit(" at ", 1); company = company.split(" - ")[0]
    # Pattern: "Title - Company - Location"
    elif " - " in t:
        parts = [x.strip() for x in t.split(" - ")]
        if len(parts) >= 3:
            t = parts[0]; company = parts[1]
        elif len(parts) == 2:
            t = parts[0]; company = parts[1]
    # Additional patterns for common job boards
    elif re.match(r"^.+? \| .+? \|", t):  # "Title | Company | Location"
        parts = [x.strip() for x in t.split("|")]
        t = parts[0]; company = parts[1] if len(parts) > 1 else ""
    return t.strip(), company.strip()

def is_list_title(t):
    return bool(re.match(r"^\s*\d[\d,\+]*\s+.*\bjobs?\b", t, re.I) or re.search(r"\bjobs? (in|near)\b|job vacancies", t, re.I))

def exp_ok(text):
    t = text.lower()
    for a, b in re.findall(r"(\d{1,2})\s*(?:-|to|\u2013)\s*(\d{1,2})\s*(?:\+\s*)?(?:yrs|years|yr)", t):
        a, b = int(a), int(b)
        if a > C.MAX_EXP or b < C.MIN_EXP: return False
    for n in re.findall(r"(\d{1,2})\s*\+\s*(?:yrs|years|yr)", t):
        if int(n) > C.MAX_EXP: return False
    return True

def keyword_score(title, text):
    """Resume-based match score (0-99). Higher when job matches resume skills/role/location."""
    t = (title + " " + text).lower()

    # Skill overlap with resume
    skill_score = sum(w for k, w in C.SKILL_WEIGHTS.items() if k in t)

    # Bonus if title matches a preferred role
    role_bonus = 10 if any(r in title.lower() for r in C.RESUME_PREFERRED_ROLES) else 0

    # Bonus if location matches resume location (Chennai)
    loc_bonus = 5 if C.RESUME_LOCATION.lower() in t else 0

    # Experience range bonus (3-8 yrs)
    exp_bonus = 3 if re.search(r"(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*(yrs|years)", t) else 0

    s = 30 + skill_score + role_bonus + loc_bonus + exp_bonus
    return min(99, s)


def resume_match_summary(title, text):
    """Human-readable list of resume skills found in the job, for the AI/email note."""
    t = (title + " " + text).lower()
    found = [k for k in C.RESUME_SKILLS if k in t]
    return ", ".join(found[:8])


# ---------------------------------------------------------------- sources
class Budget:
    serper_calls = 0

def serper(query, errors):
    if Budget.serper_calls >= C.MAX_SERPER_CALLS: return []
    Budget.serper_calls += 1
    r = requests.post("https://google.serper.dev/search", timeout=30,
        headers={"X-API-KEY": C.SERPER_API_KEY, "Content-Type": "application/json"},
        json={"q": query, "gl": "in", "hl": "en", "num": 10, "tbs": C.FRESHNESS})
    if r.status_code != 200:
        raise RuntimeError(f"Serper HTTP {r.status_code}: {r.text[:120]}")
    return r.json().get("organic", [])

def from_serper(stats):
    enabled = [PORTALS[p][0] for p in C.ENABLED_PORTALS if p in PORTALS]
    groups = [enabled[i:i + 4] for i in range(0, len(enabled), 4)]
    queries = []
    for city in C.CITIES:
        for g in groups:
            queries.append((city, "(" + " OR ".join("site:" + s for s in g) + f") {C.SEARCH_TERMS} \"{city}\""))
        if C.CAREER_SITES:
            queries.append((city, "(" + " OR ".join("site:" + s for s in C.CAREER_SITES) + f") {C.SEARCH_TERMS} \"{city}\""))
    out = []
    for city, q in queries:
        try:
            for o in serper(q, stats):
                title, company = clean_title(o.get("title", ""))
                out.append(dict(title=title, company=company, city=city, url=o["link"],
                                text=o.get("snippet", ""), posted=o.get("date", ""), via="Serper"))
            stats["Serper"]["ok"] += 1
        except Exception as e:
            stats["Serper"]["errors"].append(str(e)[:160])
    return out

def from_jooble(stats):
    out = []
    for city in C.CITIES:
        for kw in C.JOOBLE_KEYWORDS:
            try:
                r = requests.post(f"https://jooble.org/api/{C.JOOBLE_API_KEY}", timeout=30,
                                  json={"keywords": kw, "location": city, "page": 1})
                if r.status_code != 200: raise RuntimeError(f"Jooble HTTP {r.status_code}: {r.text[:100]}")
                for j in r.json().get("jobs", []):
                    out.append(dict(title=strip_html(j.get("title")), company=j.get("company", ""),
                        city=j.get("location") or city, url=j["link"], text=strip_html(j.get("snippet")),
                        posted=(j.get("updated") or "")[:10], via="Jooble", src=j.get("source", "")))
                stats["Jooble"]["ok"] += 1
            except Exception as e:
                stats["Jooble"]["errors"].append(str(e)[:160])
    return out

def from_adzuna(stats):
    out = []
    if not (C.ADZUNA_APP_ID and C.ADZUNA_APP_KEY): return out
    for city in C.CITIES:
        try:
            r = requests.get("https://api.adzuna.com/v1/api/jobs/in/search/1", timeout=30, params={
                "app_id": C.ADZUNA_APP_ID, "app_key": C.ADZUNA_APP_KEY, "what": "php laravel developer",
                "where": city, "results_per_page": 20, "max_days_old": 14})
            if r.status_code != 200: raise RuntimeError(f"Adzuna HTTP {r.status_code}")
            for j in r.json().get("results", []):
                out.append(dict(title=strip_html(j["title"]), company=j.get("company", {}).get("display_name", ""),
                    city=j.get("location", {}).get("display_name", city), url=j["redirect_url"],
                    text=strip_html(j.get("description")), posted=(j.get("created") or "")[:10], via="Adzuna"))
            stats["Adzuna"]["ok"] += 1
        except Exception as e:
            stats["Adzuna"]["errors"].append(str(e)[:160])
    return out


# ---------------------------------------------------------------- pipeline
def accept(j):
    """Returns portal label or None. Drops list pages, wrong stack, blocked words, wrong experience."""
    title = j["title"].lower()
    text = j["text"].lower()
    blob = f"{title} {text}"

    if is_list_title(j["title"]): return None

    # Must have PHP/Laravel/CodeIgniter/Vue in TITLE (stronger signal than snippet)
    if not any(k in title for k in C.MUST_HAVE_ANY): return None

    # Block words check
    if any(b in blob for b in C.BLOCK_WORDS): return None

    # Experience check
    if not exp_ok(blob): return None

    # Additional: reject if title mentions Java, Python, .NET, Go, Ruby as PRIMARY role
    primary_non_php = ["java developer", "python developer", ".net developer", "go developer",
                       "golang developer", "ruby developer", "node.js developer", "nodejs developer",
                       "frontend developer", "react developer", "angular developer", "vue developer",
                       "devops engineer", "data engineer", "ml engineer", "ai engineer",
                       "qa engineer", "test engineer", "support engineer", "systems engineer"]
    if any(p in title for p in primary_non_php): return None

    if j["via"] == "Serper": return portal_of(j["url"])
    if j["via"] == "Jooble": return "Jooble" + (f" ({j['src']})" if j.get("src") else "")
    return j["via"]

def still_open(url):
    if any(d in url for d in NO_LIVENESS): return True
    try:
        r = requests.get(url, headers=UA, timeout=12, allow_redirects=True)
        if r.status_code in (404, 410): return False
        if re.search(r"no longer (accepting|available)|job (has )?expired|position (has been )?filled", r.text[:20000], re.I): return False
    except Exception:
        pass
    return True

def ai_review(job):
    """Optional: Claude rates the match. Returns (score, reason) or None."""
    if not C.ANTHROPIC_API_KEY: return None
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=40,
            headers={"x-api-key": C.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": "claude-sonnet-5-5", "max_tokens": 200, "messages": [{"role": "user", "content":
                f"Candidate: {C.MY_PROFILE}\n\nJob title: {job['title']}\nCompany: {job['company']}\nSnippet: {job['text']}\n\n"
                'Rate the fit 0-100 using only what is stated. Reply ONLY JSON: {"score":int,"reason":"max 15 words"}'}]})
        txt = r.json()["content"][0]["text"]
        d = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
        return int(d["score"]), str(d["reason"])[:120]
    except Exception:
        return None

def load_state():
    if os.path.exists(STATE):
        try: return json.load(open(STATE, encoding="utf-8"))
        except Exception: pass
    return {"jobs": {}, "keys": {}}

def run(dry=False, force=False, collected=None):
    h = now().hour
    if not force and not (C.ACTIVE_HOURS_IST[0] <= h < C.ACTIVE_HOURS_IST[1]):
        print(f"Outside active hours ({h}h IST) - skipping."); return
    stats = {s: {"ok": 0, "errors": []} for s in ("Serper", "Jooble", "Adzuna")}
    if collected is None:
        collected = []
        for fn in (from_serper, from_jooble, from_adzuna):
            try: collected += fn(stats)
            except Exception as e: print("source failed:", e)
    state = load_state(); jobs, keys = state["jobs"], state["keys"]
    today = now().date().isoformat(); added = 0; ai_used = 0
    for j in collected:
        portal = accept(j)
        if not portal: continue
        url = canon(j["url"]); k = job_key(j["title"], j["company"]) if j["company"] else url
        if url in jobs or (j["company"] and keys.get(k) and keys[k] != url): continue
        if not still_open(j["url"]): continue
        rec = dict(title=j["title"], company=j["company"], city=j["city"], portal=portal, url=j["url"],
                   posted=j["posted"], snippet=j["text"][:300], first_seen=today,
                   match=keyword_score(j["title"], j["text"]), emailed=False, ai="",
                   skills=resume_match_summary(j["title"], j["text"]))
        if rec["match"] >= C.MIN_MATCH_TO_EMAIL - 10 and ai_used < C.AI_MAX_PER_RUN:
            res = ai_review(rec)
            if res: rec["match"], rec["ai"] = res; ai_used += 1
        jobs[url] = rec; keys[k] = url; added += 1
    cutoff = (now().date() - dt.timedelta(days=C.KEEP_DAYS)).isoformat()
    state["jobs"] = {u: r for u, r in jobs.items() if r["first_seen"] >= cutoff}
    state["keys"] = {k: u for k, u in keys.items() if u in state["jobs"]}
    fresh = sorted((r for r in state["jobs"].values() if not r["emailed"] and r["match"] >= C.MIN_MATCH_TO_EMAIL),
                   key=lambda r: -r["match"])[:C.MAX_JOBS_PER_EMAIL]
    total_ok = sum(s["ok"] for s in stats.values())
    state["stats"], state["updated"] = stats, now().isoformat()
    print(f"collected={len(collected)} added={added} to_email={len(fresh)} serper_calls={Budget.serper_calls}")
    if fresh:
        if send_jobs_email(fresh, dry):
            for r in fresh: r["emailed"] = True
    elif total_ok == 0 and collected == [] :
        send_alert("Every source failed", json.dumps(stats, indent=1), dry)
    json.dump(state, open(STATE, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


# ---------------------------------------------------------------- email
def build_email(jobs):
    rows = ""
    for i, j in enumerate(jobs, 1):
        col = "#16a34a" if j["match"] >= 85 else "#2563eb" if j["match"] >= 70 else "#d97706"
        sub = " | ".join(x for x in (j["company"], j["city"], j["posted"]) if x)
        note = f"<br><span style='color:#555;font-size:12px'>AI: {html.escape(j['ai'])}</span>" if j["ai"] else ""
        rows += (f"<tr><td style='padding:10px;border-bottom:1px solid #eee'>{i}</td>"
                 f"<td style='padding:10px;border-bottom:1px solid #eee'>"
                 f"<a href='{html.escape(j['url'])}' style='font-weight:bold;color:#1d4ed8;text-decoration:none'>{html.escape(j['title'])}</a>"
                 f"<br><span style='color:#555;font-size:13px'>{html.escape(sub)}</span>{note}</td>"
                 f"<td style='padding:10px;border-bottom:1px solid #eee'>{html.escape(j['portal'])}</td>"
                 f"<td style='padding:10px;border-bottom:1px solid #eee;color:{col};font-weight:bold'>{j['match']}%</td>"
                 f"<td style='padding:10px;border-bottom:1px solid #eee'><a href='{html.escape(j['url'])}' "
                 f"style='background:#1d4ed8;color:#fff;padding:6px 12px;border-radius:6px;text-decoration:none'>Apply</a></td></tr>")
    page = (f"<div style='font-family:Arial,sans-serif;max-width:820px'><h2>JobHuntAI: {len(jobs)} new job(s)</h2>"
            f"<p style='color:#555'>{now().strftime('%d %b %Y, %I:%M %p')} IST. Each link opens the exact job post.</p>"
            "<table style='border-collapse:collapse;width:100%'><tr style='background:#f3f4f6;text-align:left'>"
            "<th style='padding:10px'>#</th><th style='padding:10px'>Job</th><th style='padding:10px'>Portal</th>"
            "<th style='padding:10px'>Match</th><th style='padding:10px'></th></tr>" + rows + "</table></div>")
    plain = "\n".join(f"{i}. [{j['match']}%] {j['title']} - {j['company']} ({j['city']}) via {j['portal']}\n   {j['url']}" for i, j in enumerate(jobs, 1))
    return page, plain

def _send(subject, page, plain, dry):
    if dry:
        os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
        open(os.path.join(HERE, "out", "last_email.html"), "w", encoding="utf-8").write(page)
        print("DRY RUN - email saved to out/last_email.html:", subject); return True
    try:
        m = MIMEMultipart("alternative"); m["Subject"], m["From"], m["To"] = subject, C.EMAIL_FROM, C.EMAIL_TO
        m.attach(MIMEText(plain, "plain", "utf-8")); m.attach(MIMEText(page, "html", "utf-8"))
        with smtplib.SMTP_SSL(C.SMTP_HOST, C.SMTP_PORT, timeout=30) as s:
            s.login(C.EMAIL_FROM, C.GMAIL_APP_PASSWORD); s.sendmail(C.EMAIL_FROM, [C.EMAIL_TO], m.as_string())
        print("Email sent:", subject); return True
    except Exception as e:
        print("EMAIL FAILED:", e); return False

def send_jobs_email(jobs, dry):
    page, plain = build_email(jobs)
    return _send(f"JobHuntAI: {len(jobs)} new job(s) - {now().strftime('%d %b %I:%M %p')}", page, plain, dry)

def send_alert(title, body, dry):
    _send(f"JobHuntAI ALERT: {title}", f"<pre>{html.escape(body)}</pre>", body, dry)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test-email", action="store_true")
    a = ap.parse_args()
    if a.test_email:
        send_jobs_email([dict(title="Test PHP Developer", company="JobHuntAI", city="Chennai", portal="Test",
                              url="https://example.com", posted="today", match=99, ai="email setup works")], a.dry_run)
    else:
        run(dry=a.dry_run, force=a.force)
