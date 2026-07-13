import json
import sys

try:
    filename = sys.argv[1] if len(sys.argv) > 1 else 'pylint_output.json'
    with open(filename, 'r') as f:
        data = json.load(f)
    
    errors = [d for d in data if d['type'] in ('error', 'fatal')]
    print(f"Total issues: {len(data)}")
    print(f"Errors/Fatals: {len(errors)}")
    
    # Group by symbol
    from collections import Counter
    c = Counter(d['symbol'] for d in errors)
    print("\nTop Errors:")
    for symbol, count in c.most_common(10):
        print(f"{symbol}: {count}")
        
    # Print first 5 errors
    print("\nFirst 5 Errors:")
    for e in errors[:5]:
        print(f"{e['path']}:{e['line']}: {e['symbol']} - {e['message']}")
        
except Exception as e:
    print(f"Error analyzing pylint output: {e}")
