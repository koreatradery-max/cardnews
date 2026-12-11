"""텔레그램 미리보기 → 인스타그램 캐러셀(2장) 자동 게시 → 스레드 동시 게시 → 완료 알림."""
import json, time, urllib.error, urllib.parse, urllib.request
from . import config


def _req(url, data=None, timeout=60):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"user-agent": "maeum-bot/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {"error": {"message": f"HTTP {e.code}"}}


# ---------- 텔레그램 ----------
def tg_text(text):
    if config.TG_TOKEN and config.TG_CHAT:
        return _req(f"https://api.telegram.org/bot{config.TG_TOKEN}/sendMessage",
                    {"chat_id": config.TG_CHAT, "text": text[:4000], "disable_web_page_preview": "true"})
    from cardnews import telegram           # 봇 토큰이 없으면 기존 Worker(tg-login)로 관리자에게 보낸다
    return telegram.send_text(text)


def tg_preview(item, urls):
    lines = "\n".join(item.get("lines") or [item["line1"], item["line2"]])
    attr = f"\n— {item['attr']}" if item.get("attr") else ""
    head = f"🎬 마음 갤러리 시안 · {item['date']} {item['slot']} · {item.get('kind', '')}\n〈{item['title']}〉 · 벽 {config.WALLS[item['mode']][0]}\n\n" \
           f"{lines}{attr}\n\n"
    if item.get("song"):
        from . import songs
        head += f"🎵 추천 노래: {item['song']}\n{songs.link(item['song'])}\n\n"
    head += "곧 인스타그램에 자동으로 올라갑니다."
    if config.TG_TOKEN and config.TG_CHAT:
        media = [{"type": "photo", "media": u} for u in urls]
        media[0]["caption"] = head
        r = _req(f"https://api.telegram.org/bot{config.TG_TOKEN}/sendMediaGroup",
                 {"chat_id": config.TG_CHAT, "media": json.dumps(media)})
        if r.get("ok"):
            return r
    # 봇 토큰이 없거나 앨범 전송 실패: 링크로 보낸다 (텔레그램이 미리보기로 사진을 보여 줌)
    return tg_text(head + "\n\n1장: " + urls[0] + "\n2장: " + urls[1])


# ---------- 인스타그램 ----------
def ig(path, data=None):
    r = _ig(path, data)
    msg = str(r.get("error", {}).get("message", "")) if isinstance(r, dict) else ""
    if "Cannot parse access token" in msg:          # 토큰 종류와 주소가 안 맞으면 다른 주소로 한 번 더
        config.IG_HOST = "graph.facebook.com/v21.0" if config.IG_HOST.startswith("graph.instagram") else "graph.instagram.com"
        print("토큰 종류에 맞춰 주소 변경 →", config.IG_HOST)
        r = _ig(path, data)
    return r


def _ig(path, data=None):
    q = dict(data or {}, access_token=config.IG_TOKEN)
    if data is None:
        return _req(f"https://{config.IG_HOST}/{path}{'&' if '?' in path else '?'}" + urllib.parse.urlencode(q))
    return _req(f"https://{config.IG_HOST}/{path}", q)


def _wait(cid, tries=20):
    for _ in range(tries):
        st = ig(f"{cid}?fields=status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"컨테이너 {cid} 상태 {st}")
        time.sleep(6)
    raise RuntimeError(f"컨테이너 {cid} 준비 시간 초과")


def _check(r, what):
    if "id" not in r:
        e = r.get("error", {})
        raise RuntimeError(f"{what} 실패: {e.get('message', r)} (code {e.get('code', '?')})")
    return r["id"]


def post_carousel(urls, caption):
    if not (config.IG_USER_ID and config.IG_TOKEN):
        raise RuntimeError("MAEUM_IG_USER_ID / MAEUM_IG_ACCESS_TOKEN 이 아직 등록되지 않았습니다.")
    kids = []
    for u in urls:
        cid = _check(ig(f"{config.IG_USER_ID}/media", {"image_url": u, "is_carousel_item": "true"}), "사진 등록")
        _wait(cid)
        kids.append(cid)
    box = _check(ig(f"{config.IG_USER_ID}/media", {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": caption}),
                 "캐러셀 만들기")
    _wait(box)
    mid = _check(ig(f"{config.IG_USER_ID}/media_publish", {"creation_id": box}), "게시")
    link = ig(f"{mid}?fields=permalink").get("permalink", "")
    return mid, link


# ---------- 스레드 ----------
def th(path, data=None):
    q = dict(data or {}, access_token=config.THREADS_TOKEN)
    if data is None:
        return _req(f"https://{config.THREADS_HOST}/{path}{'&' if '?' in path else '?'}" + urllib.parse.urlencode(q))
    return _req(f"https://{config.THREADS_HOST}/{path}", q)


def _th_wait(cid, tries=20):
    for _ in range(tries):
        r = th(f"{cid}?fields=status,error_message")
        st = r.get("status")
        if st in ("FINISHED", "PUBLISHED"):
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"스레드 컨테이너 {cid} 상태 {st} {r.get('error_message', '')}")
        time.sleep(5)
    raise RuntimeError(f"스레드 컨테이너 {cid} 준비 시간 초과")


def post_threads(urls, text):
    """같은 사진 2장을 스레드 캐러셀로 올린다. 반환 (media_id, permalink). 토큰이 없으면 None."""
    if not config.THREADS_TOKEN:
        return None
    user = config.THREADS_USER_ID
    kids = []
    for u in urls:
        cid = _check(th(f"{user}/threads", {"media_type": "IMAGE", "image_url": u, "is_carousel_item": "true"}), "스레드 사진 등록")
        kids.append(cid)
    for cid in kids:
        _th_wait(cid)
    box = _check(th(f"{user}/threads", {"media_type": "CAROUSEL", "children": ",".join(kids), "text": text[:500]}),
                 "스레드 캐러셀 만들기")
    _th_wait(box)
    mid = None
    for _ in range(4):
        r = th(f"{user}/threads_publish", {"creation_id": box})
        if "id" in r:
            mid = r["id"]
            break
        time.sleep(8)
    if not mid:
        _check(r, "스레드 게시")
    link = th(f"{mid}?fields=permalink").get("permalink", "")
    return mid, link


def threads_check():
    """연결 점검 + 토큰 연장 시도. 반환 (username, 안내문)."""
    if not config.THREADS_TOKEN:
        raise RuntimeError("MAEUM_THREADS_ACCESS_TOKEN 이 등록되지 않았습니다.")
    me = th(f"{config.THREADS_USER_ID}?fields=id,username")
    if "username" not in me:
        e = me.get("error", {})
        raise RuntimeError(f"스레드 연결 실패: {e.get('message', me)} (code {e.get('code', '?')})")
    r = _req(f"https://graph.threads.net/refresh_access_token?grant_type=th_refresh_token&access_token="
             + urllib.parse.quote(config.THREADS_TOKEN))
    if r.get("access_token"):
        days = int(r.get("expires_in", 0)) // 86400
        note = f"토큰 연장됨 (약 {days}일 유효)"
        if r["access_token"] != config.THREADS_TOKEN:
            note += " — 새 토큰이 발급됐어요. Meta 앱에서 토큰을 다시 생성해 MAEUM_THREADS_ACCESS_TOKEN 을 바꿔 두면 안전합니다."
    else:
        note = "토큰 연장 안 됨: " + str(r.get("error", {}).get("message", r))
    return me["username"], note
