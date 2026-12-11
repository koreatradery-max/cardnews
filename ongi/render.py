"""카드 3장(표지·이야기·결말)을 확정 디자인 HTML 에 채워 크롬으로 찍는다 (1080×1350 JPG)."""
import base64, html, io, os
from . import config


def _fill(name, values):
    s = open(os.path.join(config.TEMPLATES, name), encoding="utf-8").read()
    for k, v in values.items():
        s = s.replace("{{" + k + "}}", v)
    assert "{{" not in s, f"{name}: 채우지 못한 칸"
    return s


def _uri(im):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def cards(d, cover_img, story_img):
    esc = html.escape
    longest = max(len(x) for x in d["cover"])
    size = "82" if longest <= 12 else ("76" if longest <= 13 else "70")
    qsize = "72" if len(d["quote"]) <= 26 else "62"
    src = d.get("source", "") + (f" {d['date']}" if d.get("date") else "")
    return [
        _fill("cover.html", {"PHOTO": _uri(cover_img), "SIZE": size, "TITLE": "<br>".join(esc(x) for x in d["cover"])}),
        _fill("story.html", {"PHOTO": _uri(story_img), "STORY": esc(d["story"])}),
        _fill("end.html", {"QUOTE": esc(d["quote"]), "QSIZE": qsize, "ENDING": esc(d["ending"]), "SOURCE": esc(src)}),
    ]


def shoot(pages, paths, chrome=None):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        for page, path in zip(pages, paths):
            pg.set_content(page, wait_until="networkidle")
            pg.evaluate("document.fonts.ready.then(() => true)")
            pg.wait_for_timeout(400)
            pg.screenshot(path=path, type="jpeg", quality=92)
        b.close()
