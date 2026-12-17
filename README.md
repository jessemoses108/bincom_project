# Bincom Election Results

A small Flask web app built for the Bincom basic programming test. It reads dummy 2011 election results for Delta State from `bincom_test.sql` and provides three pages:

1. **Polling unit result** (`/`): pick an LGA, then a ward, then a polling unit, and see its party scores.
2. **LGA total** (`/lga`): pick an LGA and see the summed result of all its polling units.
3. **Add new result** (`/new`): enter the results for all parties for a new polling unit.

## Requirements

- Python 3.8 or newer
- Flask

## Setup and run

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser.

On first run the app builds a local SQLite database (`bincom.db`) from `bincom_test.sql`. No MySQL installation or manual import is needed. To start again with fresh data, stop the app and delete `bincom.db`; it is rebuilt on the next run.

## Project structure

```
bincom/
├── app.py              # Flask app: database setup, JSON endpoints, page routes
├── bincom_test.sql     # Original MySQL dump supplied with the test
├── requirements.txt
└── templates/
    ├── base.html       # Shared layout, styles and small JavaScript helpers
    ├── q1.html         # Question 1: polling unit result
    ├── q2.html         # Question 2: LGA summed total
    └── q3.html         # Question 3: add a new polling unit result
```

## How each question is solved

### Question 1: individual polling unit result
Three chained drop-downs (LGA, ward, polling unit). Each choice loads the next list from a small JSON endpoint:

| Endpoint | Returns |
|---|---|
| `/api/wards/<lga_id>` | Wards in that LGA |
| `/api/polling_units/<ward_uniqueid>` | Polling units in that ward (marked "no results yet" if empty) |
| `/api/results/<polling_unit_uniqueid>` | Party scores and total for one polling unit |

### Question 2: summed result for an LGA
`/api/lga_total/<lga_id>` joins `announced_pu_results` to `polling_unit` and sums the scores per party for every polling unit in the chosen LGA. As the question requires, it does **not** use the `announced_lga_results` table. The page also shows how many of the LGA's polling units actually have results.

### Question 3: store results for a new polling unit
The form saves one row in `polling_unit` (linked to the chosen ward and LGA) and nine rows in `announced_pu_results`, one per party, in a single transaction. Validation:

- LGA, ward, polling unit name and your name are required.
- Every party score must be a whole number, 0 or more.
- If something is wrong, an error is shown and the form keeps what you typed.

## Notes on the data

- **How tables link:** results connect to a polling unit through `polling_unit.uniqueid` (not `polling_unit_id`). Wards connect to polling units through `uniquewardid`, because `ward_id` numbers repeat across LGAs.
- **Unreachable polling units:** 170 of the 272 polling units have `lga_id = 0`, so they cannot be reached through the LGA drop-down.
- **Limited results:** only 18 polling units have results, so many LGAs show "0 of N polling units have results" instead of totals.
- **Party codes:** the `party` table lists LABOUR, but the results column holds 4 characters, so existing data uses `LABO`. The app uses the same codes: PDP, DPP, ACN, PPA, CDC, JP, ANPP, LABO, CPP.
- **Results are stored as announced:** no cleaning or correction is applied to the supplied dummy data.

## Using MySQL instead of SQLite

The queries are plain SQL. To use MySQL, change `init_db()` and `get_db()` in `app.py` to connect with a MySQL driver (for example PyMySQL) and import the dump with `mysql < bincom_test.sql`. Also replace `CAST(x AS INTEGER)` with `CAST(x AS UNSIGNED)` in the queries, and use `%s` placeholders instead of `?`.

## Security note

`app.secret_key` is set to a placeholder and `debug=True` is on. Change the key and turn debug off before running this anywhere other than your own computer.
