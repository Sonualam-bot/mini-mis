"""Write the three output files from what is stored in the database."""
import csv
import json


def write_outputs(connection, folder):
    write_csv(connection, folder / "matches.csv",
              "SELECT match_id, left_source, left_id, right_source, right_id, match_type, confidence, reason "
              "FROM link ORDER BY match_id, left_source, left_id, right_id")
    write_csv(connection, folder / "exceptions.csv",
              "SELECT source, record_id, exception_type, note FROM exception ORDER BY source, record_id")
    figures = {month: json.loads(values) for month, values in
               connection.execute("SELECT month, figures FROM mis_month ORDER BY month")}
    (folder / "mis_summary.json").write_text(json.dumps(figures, indent=2) + "\n", encoding="utf-8")


def write_csv(connection, path, query):
    rows = connection.execute(query)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow([column[0] for column in rows.description])
        writer.writerows(tuple(row) for row in rows)
