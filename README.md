# JobHuntAI (personal)
Finds PHP / Laravel / CodeIgniter jobs on 12 Indian portals + company career pages + Jooble/Adzuna,
every 3 hours, and EMAILS only the new ones. Each link opens the exact job post.

## Setup (10 minutes)
1. Open `config.py`, paste: SERPER_API_KEY, JOOBLE_API_KEY, GMAIL_APP_PASSWORD (Google Account > Security
   > 2-Step Verification > App passwords). Change cities / skills / experience there too.
2. Test email on your PC:  `pip install requests` then `python scan_jobs.py --test-email`
3. Test a real scan without emailing:  `python scan_jobs.py --force --dry-run`  (see out/last_email.html)
4. Create a **PRIVATE** GitHub repo, upload all files (keys are in config.py, so never public).
5. Repo > Actions > "JobHuntAI scan" > Run workflow. After that it runs by itself every 3 hours.

## Run on your own PC instead (Windows)
`schtasks /create /sc hourly /mo 3 /tn JobHuntAI /tr "python C:\path\to\scan_jobs.py"`

## Change keys later
Edit the key line in `config.py` and commit. Nothing else to change.

## Notes
- Serper uses about 1 credit per query: ~12-15 per run. Active hours (6am-11pm IST) = 6 runs/day.
  Lower CITIES or widen the schedule if credits run low.
- Portals are found through Google results (no scraping or logins), so a few posts may be closed;
  dead links (404 / "expired") are filtered where the site allows checking.
- If a portal always returns 0, its URL pattern in scan_jobs.py PORTALS may need a tweak.
- jobs.json is the history; it also lists per-source errors under "stats".
