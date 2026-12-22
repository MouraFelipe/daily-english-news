import re, sys, urllib.request
from pipeline.ingestion import parse_feed, USER_AGENT
FULL = ("white-tailed-deer-glow", "odysseys-final-images", "grassroots-paralegals")
C = {"gv": "https://globalvoices.org/feed/", "futurity": "https://www.futurity.org/feed/", "nasa": "https://www.nasa.gov/feed/",
     "owid": "https://ourworldindata.org/atom-data-insights.xml", "loc": "https://blogs.loc.gov/loc/feed/"}
for name, url in C.items():
    data = None
    for t in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
                data = r.read(); break
        except Exception as e:
            print("retry", name, e)
    if not data: continue
    print("=====", name)
    for i in parse_feed(data, {"name": name, "license": "", "license_url": ""}):
        lines = i.text.split("\n")
        partner = [l[:260] for l in lines if re.search(r"republish|originally published|first published|partnership|appeared (on|in)|content[- ]sharing|copyright|©|licen[cs]e", l, re.I)]
        print(f"# {i.title[:70]} [{i.words}] INICIO={lines[0][:90]!r} FIM={' / '.join(lines[-3:])[-170:]!r}" + (f" PARCEIRO={partner[:2]}" if partner else ""))
    for i in parse_feed(data, {"name": name, "license": "", "license_url": ""}):
        if any(k in i.link for k in FULL):
            print("@@@", i.title, "|", i.author, "|", i.published, "|", i.link); print("\n".join("> " + l for l in i.text.split("\n")))
    sys.stdout.flush()
