"""
Bincom Basic Programming Test - Flask app (Python 3)

Run:
    pip install flask
    python app.py
Then open http://127.0.0.1:5000

On first run the app builds a small SQLite database (bincom.db) from
bincom_test.sql, so there is nothing to install or configure.
(To use MySQL instead, only get_db() and init_db() below need to change.)
"""
import os
import re
import sqlite3
from datetime import datetime

try:
    import flask
except ModuleNotFoundError as exc:
    raise RuntimeError(
        "Flask is not installed. Install it with: {} -m pip install flask".format(
            os.sys.executable
        )
    ) from exc

Flask = flask.Flask
flash = flask.flash
g = flask.g
jsonify = flask.jsonify
redirect = flask.redirect
render_template = flask.render_template
request = flask.request
url_for = flask.url_for

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "bincom.db")
SQL_DUMP = os.path.join(BASE_DIR, "bincom_test.sql")

app = Flask(__name__)
app.secret_key = "change-me"  # needed for flash messages

# The parties as they are stored in announced_pu_results (char(4) column,
# so LABOUR is stored as LABO, matching the existing data).
PARTIES = ["PDP", "DPP", "ACN", "PPA", "CDC", "JP", "ANPP", "LABO", "CPP"]


# --------------------------------------------------------------------------
# Database helpers
# --------------------------------------------------------------------------
def init_db():
    """Build bincom.db from the MySQL dump (runs only if the file is missing)."""
    if os.path.exists(DB_FILE):
        return
    with open(SQL_DUMP, encoding="latin-1") as f:
        dump = f.read()

    con = sqlite3.connect(DB_FILE)
    # 1. Create each table: MySQL column definitions -> simple SQLite ones
    for name, body in re.findall(r"CREATE TABLE IF NOT EXISTS `(\w+)` \((.*?)\) ENGINE", dump, re.S):
        pk = re.search(r"PRIMARY KEY \(`(\w+)`\)", body)
        pk = pk.group(1) if pk else None
        columns = []
        for line in body.split("\n"):
            m = re.match(r"\s*`(\w+)` (\w+)", line)
            if not m:
                continue
            col, mysql_type = m.groups()
            if col == pk and mysql_type == "int":
                columns.append(f'"{col}" INTEGER PRIMARY KEY')  # auto-numbering
            else:
                columns.append(f'"{col}"')
        con.execute(f'CREATE TABLE "{name}" ({", ".join(columns)})')
    # 2. Load the data
    for insert in re.findall(r"INSERT INTO .*?;\n", dump, re.S):
        con.execute(insert)
    con.commit()
    con.close()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_FILE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=()):
    return [dict(r) for r in get_db().execute(sql, args).fetchall()]


# --------------------------------------------------------------------------
# JSON endpoints used by the chained drop-downs
# --------------------------------------------------------------------------
@app.route("/api/wards/<int:lga_id>")
def api_wards(lga_id):
    return jsonify(query(
        "SELECT uniqueid AS id, ward_name AS name FROM ward WHERE lga_id = ? ORDER BY ward_name",
        (lga_id,)))


@app.route("/api/polling_units/<int:ward_uid>")
def api_polling_units(ward_uid):
    rows = query(
        """SELECT p.uniqueid AS id,
                  COALESCE(NULLIF(TRIM(p.polling_unit_name), ''), 'Polling unit ' || p.polling_unit_id) AS name,
                  p.polling_unit_number AS number,
                  (SELECT COUNT(*) FROM announced_pu_results r
                    WHERE CAST(r.polling_unit_uniqueid AS INTEGER) = p.uniqueid) AS n_results
           FROM polling_unit p WHERE p.uniquewardid = ? ORDER BY p.polling_unit_id""",
        (ward_uid,))
    for r in rows:
        label = r["name"] + (f" ({r['number']})" if r["number"] else "")
        r["name"] = label if r["n_results"] else label + " - no results yet"
    return jsonify(rows)


