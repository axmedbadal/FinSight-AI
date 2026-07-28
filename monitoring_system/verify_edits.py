import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# Check dashboard.html for key edit markers
with open('dashboard.html', 'rb') as f:
    dash = f.read()

checks = [
    (b'_signalTimeWindow', '_signalTimeWindow'),
    (b'_lastSignalTs', '_lastSignalTs'),
    (b'signalAgeStr', 'signalAgeStr'),
    (b'setSignalWindow', 'setSignalWindow'),
    (b'tw-btn', 'tw-btn'),
    (b'_showAllSignals', '_showAllSignals'),
]

for needle, label in checks:
    found = needle in dash
    print("  {}: {}".format(label, "FOUND" if found else "MISSING"))

print("dashboard.html size:", len(dash))

# Check monitoring_api.py
with open('monitoring_api.py', 'rb') as f:
    api = f.read()

checks2 = [
    (b'since (int)', 'since param'),
    (b'cutoff = (datetime.now() - timedelta(seconds=since)).isoformat()', 'cutoff calc'),
]

for needle, label in checks2:
    found = needle in api
    print("  {}: {}".format(label, "FOUND" if found else "MISSING"))

print("monitoring_api.py size:", len(api))

# Now check what git thinks
import subprocess

r = subprocess.run(['git', 'diff', '--stat'], capture_output=True, text=True)
print("\ngit diff --stat:\n" + (r.stdout or "(empty)"))
