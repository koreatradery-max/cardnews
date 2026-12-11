"""마음 자막 자동화 실행기.

python run_maeum.py generate        문구·장면·벽 색을 고르고 카드 2장(JPG)을 만든다 → out_maeum/
python run_maeum.py publish         텔레그램으로 시안을 알린 뒤 인스타그램(+스레드)에 캐러셀로 바로 올린다
python run_maeum.py threads         스레드 연결 점검 + 토큰 연장, 결과를 텔레그램으로 알림
python run_maeum.py prune DIR HOURS 보관 폴더에서 HOURS 시간보다 오래된 이미지를 지운다
"""
import json, os, random, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

from maeum import config, publish, quotes, render, scene, songs

KST = timezone(timedelta(hours=9))
PENDING = os.path.join(config.OUT_DIR, "pending.json")


def load_history():
    try:
        return json.load(open(config.HISTORY, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_history(items):
    cut = (datetime.now(KST) - timedelta(days=config.REPEAT_DAYS)).isoformat()
    items = [h for h in items if h.get("at", "") >= cut]
    os.makedirs(os.path.dirname(config.HISTORY), exist_ok=True)
    json.dump(items, open(config.HISTORY, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def slot_name(hour):
    return "아침" if hour < 11 else ("점심" if hour < 16 else "저녁")


def generate(chrome=None, count=1):
    """count 편을 한 번에 만든다. 결과는 pending.json 에 목록으로 저장."""
    now = datetime.now(KST)
    history = load_history()
    last = history[-1] if history else {}
    if last.get("at") and os.environ.get("MAEUM_FORCE") != "1":
        gap = now - datetime.fromisoformat(last["at"])
        if gap < timedelta(hours=config.MIN_GAP_HOURS):
            print(f"직전 게시 후 {gap} 밖에 안 지나 건너뜁니다.")
            return False
    rnd = random.Random(now.timestamp())
    os.makedirs(config.OUT_DIR, exist_ok=True)
    seen, items, prev_mode = list(history), [], last.get("mode")
    for i in range(max(1, min(int(count), 5))):
        mode = rnd.choice([m for m in config.WALLS if m != prev_mode])
        item = quotes.pick(seen, rnd, slot_name(now.hour))
        sid = now.strftime("%Y%m%d-%H%M") + "abcde"[i]
        item.update(mode=mode, date=now.strftime("%Y.%m.%d"), slot=slot_name(now.hour),
                    song=songs.pick(slot_name(now.hour), seen, rnd), id=sid, at=(now + timedelta(seconds=i)).isoformat(timespec="seconds"))
        svg = scene.make(mode, rnd.randrange(1 << 30))
        files = [f"{sid}-1.jpg", f"{sid}-2.jpg"]
        render.shoot(render.cards(item, svg), [os.path.join(config.OUT_DIR, f) for f in files], chrome=chrome)
        item["files"] = files
        items.append(item)
        seen.append(item)
        prev_mode = mode
        print("만듦:", item.get("kind"), "|", item["title"], "|", " / ".join(item["lines"]), "|", config.WALLS[mode][0], "|", item["source"])
    json.dump(items, open(PENDING, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return True


def caption(item):
    body = "\n".join(item.get("lines") or [item["line1"], item["line2"]])
    if item.get("attr"):
        body += f"\n— {item['attr']}"
    return f"{body}\n\n{item['caption']}\n\n〈{item['title']}〉 · 매일 당신에게 대사 하나 @{config.HANDLE}\n\n{config.HASHTAGS}"


def threads_text(item):
    """스레드는 500자 제한·태그 1개라 짧게: 문구 + 출처 + 캡션 + 태그."""
    body = "\n".join(item.get("lines") or [item["line1"], item["line2"]])
    if item.get("attr"):
        body += f"\n— {item['attr']}"
    tail = f"\n\n〈{item['title']}〉 · 오늘 당신에게 걸어두는 한 장면\n{config.THREADS_TAG}"
    mid = f"\n\n{item['caption']}" if item.get("caption") else ""
    text = body + mid + tail
    if len(text) > 490:
        text = body + tail
    return text[:490]


def wait_public(urls, limit=120):
    """raw.githubusercontent 에 올라간 사진이 실제로 열릴 때까지 기다린다 (인스타그램이 가져갈 수 있게)."""
    end = time.time() + limit
    for u in urls:
        while True:
            try:
                with urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=20) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            if time.time() > end:
                raise RuntimeError("사진 주소가 아직 열리지 않습니다: " + u)
            time.sleep(5)


def do_publish():
    if not os.path.exists(PENDING):
        print("올릴 세트가 없습니다.")
        return
    items = json.load(open(PENDING, encoding="utf-8"))
    if isinstance(items, dict):
        items = [items]
    history, failed = load_history(), 0
    for n, item in enumerate(items):
        if n:
            time.sleep(20)          # 연속 게시 간격
        urls = [config.MEDIA_BASE + f for f in item["files"]]
        try:
            wait_public(urls)
            publish.tg_preview(item, urls)
            mid, link = publish.post_carousel(urls, caption(item))
            item.update(status="posted", media_id=mid, link=link)
            done = f"✅ 마음 갤러리 게시 완료 〈{item['title']}〉\n인스타그램: {link}"
            if config.THREADS_TOKEN:              # 스레드는 실패해도 인스타그램 게시는 그대로 둔다
                try:
                    tid, tlink = publish.post_threads(urls, threads_text(item))
                    item.update(threads_id=tid, threads_link=tlink)
                    done += f"\n스레드: {tlink}"
                except Exception as e:
                    item.update(threads_error=str(e)[:300])
                    hint = "\n스레드 토큰이 만료됐다면 MAEUM_THREADS_ACCESS_TOKEN 을 새로 넣어 주세요." if "190" in str(e) else ""
                    done += f"\n⚠️ 스레드 게시 실패: {e}{hint}"
                    print("스레드 실패:", e)
            publish.tg_text(done)
        except Exception as e:
            failed += 1
            item.update(status="failed", error=str(e)[:300])
            hint = "\n인스타그램 토큰이 만료됐어요. MAEUM_IG_ACCESS_TOKEN 을 새로 넣어 주세요." if "code 190" in str(e) else ""
            try:
                publish.tg_text(f"⚠️ 마음 갤러리 업로드 실패 〈{item['title']}〉\n{e}{hint}")
            except Exception as e2:
                print("텔레그램 알림 실패:", e2)
            print("업로드 실패:", e)
        history.append({k: item.get(k) for k in ("id", "at", "kind", "title", "line1", "line2", "attr", "mode", "song", "source", "status", "link", "threads_link", "threads_error")})
        save_history(history)
    if failed:
        sys.exit(1)


def prune(folder, hours):
    cut = datetime.now(KST) - timedelta(hours=float(hours))
    for f in os.listdir(folder):
        try:
            t = datetime.strptime(f[:13], "%Y%m%d-%H%M").replace(tzinfo=KST)
        except ValueError:
            continue
        if t < cut:
            os.remove(os.path.join(folder, f))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "generate":
        ok = generate(chrome=os.environ.get("MAEUM_CHROME") or None, count=os.environ.get("MAEUM_COUNT") or 1)
        if os.environ.get("GITHUB_OUTPUT"):
            open(os.environ["GITHUB_OUTPUT"], "a").write(f"made={'1' if ok else '0'}\n")
    elif cmd == "publish":
        do_publish()
    elif cmd == "threads":
        try:
            name, note = publish.threads_check()
            msg = f"🧵 마음 갤러리 스레드 연결 정상: @{name}\n{note}"
        except Exception as e:
            msg = f"⚠️ 마음 갤러리 스레드 점검 실패: {e}"
        print(msg)
        publish.tg_text(msg)
        if msg.startswith("⚠️"):
            sys.exit(1)
    elif cmd == "prune":
        prune(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
