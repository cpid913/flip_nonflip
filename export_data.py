"""Save every table in study.db as a CSV file:   python export_data.py"""
import csv
import sqlite3

conn = sqlite3.connect("study.db")
for table in ["participants", "tasks", "messages", "page_log"]:
    cur = conn.execute(f"SELECT * FROM {table}")
    with open(f"{table}.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([c[0] for c in cur.description])
        writer.writerows(cur)
    print(f"wrote {table}.csv")
