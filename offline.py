import subprocess, time, os, signal
from playwright.sync_api import sync_playwright
def start():
    return subprocess.Popen(["python3","-m","uvicorn","main:app","--port","8000"],cwd="server",stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
subprocess.run("pkill -f 'uvicorn main:app'",shell=True); time.sleep(1)
srv=start(); time.sleep(2)
URL="http://localhost:8000/?room=off"+str(int(time.time())%100000)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"])
    def join(n):
        pg=b.new_context(viewport={"width":1100,"height":700}).new_page(); pg.goto(URL)
        pg.fill("input",n); pg.click("button:has-text('Join')"); pg.wait_for_selector(".status.online"); return pg
    a,c=join("Ann"),join("Cy")
    srv.send_signal(signal.SIGKILL); time.sleep(1)
    a.wait_for_selector(".status.offline",timeout=8000); print("Ann status: offline")
    a.keyboard.press("n"); a.mouse.click(300,300); a.wait_for_selector("textarea"); a.keyboard.type("made offline"); a.mouse.click(900,600)
    print("Ann local notes while offline:", a.locator(".note-text").count())
    srv=start()
    a.wait_for_selector(".status.online",timeout=20000); c.wait_for_selector(".status.online",timeout=20000)
    c.wait_for_timeout(800)
    txt=c.locator(".note-text").all_inner_texts()
    print("Cy sees after reconnect:", txt)
    assert any("made offline" in t for t in txt)
    b.close()
srv.kill(); print("OFFLINE SYNC OK")
