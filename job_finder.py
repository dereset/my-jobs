"""Daily job finder: reads job sources, keeps matches, writes site/index.html."""
import datetime as dt, html, json, os, re, urllib.parse, urllib.request
import feedparser

# Edit these lists to change what counts as a match (lowercase).
TITLE = ["public health", "reproductive", "srh", "srhr", "sexual", "gbv", "gender",
         "maternal", "mnch", "rmnch", "rmncah", "adolescent", "family planning",
         "midwif", "health advisor", "health specialist", "health coordinator",
         "health officer", "health program", "health project", "health system",
         "health consultant", "nutrition", "monitoring and evaluation", "meal",
         "behaviour change", "behavior change", "sbc", "safeguarding", "psea",
         "pharmacist"]
BODY = ["reproductive health", "family planning", "gender-based violence", "gbv",
        "maternal", "adolescent", "rmnch", "midwif", "public health"]
# Sexual and reproductive health services: one mention anywhere is enough.
SRH = ["sexual and reproductive", "reproductive health", "srh", "srhr", "srhs",
       "family planning", "contraception", "contraceptive", "abortion care",
       "post-abortion", "ppfp", "ppiucd", "antenatal", "postnatal", "obstetric",
       "fistula", "youth-friendly", "youth friendly", "sexually transmitted", "misp"]
# Research jobs count when they also mention RMNCAH-N (or an SRH term above).
RESEARCH = ["research", "researcher", "principal investigator", "co-investigator",
            "postdoc", "post-doctoral", "postdoctoral", "research fellow",
            "evaluation consultant", "study coordinator"]
RMNCAHN = ["rmncah", "rmnch", "mnch", "maternal", "newborn", "neonatal",
           "child health", "adolescent", "nutrition", "gbv", "gender-based violence"]
KEEP_DAYS = 45
UA = {"User-Agent": "personal-job-finder/1.0"}

def has(term, text):
    end = "" if term == "midwif" else r"(?![a-z])"
    return re.search(r"(?<![a-z])" + re.escape(term) + end, text) is not None

def score(title, body):
    t = [w for w in TITLE if has(w, title.lower())]
    b = [w for w in BODY if has(w, body.lower())]
    srh = [w for w in SRH if has(w, (title + " " + body).lower())]
    text = (title + " " + body).lower()
    r = [w for w in RESEARCH if has(w, title.lower())]
    area = [w for w in RMNCAHN if has(w, text)]
    research = bool(r) and bool(area or srh)
    if research:
        t, b = t + r, b + area
    if not t and not srh and len(b) < 3:
        return 0, []
    return 5 * len(t) + 3 * len(srh) + len(b) + 10 * research, sorted(set(t + b + srh))

def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()

def geezjobs():
    feed = feedparser.parse(fetch("https://geezjobs.com/rss"))
    if not feed.entries:
        raise RuntimeError("feed was empty or unreadable")
    for e in feed.entries:
        yield e.title, e.link, e.get("summary", ""), "GeezJobs", ""

def reliefweb():
    name = os.environ.get("RELIEFWEB_APPNAME")
    if not name:
        raise RuntimeError("skipped until RELIEFWEB_APPNAME is set")
    q = [("appname", name), ("filter[field]", "country.name"),
         ("filter[value]", "Ethiopia"), ("limit", 200), ("sort[]", "date.created:desc")]
    q += [("fields[include][]", f) for f in ("title", "url", "body", "date.closing")]
    data = json.loads(fetch("https://api.reliefweb.int/v2/jobs?" + urllib.parse.urlencode(q)))
    for item in data["data"]:
        f = item["fields"]
        yield (f["title"], f["url"], f.get("body", ""), "ReliefWeb",
               f.get("date", {}).get("closing", "")[:10])

def main():
    today = dt.date.today().isoformat()
    try:
        with open("jobs.json", encoding="utf-8") as fh:
            jobs = json.load(fh)
    except FileNotFoundError:
        jobs = {}
    notes, failed = [], 0
    for source in (geezjobs, reliefweb):
        try:
            for title, link, body, name, closing in source():
                s, why = score(title, body)
                if s:
                    first = jobs.get(link, {}).get("first", today)
                    jobs[link] = dict(title=title, source=name, score=s, why=why,
                                      first=first, seen=today, closing=closing)
            notes.append(f"{source.__name__}: checked")
        except Exception as err:
            failed += 1
            notes.append(f"{source.__name__}: {err}")
    cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    jobs = {k: v for k, v in jobs.items()
            if v["seen"] >= cutoff and not (v["closing"] and v["closing"] < today)}
    with open("jobs.json", "w", encoding="utf-8") as fh:
        json.dump(jobs, fh, ensure_ascii=False, indent=1)
    write_page(jobs, today, notes)
    print("\n".join(notes), f"\n{len(jobs)} matching jobs")
    if failed == 2:
        raise SystemExit("No source could be read")

def write_page(jobs, today, notes):
    e = html.escape
    rows = ""
    for link, j in sorted(jobs.items(), key=lambda x: (x[1]["first"], x[1]["score"]), reverse=True):
        if not link.startswith("https://"):
            continue
        new = "<b>New today</b> · " if j["first"] == today else ""
        close = f" · closes {e(j['closing'])}" if j["closing"] else ""
        rows += (f'<li><a href="{e(link)}">{e(j["title"])}</a><p>{new}{e(j["source"])}'
                 f' · found {j["first"]}{close}<br>Matched: {e(", ".join(j["why"]))}</p></li>')
    os.makedirs("site", exist_ok=True)
    with open("site/index.html", "w", encoding="utf-8") as fh:
        fh.write(f"""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>My job matches</title>
<style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui;max-width:42rem;margin:auto;padding:1rem}}
ul{{padding:0;list-style:none}}li{{border-top:1px solid #8886;padding:.8rem 0}}a{{font-weight:600}}
p{{margin:.3rem 0}}input{{width:100%;padding:.6rem;font:inherit;box-sizing:border-box}}</style>
<h1>My job matches</h1><p>Updated {today}. {e("; ".join(notes))}</p>
<input aria-label="Filter jobs" placeholder="Type to filter, e.g. GBV" oninput="for(const l of document.querySelectorAll('li'))l.hidden=!l.textContent.toLowerCase().includes(this.value.toLowerCase())">
<ul>{rows or "<li>No matches yet. Check again tomorrow.</li>"}</ul>""")

if __name__ == "__main__":
    main()
