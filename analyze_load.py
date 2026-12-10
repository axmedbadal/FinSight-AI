"""Analyze what loads on the dashboard to identify bottlenecks."""
import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

proc = subprocess.Popen(
    [sys.executable, "-c",
     "import sys; sys.path.insert(0,'.'); from monitoring_system.monitoring_api import start_dashboard_only; start_dashboard_only()"],
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    cwd=os.path.dirname(os.path.abspath(__file__))
)

for i in range(30):
    time.sleep(1)
    try:
        urllib.request.urlopen("http://localhost:5000/dashboard", timeout=2)
        print(f"Server ready after {i+1}s")
        break
    except Exception:
        if i == 29:
            print("Server failed to start")
            proc.kill()
            sys.exit(1)

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})

    requests_log = []
    def on_request(req):
        requests_log.append({"url": req.url, "type": req.resource_type})
    page.on("request", on_request)

    responses_log = []
    def on_response(resp):
        responses_log.append({"url": resp.url, "status": resp.status, "size": len(resp.body()) if resp.ok else 0})
    page.on("response", on_response)

    t0 = time.time()
    page.goto("http://localhost:5000/dashboard", wait_until="domcontentloaded", timeout=30000)
    load_time = time.time() - t0
    time.sleep(2)

    print(f"\nLoad time (DOM content loaded): {load_time*1000:.0f}ms")
    print(f"Requests: {len(requests_log)}")

    total_size = 0
    for r in responses_log:
        size_kb = r["size"] / 1024
        total_size += r["size"]
        print(f"  {r['status']} {size_kb:8.1f}KB  {r['url']}")
    print(f"\nTotal transfer: {total_size/1024:.1f}KB")

    browser.close()

proc.kill()
proc.wait()
