import os
import sqlite3
import psycopg2

def fix_sqlite():
    db_path = "data/monitoring.db"
    if not os.path.exists(db_path):
        print(f"SQLite DB {db_path} does not exist. Skipping.")
        return
        
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check if side column exists
        cursor.execute("PRAGMA table_info(paper_positions)")
        columns = [info[1] for info in cursor.fetchall()]
        
        if "side" in columns:
            print("Fixing SQLite: Renaming 'side' to 'position_type' in paper_positions...")
            cursor.execute("ALTER TABLE paper_positions RENAME COLUMN side TO position_type")
            conn.commit()
            print("SQLite fix applied successfully.")
        elif "position_type" not in columns:
            print("Fixing SQLite: Adding 'position_type' to paper_positions...")
            cursor.execute("ALTER TABLE paper_positions ADD COLUMN position_type TEXT")
            conn.commit()
            print("SQLite fix applied successfully.")
        else:
            print("SQLite DB already has 'position_type' column. No fix needed.")
            
        conn.close()
    except Exception as e:
        print(f"Error fixing SQLite: {e}")

def fix_timescale():
    try:
        conn = psycopg2.connect("postgresql://postgres:REDACTED@localhost:5432/finsight")
        conn.autocommit = True
        cursor = conn.cursor()
        
        # Check columns
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='paper_positions'
        """)
        columns = [row[0] for row in cursor.fetchall()]
        
        if "side" in columns:
            print("Fixing TimescaleDB: Renaming 'side' to 'position_type' in paper_positions...")
            cursor.execute("ALTER TABLE paper_positions RENAME COLUMN side TO position_type")
            print("TimescaleDB fix applied successfully.")
        elif "position_type" not in columns:
            print("Fixing TimescaleDB: Adding 'position_type' to paper_positions...")
            cursor.execute("ALTER TABLE paper_positions ADD COLUMN position_type VARCHAR(20)")
            print("TimescaleDB fix applied successfully.")
        else:
            print("TimescaleDB already has 'position_type' column. No fix needed.")
            
        conn.close()
    except Exception as e:
        print(f"Error fixing TimescaleDB: {e} (It may not be running or credentials are wrong)")

if __name__ == "__main__":
    print("Running DB Fixes...")
    fix_sqlite()
    fix_timescale()
    print("DB Fixes Complete.")
