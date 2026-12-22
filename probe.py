import time, statistics, urllib.request, sys
from pipeline.ingestion import parse_feed, USER_AGENT
C = {
 "gv": "https://globalvoices.org/feed/",
 "gv-lang": "https://globalvoices.org/lang/en/feed/",
 "owid-insights": "https://ourworldindata.org/atom-data-insights.xml",
 "owid": "https://ourworldindata.org/atom.xml",
 "scidev": "https://www.scidev.net/global/feed/",
 "360info": "https://360info.org/feed/",
 "nist": "https://www.nist.gov/news-events/news/rss.xml",
 "nih": "https://www.nih.gov/news-releases/feed.xml",
 "noaa": "https://www.noaa.gov/rss.xml",
 "loc": "https://blogs.loc.gov/loc/feed/",
 "earthobs": "https://earthobservatory.nasa.gov/feeds/earth-observatory.rss",
 "nasa": "https://www.nasa.gov/feed/",
 "futurity": "https://www.futurity.org/feed/",
}
src = {"license": "x", "license_url": "x"}
for name, url in C.items():
    t = time.time()
    try:
        r = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(r, timeout=60) as resp:
            data = resp.read(); final = resp.geturl()
        items = parse_feed(data, {**src, "name": name})
        print(f"{name}: OK {time.time()-t:.1f}s {len(data)//1024}KB itens={len(items)} palavras={[i.words for i in items][:12]} datas={sorted({str(i.published) for i in items}, reverse=True)[:5]} {final if final!=url else ''}")
        for i in items[:8]:
            print(f"    {i.published} | {i.title[:95]} | {i.link[:110]} | autor={i.author[:30]!r} | tags={i.tags[:4]}")
        print("    fim do 1o texto:", repr(items[0].text[-160:]))
    except Exception as e:
        print(f"{name}: FALHOU {time.time()-t:.1f}s {type(e).__name__}: {str(e)[:120]}")
    sys.stdout.flush()
