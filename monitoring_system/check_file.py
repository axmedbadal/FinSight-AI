import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

with open('dashboard.html', 'rb') as f:
    dash_raw = f.read()

# Find the signalTimeWindow line
idx = dash_raw.find(b'_signalTimeWindow')
if idx >= 0:
    print("FOUND _signalTimeWindow at byte", idx)
    print("  context:", dash_raw[max(0,idx-10):idx+60])
else:
    print("MISSING _signalTimeWindow")

# Find the 'since' docstring line
idx2 = dash_raw.find(b'since (int)')
if idx2 >= 0:
    print("FOUND 'since (int)' in dashboard at byte", idx2)

# Check monitoring_api.py
with open('monitoring_api.py', 'rb') as f:
    api_raw = f.read()

idx3 = api_raw.find(b'since (int)')
if idx3 >= 0:
    print("FOUND 'since (int)' in monitoring_api.py at byte", idx3)
else:
    print("MISSING 'since (int)' in monitoring_api.py")

# Search for cutoff calc
idx4 = api_raw.find(b'cutoff = (datetime')
if idx4 >= 0:
    print("FOUND cutoff calc at byte", idx4)
else:
    print("MISSING cutoff calc")

# Search for the old text to see if my edit didn't take
idx5 = api_raw.find(b"where_clause")
if idx5 >= 0:
    print("STILL HAS where_clause (EDIT FAILED) at byte", idx5)
else:
    print("where_clause REMOVED (edit succeeded)")