@app.route("/api/results/<int:pu_id>")
def api_results(pu_id):
    info = query(
        """SELECT p.polling_unit_name AS name, p.polling_unit_number AS number,
                  w.ward_name, l.lga_name
           FROM polling_unit p
           LEFT JOIN ward w ON w.uniqueid = p.uniquewardid
           LEFT JOIN lga  l ON l.lga_id  = p.lga_id
           WHERE p.uniqueid = ?""", (pu_id,))
    if not info:
        return jsonify({"error": "Polling unit not found"}), 404
    scores = query(
        """SELECT party_abbreviation AS party, party_score AS score
           FROM announced_pu_results
           WHERE CAST(polling_unit_uniqueid AS INTEGER) = ? ORDER BY result_id""", (pu_id,))
    return jsonify({"info": info[0], "scores": scores, "total": sum(s["score"] for s in scores)})


@app.route("/api/lga_total/<int:lga_id>")
def api_lga_total(lga_id):
    lga = query("SELECT lga_name FROM lga WHERE lga_id = ?", (lga_id,))
    if not lga:
        return jsonify({"error": "LGA not found"}), 404
    # Sum polling-unit results (NOT announced_lga_results) for every PU in this LGA
    scores = query(
        """SELECT r.party_abbreviation AS party, SUM(r.party_score) AS score
           FROM announced_pu_results r
           JOIN polling_unit p ON p.uniqueid = CAST(r.polling_unit_uniqueid AS INTEGER)
           WHERE p.lga_id = ?
           GROUP BY r.party_abbreviation ORDER BY score DESC""", (lga_id,))
    counts = query(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN EXISTS (SELECT 1 FROM announced_pu_results r
                        WHERE CAST(r.polling_unit_uniqueid AS INTEGER) = p.uniqueid) THEN 1 ELSE 0 END) AS with_results
           FROM polling_unit p WHERE p.lga_id = ?""", (lga_id,))[0]
    return jsonify({
        "lga": lga[0]["lga_name"],
        "scores": scores,
        "total": sum(s["score"] for s in scores),
        "pu_total": counts["total"],
        "pu_with_results": counts["with_results"] or 0,
    })


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def all_lgas():
    return query("SELECT lga_id, lga_name FROM lga ORDER BY lga_name")


@app.route("/")
def question1():
    return render_template("q1.html", lgas=all_lgas(), page="q1")


@app.route("/lga")
def question2():
    return render_template("q2.html", lgas=all_lgas(), page="q2")


@app.route("/new", methods=["GET", "POST"])
def question3():
    values = {}
    if request.method == "POST":
        values = request.form.to_dict()
        error = None
        ward_uid = values.get("ward", "")
        ward = query("SELECT * FROM ward WHERE uniqueid = ?", (ward_uid,)) if ward_uid.isdigit() else []
        name = values.get("name", "").strip()
        entered_by = values.get("entered_by", "").strip()
        scores = {}

        if not values.get("lga", "").isdigit() or not ward:
            error = "Please choose a Local Government and a Ward."
        elif not name:
            error = "Please enter the polling unit name."
        elif not entered_by:
            error = "Please enter your name."
        else:
            for p in PARTIES:
                raw = values.get("score_" + p, "").strip()
                if not raw.isdigit():
                    error = f"Enter a whole number (0 or more) for {p}."
                    break
                scores[p] = int(raw)

        if error:
            flash(error, "error")
        else:
            ward = ward[0]
            db = get_db()
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ip = request.remote_addr or ""
            next_no = db.execute(
                "SELECT COALESCE(MAX(polling_unit_id), 0) + 1 FROM polling_unit WHERE uniquewardid = ?",
                (ward["uniqueid"],)).fetchone()[0]
            cur = db.execute(
                """INSERT INTO polling_unit (polling_unit_id, ward_id, lga_id, uniquewardid,
                       polling_unit_number, polling_unit_name, polling_unit_description,
                       entered_by_user, date_entered, user_ip_address)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (next_no, ward["ward_id"], ward["lga_id"], ward["uniqueid"],
                 values.get("number", "").strip(), name, name, entered_by, now, ip))
            new_id = cur.lastrowid
            for party, score in scores.items():
                db.execute(
                    """INSERT INTO announced_pu_results (polling_unit_uniqueid, party_abbreviation,
                           party_score, entered_by_user, date_entered, user_ip_address)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (str(new_id), party, score, entered_by, now, ip))
            db.commit()
            flash(f"Saved! '{name}' now has results for {len(scores)} parties "
                  f"(polling unit id {new_id}). You can view it on the first page.", "ok")
            return redirect(url_for("question3"))

    return render_template("q3.html", lgas=all_lgas(), parties=PARTIES, values=values, page="q3")


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
