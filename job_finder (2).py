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

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>My job matches</title>
<style>
:root{color-scheme:light dark;--bg:#f3f7f7;--card:#fff;--ink:#14292c;--soft:#51686b;--line:#cfdddd;--main:#0b6e75}
@media(prefers-color-scheme:dark){:root{--bg:#0f1c1e;--card:#182a2d;--ink:#e8f1f1;--soft:#a3babc;--line:#30474a;--main:#6fd0d6}}
body{margin:0 auto;max-width:42rem;padding:1rem;background:var(--bg);color:var(--ink);font:17px/1.5 system-ui,sans-serif}
h1{margin:0}p{margin:.3rem 0;color:var(--soft)}
input,button,.open{font:inherit;min-height:44px;box-sizing:border-box;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);padding:.5rem .8rem}
input{width:100%;margin:.8rem 0}
nav{display:flex;flex-wrap:wrap;gap:.4rem}button[aria-pressed=true]{background:var(--main);color:var(--bg)}
article{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1rem;margin:.8rem 0}
h2{font-size:1.1rem;margin:0}.open{display:inline-block;color:var(--main);font-weight:600;text-decoration:none;margin:.5rem .4rem 0 0}
[hidden]{display:none}
</style>
<h1>My job matches</h1><p>Updated __TODAY__. __STATUS__</p>
<input id="q" type="search" aria-label="Search jobs" placeholder="Search by job or organisation">
<nav><button data-f="" aria-pressed="true">All</button><button data-f="new">New today</button>
<button data-f="research">Research</button><button data-f="srh">SRHR</button><button data-f="gbv">GBV</button>
<button data-f="saved">Saved</button></nav>
<p id="count" role="status"></p>
<main>__CARDS__</main>
<script>
let saved=[],f="";
try{saved=JSON.parse(localStorage.getItem("saved"))||[]}catch(e){}
const cards=[...document.querySelectorAll("article")],q=document.getElementById("q");
function show(){let n=0;for(const c of cards){const s=saved.includes(c.dataset.id),b=c.querySelector("button");
b.textContent=s?"Saved ✓":"Save";b.setAttribute("aria-pressed",s);
const ok=(!f||(f=="saved"?s:c.dataset.tags.split(" ").includes(f)))&&c.textContent.toLowerCase().includes(q.value.toLowerCase());
c.hidden=!ok;if(ok)n++}
document.getElementById("count").textContent=n?n+(n==1?" job":" jobs"):"No jobs here. Tap All or clear the search."}
q.oninput=show;
for(const b of document.querySelectorAll("nav button"))b.onclick=()=>{f=b.dataset.f;for(const x of document.querySelectorAll("nav button"))x.setAttribute("aria-pressed",x==b);show()};
for(const c of cards)c.querySelector("button").onclick=()=>{const i=c.dataset.id;saved=saved.includes(i)?saved.filter(x=>x!=i):[...saved,i];try{localStorage.setItem("saved",JSON.stringify(saved))}catch(e){}show()};
show();
</script></html>"""

def write_page(jobs, today, notes):
    e = html.escape
    cards = ""
    for link, j in sorted(jobs.items(), key=lambda x: (x[1]["first"], x[1]["score"]), reverse=True):
        if not link.startswith("https://"):
            continue
        words = " ".join(j["why"] + [j["title"].lower()])
        tags = [tag for tag, keys in (("research", RESEARCH), ("srh", SRH + ["sexual", "reproductive"]),
                ("gbv", ["gbv", "gender-based violence"])) if any(has(k, words) for k in keys)]
        if j["first"] == today:
            tags.append("new")
        new = "New today. " if j["first"] == today else ""
        close = f"Closes {e(j['closing'])}." if j["closing"] else "Check the deadline in the advert."
        cards += (f'<article data-id="{e(link)}" data-tags="{" ".join(tags)}"><h2>{e(j["title"])}</h2>'
                  f'<p>{new}{e(j["source"])}, found {j["first"]}. {close}</p>'
                  f'<a class="open" href="{e(link)}" target="_blank" rel="noopener">Read and apply</a>'
                  f'<button>Save</button></article>')
    good = [n.split(":")[0] for n in notes if n.endswith(": checked")]
    status = "Checked: " + ", ".join(good) + "." if good else "No source could be checked today."
    with_data = PAGE.replace("__TODAY__", today).replace("__STATUS__", e(status)).replace("__CARDS__", cards)
    os.makedirs("site", exist_ok=True)
    with open("site/index.html", "w", encoding="utf-8") as fh:
        fh.write(with_data)

if __name__ == "__main__":
    main()
