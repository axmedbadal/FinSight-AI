import urllib.request

assets = {
    "Bootstrap CSS": "/static/css/bootstrap.min.css",
    "uPlot JS": "/static/js/uPlot.min.js",
    "uPlot CSS": "/static/css/uPlot.min.css",
    "Socket.IO": "/static/js/socket.io.min.js",
    "Font Awesome": "/static/css/all.min.css",
    "FA Brands": "/static/webfonts/fa-brands-400.woff2",
    "FA Regular": "/static/webfonts/fa-regular-400.woff2",
    "FA Solid": "/static/webfonts/fa-solid-900.woff2",
}

all_ok = True
for name, path in assets.items():
    try:
        r = urllib.request.urlopen("http://localhost:5000" + path, timeout=5)
        size = len(r.read())
        print(f"[{r.status}] {name} ({size} bytes)")
    except Exception as e:
        print(f"[ERR] {name}: {e}")
        all_ok = False

r = urllib.request.urlopen("http://localhost:5000/dashboard", timeout=5)
html = r.read().decode()
checks = [
    ("8 tabs", html.count("data-tab") == 8),
    ("uPlot init", "new uPlot" in html),
    ("Plotly", "Plotly" in html),
    ("WebSocket", "io(" in html),
    ("Web Worker", "Blob" in html and "Worker" in html),
    ("Virtual scrolling", "virtualSlice" in html),
    ("MTF badges", "renderMTFBadges" in html),
    ("SHAP", "shap" in html.lower()),
    ("Signal genealogy", "showGenealogy" in html),
    ("Mobile responsive", "maximum-scale" in html),
    ("Meta-labeler", "renderMetaLabelConf" in html),
    ("Rejected forensics", "rejected" in html.lower()),
    ("Equity chart", "loadEquityChart" in html),
    ("Backtest form", "runBacktest" in html),
    ("Reports tab", "loadReports" in html),
    ("Resource chart", "updateResourceChart" in html),
]
for name, ok in checks:
    status = "OK" if ok else "FAIL"
    print(f"  [{status}] {name}")

print()
print("ALL ASSETS OK" if all_ok else "SOME ASSETS FAILED")
