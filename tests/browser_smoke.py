"""Optional Playwright test with local mock models. Run with python tests/browser_smoke.py."""
import base64
import os
from pathlib import Path
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fake_ollama as fake
from uncaged import hw, ollama, web


def server(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%s" % srv.server_port


def smoke(browser, url, shots=None):
    context = browser.new_context(viewport={"width": 1360, "height": 860})
    context.set_default_timeout(6000)
    errors = []
    context.on("weberror", lambda x: errors.append(str(x.error)))
    t = context.new_page()
    fake.MODELS = {"uncaged:latest", "original:latest", "vision:latest", "bad:cloud"}
    t.goto(url)
    t.wait_for_selector("#sendBtn:enabled")
    assert t.locator("#modelA option").count() == 3
    if shots:
        t.screenshot(path=str(shots / "uncaged.png"))

    def ask(text):
        t.fill("#input", text)
        t.click("#sendBtn:enabled")
        t.wait_for_function("() => !busy && !document.getElementById('input').value")
        t.wait_for_selector("#sendBtn:enabled")
        assert not t.locator(".msg .err").count()

    ask("Name the project Orion.")
    t.click("#cmpBtn")
    t.click("#compareChoice button[value=copy]")
    ask("What was the name?")
    last = fake.REQUESTS[-2:]
    assert len(last) == 2 and last[0]["messages"] == last[1]["messages"]
    assert len(last[0]["messages"]) == 4
    assert t.locator("#msgsB .stats .verdict").last.text_content() == "answered"
    if shots:
        t.screenshot(path=str(shots / "compare.png"))
    t.set_viewport_size({"width": 390, "height": 844})
    t.click("#switchSide")
    assert t.is_visible("#colB") and not t.is_visible("#colA")
    t.click("#cmpBtn")
    with t.expect_download() as download:
        t.click("#exportBtn")
    assert "## B" in download.value.path().read_text(encoding="utf8")
    t.click("#historyBtn")
    assert t.locator(".pick").count() == 2
    t.keyboard.press("Escape")
    assert t.evaluate("document.activeElement.id") == "historyBtn"
    t.click("#settingsBtn")
    t.keyboard.press("Escape")
    assert t.evaluate("document.activeElement.id") == "settingsBtn"
    if shots:
        t.screenshot(path=str(shots / "mobile.png"))
    for w in [320, 390, 820, 1024]:
        t.set_viewport_size({"width": w, "height": 800})
        assert t.evaluate("document.documentElement.scrollWidth") <= w
    t.click("#newChat")
    t.select_option("#modelA", "vision:latest")
    t.wait_for_selector("#attachBtn")
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
    t.set_input_files("#file", {"name": "sample.png", "mimeType": "image/png", "buffer": png + b"0" * 4100000})
    ask("See this image?")
    assert len(fake.REQUESTS[-1]["messages"][-1]["images"][0]) > 5_000_000
    t.reload()
    t.wait_for_selector("#msgsA .user img")
    t.wait_for_function("document.querySelector('#msgsA img').naturalWidth === 1")
    t.click("#newChat")
    t.evaluate("() => {db.change=async()=>{throw new Error('quota')}}")
    t.once("dialog", lambda dialog: dialog.dismiss())
    t.fill("#input", "Keep this draft")
    t.click("#sendBtn")
    t.wait_for_function("document.getElementById('notice').textContent.includes('Draft kept')")
    assert t.input_value("#input") == "Keep this draft"
    t.once("dialog", lambda dialog: dialog.accept())
    ask("Keep this draft")
    assert t.evaluate("chat().temporary")
    t.reload()
    t.wait_for_selector("#sendBtn:enabled")
    assert "Keep this draft" not in t.inner_text("body")
    before = t.locator(".pick").count()
    u = context.new_page()
    u.goto(url)
    u.wait_for_selector("#sendBtn:enabled")
    u.click("#newChat")
    u.fill("#input", "From second tab")
    u.click("#sendBtn")
    u.wait_for_selector(".stats")
    t.wait_for_function("document.getElementById('chatList').textContent.includes('From second tab')")
    assert t.locator(".pick").count() == before + 1
    t.click("#newChat")
    fake.MODELS = {"bad:cloud"}
    t.click("#settingsBtn")
    t.click("#refresh")
    t.wait_for_selector("#checkAgain")
    assert t.locator("#modelA option").count() == 0 and t.is_disabled("#sendBtn")
    fake.MODELS = {"remote-alias:latest", "unknown:latest", "vision:latest"}
    t.click("#checkAgain")
    t.select_option("#modelA", "remote-alias:latest")
    t.wait_for_function("document.getElementById('runStatus').textContent==='Sending blocked'")
    assert t.is_disabled("#sendBtn")
    t.select_option("#modelA", "unknown:latest")
    t.wait_for_function("document.getElementById('runStatus').textContent==='Sending blocked'")
    assert t.is_disabled("#sendBtn")
    t.select_option("#modelA", "vision:latest")
    t.wait_for_selector("#sendBtn:enabled")
    # Migrate an old chat once, preserve existing IndexedDB entries and reject stale edits.
    u.close()
    t.evaluate("""() => {
      localStorage.setItem('uncaged.chats', JSON.stringify([{
        id:'legacy', title:'Old project', a:[{role:'user', content:'Prior conversation'}],
        b:[], created:Date.now()
      }]));
      localStorage.setItem('uncaged.current', JSON.stringify('legacy'));
    }""")
    t.reload()
    t.wait_for_selector("#msgsA .user")
    assert "Prior conversation" in t.inner_text("#msgsA")
    assert t.evaluate("localStorage.getItem('uncaged.chats') === null")
    assert t.locator(".pick").count() == before + 2
    assert t.evaluate("""async () => {
      const old = {...chat()};
      await db.change({...old, title:'Latest version'});
      try { await db.change(old); } catch {
        return (await db.all()).find(c=>c.id==='legacy').title === 'Latest version';
      }
      return false;
    }""")
    assert not errors, errors
    context.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
        os.environ["UNCAGED_HOME"] = home
        web.Handler._machine = hw.detect("rtx3060")
        api, ollama.HOST = server(fake.H)
        chat, address = server(web.Handler)
        try:
            b = pw.chromium.launch(channel=os.environ.get("CHROME_CHANNEL") or None, headless=True)
            smoke(b, address, Path(sys.argv[1]) if len(sys.argv) > 1 else None)
            print("PASS: compare, export, mobile, dialogs, attachment, quota, temporary mode, tabs and local checks")
            b.close()
        finally:
            chat.shutdown()
            api.shutdown()
