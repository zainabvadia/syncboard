import sys, time
from playwright.sync_api import sync_playwright

URL = "http://localhost:8000/?room=demo" + str(int(time.time()) % 10000)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    def join(name):
        ctx = b.new_context(viewport={"width": 1280, "height": 760})
        pg = ctx.new_page(); pg.goto(URL)
        pg.fill("input", name); pg.click("button:has-text('Join')")
        pg.wait_for_selector(".status.online")
        return pg
    ann, bo = join("Ann"), join("Bo")
    ann.wait_for_timeout(300)
    # Ann: notes with text, a rect, an ellipse, a pen stroke
    def note(pg, x, y, text, key="n"):
        pg.keyboard.press(key); pg.mouse.click(x, y); pg.wait_for_selector("textarea")
        pg.keyboard.type(text); pg.mouse.click(1100, 700)  # blur
    note(ann, 250, 220, "Ship v1 Friday")
    note(ann, 480, 260, "Merge = per-field LWW")
    note(ann, 330, 430, "Add offline queue tests")
    ann.keyboard.press("r"); ann.mouse.move(700, 200); ann.mouse.down(); ann.mouse.move(900, 330, steps=6); ann.mouse.up()
    ann.keyboard.press("o"); ann.mouse.move(760, 400); ann.mouse.down(); ann.mouse.move(930, 520, steps=6); ann.mouse.up()
    ann.keyboard.press("p"); ann.mouse.move(250, 600); ann.mouse.down()
    for i in range(40): ann.mouse.move(250 + i * 12, 600 + (30 if i % 6 < 3 else -30) * (1 if i % 2 else 1), steps=1)
    ann.mouse.up()
    bo.wait_for_timeout(600)
    n_bo = bo.locator(".note-text").count(); shapes = bo.locator("rect[rx='10'], ellipse, polyline").count()
    print("Bo sees notes:", n_bo, "shapes:", shapes)
    assert n_bo == 3 and shapes >= 3, "sync failed"
    # Bo moves note 1; Ann must see it
    bo.keyboard.press("v")
    box = bo.locator(".note-text").first.bounding_box()
    before = ann.locator(".note-text").first.bounding_box()
    bo.mouse.move(box["x"] + 20, box["y"] + 20); bo.mouse.down(); bo.mouse.move(box["x"] + 20 + 120, box["y"] + 20 + 90, steps=8); bo.mouse.up()
    ann.wait_for_timeout(500)
    after = ann.locator(".note-text").first.bounding_box()
    print("Ann sees note moved by:", round(after["x"] - before["x"]), round(after["y"] - before["y"]))
    assert abs(after["x"] - before["x"] - 120) < 6
    # cursor presence
    bo.mouse.move(600, 560); ann.wait_for_timeout(400)
    ann.mouse.move(500, 150); bo.wait_for_timeout(400)
    print("Cursors on Ann screen:", ann.locator(".cursor").count())
    ann.screenshot(path="docs/board.png")
    # landing screenshot
    ctx = b.new_context(viewport={"width": 1280, "height": 760}); pg = ctx.new_page(); pg.goto(URL + "x"); pg.screenshot(path="docs/landing.png")
    b.close()
print("E2E OK")
