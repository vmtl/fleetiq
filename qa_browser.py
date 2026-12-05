"""Local-only Chromium smoke checks; no external deployment or private data."""
from pathlib import Path
import os,sys,subprocess,time,json,urllib.request
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent
OUT=Path("/tmp/fleetiq-browser-qa")
URL="http://127.0.0.1:8765"
OUT.mkdir(exist_ok=True)
def wait_server():
    for _ in range(90):
        try:
            with urllib.request.urlopen(URL+"/_stcore/health",timeout=2) as r:
                if r.status==200:return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError("Local Streamlit health endpoint unavailable")

def visible_sidebar(page):
    sidebar=page.get_by_test_id("stSidebar")
    if not sidebar.is_visible() or sidebar.bounding_box() is None or sidebar.bounding_box()["x"]<0:
        control=page.get_by_test_id("stSidebarCollapsedControl")
        if not control.is_visible():
            control=page.get_by_test_id("stExpandSidebarButton")
        control.click(timeout=15000)
    return sidebar

def choose(page,label):
    sidebar=visible_sidebar(page)
    sidebar.get_by_text(label,exact=True).click(timeout=20000)

def check(page,viewport):
    results=[]
    page.set_viewport_size(viewport)
    t=time.perf_counter()
    page.goto(URL,wait_until="domcontentloaded")
    page.get_by_text("Distinct complaint IDs",exact=True).wait_for(timeout=90000)
    results.append({"route":"Executive Overview","seconds":time.perf_counter()-t})
    page.screenshot(path=str(OUT/f"{viewport['width']}-overview.png"),full_page=True)
    for section,marker in [
        ("Data Engineering Explorer","Engineering workstream"),
        ("Fleet Operations","Fleet Workspace — session-only pilot"),
        ("About & Methodology","About FleetIQ"),
    ]:
        t=time.perf_counter()
        choose(page,section)
        page.get_by_text(marker,exact=True).wait_for(timeout=90000)
        results.append({"route":section,"seconds":time.perf_counter()-t})
        assert page.get_by_test_id("stException").count()==0
        page.screenshot(path=str(OUT/f"{viewport['width']}-{section.split()[0].lower()}.png"),full_page=True)
    # Record observed overflow; fail for viewport-wide page overflow, not scrollable tables.
    overflow=page.evaluate("Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
    assert overflow<=4, f"Page overflow: {overflow}px"
    # Tab focus is inspected without claiming a complete accessibility audit.
    page.keyboard.press("Tab")
    focus=page.evaluate("document.activeElement ? document.activeElement.tagName : null")
    assert focus and focus!="BODY"
    return {"viewport":viewport,"routes":results,"document_overflow_px":overflow,"focused_element_after_tab":focus}

def main():
    env={**os.environ,"FLEETIQ_BACKEND":"strict","STREAMLIT_SERVER_HEADLESS":"true"}
    with (OUT/"streamlit.log").open("w") as log:
        proc=subprocess.Popen([sys.executable,"-m","streamlit","run","app.py","--server.port","8765","--server.address","127.0.0.1"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            wait_server()
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                report=[]
                for viewport in ({"width":1440,"height":900},{"width":390,"height":844}):
                    page=browser.new_page(viewport=viewport)
                    report.append(check(page,viewport))
                    page.close()
                browser.close()
            (OUT/"browser-results.json").write_text(json.dumps(report,indent=2))
            print(json.dumps(report,indent=2))
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill()
if __name__=="__main__":main()
