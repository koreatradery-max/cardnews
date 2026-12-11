"""카드 2장(1장 메인 액자 + 2장 팔로우)을 확정 디자인 그대로 HTML 로 채우고, 크롬으로 찍어 JPG 로 저장한다."""
import base64, html, os
from . import config


def fill(name, values):
    s = open(os.path.join(config.TEMPLATES, name), encoding="utf-8").read()
    for k, v in values.items():
        s = s.replace("{{" + k + "}}", v)
    assert "{{" not in s, f"{name}: 채우지 못한 칸이 있습니다"
    return s


def avatar():
    raw = open(os.path.join(config.ROOT, "maeum", "assets", "profile.jpg"), "rb").read()
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode()


def cards(item, scene_svg):
    esc = html.escape
    lines = item.get("lines") or [item["line1"], item["line2"]]
    longest = max(len(x) for x in lines)
    qsize = "58" if len(lines) >= 3 else ("64" if longest <= 14 else "60")   # 자막 글씨: 기본 64px, 긴 줄 60px, 3줄 58px
    one = fill("card1.html", {
        "SCENE": scene_svg,
        "WALL": config.WALLS[item["mode"]][1],
        "QUOTE": "<br>".join(esc(x) for x in lines),
        "ATTR": ("— " + esc(item["attr"])) if item.get("attr") else "",
        "TITLE": esc(item["title"]),
        "DATE": item["date"],
        "QSIZE": qsize,
    })
    two = fill("card2.html", {"SCENE": scene_svg, "HANDLE": esc(config.HANDLE), "AVATAR": avatar()})
    return one, two


def shoot(pages, paths, chrome=None):
    """pages: HTML 문자열 목록 → paths: 저장할 jpg 경로 목록 (1080×1350)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        for page, path in zip(pages, paths):
            pg.set_content(page, wait_until="networkidle")
            pg.evaluate("document.fonts.ready.then(() => true)")
            pg.wait_for_timeout(400)
            pg.screenshot(path=path, type="jpeg", quality=93)
        b.close()
