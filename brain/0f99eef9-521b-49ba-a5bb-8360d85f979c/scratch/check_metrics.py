import sqlite3
import json
conn = sqlite3.connect('./data/monitoring.db')
cursor = conn.cursor()
cursor.execute("SELECT name, value, metric_type FROM metrics WHERE metric_type IN ('performance', 'model_performance') ORDER BY timestamp DESC LIMIT 20")
for row in cursor.fetchall():
    print(f"Name: {row[0]}, Value: {row[1]}, Type: {row[2]}")
conn.close()
