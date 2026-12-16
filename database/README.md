# Database folder

This folder holds the **student account** database used by `backend/student_db.py`.

- `students.sqlite3` is created automatically on first start (migrations run on demand). It is git-ignored.
- `schema.sql` documents the tables. Migrations are the `MIGRATIONS` list in `backend/student_db.py`; never edit an applied migration, add a new one.
- `roster_example.csv` shows the format for the university student list. Load the real list with:
  `cd backend && python import_roster.py ../database/your_roster.csv`
  Only students on this list can register.
- `uploads/profile_pictures/` holds profile images (git-ignored).

Public career counselling does not use this database.
