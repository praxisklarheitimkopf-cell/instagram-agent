"""Postet alle 3 Tage automatisch auf Instagram. Aufruf: python agent.py [--test]"""
import datetime as dt, json, os, sys, time, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

API = "https://graph.facebook.com/v25.0"
TZ = ZoneInfo("Europe/Zurich")
TEST = "--test" in sys.argv
WIX = "https://static.wixstatic.com/media/{id}/v1/fill/w_1080,h_1350,al_c,q_90/foto.jpg"

def call(path, post=False, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    data = urllib.parse.urlencode(params)
    req = (urllib.request.Request(API + path, data=data.encode()) if post
           else urllib.request.Request(f"{API}{path}?{data}"))
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Instagram-Fehler {e.code}: {e.read().decode()}")

def bild_url(cfg, p):
    if p.get("karte"):
        return f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/main/{p['karte']}"
    return WIX.format(id=cfg["fotos"][p["foto"]])

def check_image(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        if r.headers.get_content_type() != "image/jpeg":
            sys.exit(f"Kein JPEG: {url}")

def choose(posts, history, today):
    """history: {Text: Datum der letzten Veröffentlichung}"""
    if history and (today - max(history.values())).days < 3:
        return None
    for p in posts:  # zuerst alles, was noch nie erschienen ist
        start = dt.date.fromisoformat(p["ab"])
        expired = p.get("einmalig") and (today - start).days > 5
        if p["text"] not in history and start <= today and not expired:
            return p
    if any(p["text"] not in history and dt.date.fromisoformat(p["ab"]) > today for p in posts):
        return None
    repeat = [p for p in posts if not p.get("einmalig")]  # danach von vorne
    return min(repeat, key=lambda p: history.get(p["text"], dt.date.min), default=None)

def account_id():
    """Instagram-Konto, das mit der Facebook-Seite des Tokens verbunden ist."""
    page = call("/me", fields="name,instagram_business_account,connected_instagram_account")
    for feld in ("instagram_business_account", "connected_instagram_account"):
        if feld in page:
            return page[feld]["id"]
    sys.exit(
        f"Kein Instagram-Konto gefunden. Der Token gehoert zur Seite '{page.get('name', '?')}' "
        f"(ID {page.get('id', '?')}), aber Meta zeigt dort kein verbundenes Instagram-Konto an."
    )

def main():
    with open("posts.json", encoding="utf-8") as f:
        cfg = json.load(f)
    ig = account_id()
    if TEST:
        for p in cfg["posts"]:
            check_image(bild_url(cfg, p))
        print("Alle Fotos sind erreichbar.", call(f"/{ig}", fields="username"))
        return
    media = call(f"/{ig}/media", fields="caption,timestamp", limit=100).get("data", [])
    history = {}
    for m in media:  # neueste zuerst
        day = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(TZ).date()
        history.setdefault(m.get("caption", "").strip(), day)
    post = choose(cfg["posts"], history, dt.datetime.now(TZ).date())
    if post:
        url = bild_url(cfg, post)
        check_image(url)
        box = call(f"/{ig}/media", post=True, image_url=url, caption=post["text"])["id"]
        for _ in range(30):
            if call(f"/{box}", fields="status_code")["status_code"] == "FINISHED":
                break
            time.sleep(10)
        call(f"/{ig}/media_publish", post=True, creation_id=box)
        print("Veröffentlicht:", post["text"][:60])
    else:
        print("Heute ist kein Post fällig.")

if __name__ == "__main__":
    main()
