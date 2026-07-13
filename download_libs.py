"""Download all CDN libraries locally for <500ms cold-cache load."""
import urllib.request
import os
import concurrent.futures

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitoring_system", "static")
os.makedirs(os.path.join(STATIC, "js"), exist_ok=True)
os.makedirs(os.path.join(STATIC, "css"), exist_ok=True)

LIBS = {
    "css/bootstrap.min.css": "https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css",
    "css/uPlot.min.css": "https://cdn.jsdelivr.net/npm/uplot@1.6.32/dist/uPlot.min.css",
    "css/all.min.css": "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css",
    "js/uPlot.min.js": "https://cdn.jsdelivr.net/npm/uplot@1.6.32/dist/uPlot.iife.min.js",
    "js/plotly.min.js": "https://cdn.plot.ly/plotly-2.27.0.min.js",
    "js/socket.io.min.js": "https://cdn.socket.io/4.7.2/socket.io.min.js",
}

def download(name_url):
    name, url = name_url
    path = os.path.join(STATIC, name)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        with open(path, "wb") as f:
            f.write(data)
        return name, len(data), True
    except Exception as e:
        return name, 0, str(e)

print("Downloading libraries in parallel...")
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    results = list(pool.map(download, LIBS.items()))

for name, size, ok in results:
    status = "OK" if ok is True else f"FAIL: {ok}"
    print(f"  {name}: {size} bytes [{status}]")

total = sum(r[1] for r in results if r[2] is True)
print(f"\nTotal: {total} bytes ({total/1024:.1f} KB)")
print("Done.")
