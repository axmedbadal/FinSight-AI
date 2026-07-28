"""Run warm-cache benchmark — second load with browser cache."""
import json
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
            print("Server failed"); proc.kill(); sys.exit(1)

from playwright.sync_api import sync_playwright

results = {}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1920, "height": 1080})
    page = context.new_page()

    # First load — cold cache
    t0 = time.time()
    page.goto("http://localhost:5000/dashboard", wait_until="domcontentloaded", timeout=30000)
    cold_load = time.time() - t0
    time.sleep(2)

    # Second load — warm cache (static files cached by browser)
    t0 = time.time()
    page.goto("http://localhost:5000/dashboard", wait_until="domcontentloaded", timeout=30000)
    warm_load = time.time() - t0
    time.sleep(1)

    # Third load — warm cache (confirm stability)
    t0 = time.time()
    page.goto("http://localhost:5000/dashboard", wait_until="domcontentloaded", timeout=30000)
    warm_load_2 = time.time() - t0

    # Get perf metrics
    perf = page.evaluate("""() => {
        const nav = performance.getEntriesByType('navigation')[0];
        const entries = performance.getEntriesByType('resource');
        const cached = entries.filter(e => e.transferSize === 0).length;
        const totalTransfer = entries.reduce((s, e) => s + (e.transferSize || 0), 0);
        return {
            domContentLoaded: nav ? nav.domContentLoadedEventEnd : 0,
            domInteractive: nav ? nav.domInteractive : 0,
            requestCount: entries.length,
            cachedCount: cached,
            totalTransferKB: totalTransfer / 1024,
            jsHeapUsedMB: performance.memory ? performance.memory.usedJSHeapSize / 1048576 : null,
        };
    }""")

    # Verify all features
    has_uplot = page.evaluate("typeof uPlot !== 'undefined'")
    has_socketio = page.evaluate("typeof io !== 'undefined'")
    socket_connected = page.evaluate("""() => {
        const ind = document.getElementById('socket-indicator');
        return ind ? ind.classList.contains('connected') : false;
    }""")
    tab_count = page.evaluate("document.querySelectorAll('.nav-tab-btn').length")
    pill_count = page.evaluate("document.querySelectorAll('.watchlist-pill').length")
    tf_count = page.evaluate("document.querySelectorAll('.tf-btn').length")
    has_skip = page.evaluate("!!document.querySelector('.skip-link')")
    aria_count = page.evaluate("document.querySelectorAll('[aria-label],[aria-selected],[role]').length")
    mobile_ok = True
    page.set_viewport_size({"width": 375, "height": 812})
    time.sleep(0.5)
    mobile_ok = page.evaluate("document.querySelector('.dashboard-header').offsetHeight > 0")

    results = {
        "cold_cache_load_ms": round(cold_load * 1000),
        "warm_cache_load_ms": round(warm_load * 1000),
        "warm_cache_load_2_ms": round(warm_load_2 * 1000),
        "dom_content_loaded_ms": round(perf.get("domContentLoaded", 0)),
        "dom_interactive_ms": round(perf.get("domInteractive", 0)),
        "request_count": perf.get("requestCount", 0),
        "cached_count": perf.get("cachedCount", 0),
        "total_transfer_kb": round(perf.get("totalTransferKB", 0), 1),
        "js_heap_used_mb": round(perf.get("jsHeapUsedMB"), 1) if perf.get("jsHeapUsedMB") else None,
        "uplot_loaded": has_uplot,
        "socketio_loaded": has_socketio,
        "socket_connected": socket_connected,
        "tab_count": tab_count,
        "watchlist_pill_count": pill_count,
        "timeframe_button_count": tf_count,
        "has_skip_link": has_skip,
        "aria_attribute_count": aria_count,
        "mobile_renders_ok": mobile_ok,
    }
    browser.close()

proc.kill()
proc.wait()

print("\n" + "=" * 60)
print("BROWSER BENCHMARK RESULTS — COLD + WARM CACHE")
print("=" * 60)
for k, v in results.items():
    print(f"  {k}: {v}")
print("=" * 60)

with open("dashboard_benchmark_results.json", "w") as f:
    json.dump(results, f, indent=2)
print("\nSaved to dashboard_benchmark_results.json")
