import json
import urllib.request

BASE = "http://localhost:5000"

def api(path):
    try:
        r = urllib.request.urlopen(BASE + path, timeout=8)
        return json.loads(r.read())
    except Exception as e:
        return {"_error": str(e)}

# 1. SIGNALS
print("=== SIGNALS_LAST_HOUR ===")
data = api("/api/monitoring/signals?limit=100")
if "_error" in data:
    print("ERROR:", data["_error"])
else:
    sigs = data.get("data", [])
    print("Count:", len(sigs))
    for s in sigs:
        conf = round((s.get("confidence") or 0) * 100)
        print(f"  {s.get('timestamp','?')} {s.get('symbol','?')} {s.get('type','?')} {conf}%")

# 2. COUNCIL-STATE
print("\n=== ACTIVE_AGENTS ===")
data = api("/api/monitoring/council-state")
if "_error" in data:
    print("ERROR:", data["_error"])
else:
    agents = (data.get("data") or {}).get("agent_signals", [])
    print("Count:", len(agents))
    for a in agents:
        conf = round((a.get("confidence") or 0) * 100)
        print(f"  {a.get('agent_name','?')} {a.get('signal_type','?')} {conf}%")

# 3. ENSEMBLE / META-LABELER
print("\n=== META_LABELER ===")
data = api("/api/models/ensemble/status")
if "_error" in data:
    print("ERROR:", data["_error"])
else:
    print("trained:", data.get("trained"))
    print("confidence_level:", data.get("confidence_level"))
    print("walk_forward_rounds:", data.get("walk_forward_rounds"))

# 4. DATA FRESHNESS — check last market data timestamp
print("\n=== DATA_FRESHNESS ===")
data = api("/api/market/data/SOLUSDT?timeframe=1h")
if "_error" in data:
    print("ERROR:", data["_error"])
else:
    candles = data.get("data", [])
    if candles:
        last = candles[-1]
        print("Last candle x:", last.get("x"))
        print("Candle count:", len(candles))
    else:
        print("No candles returned")
