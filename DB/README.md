# /DB

**Owner:** Jay (Person 1: data + scoring)

SQLite databases: goals, SensorBio metrics, pacts, coupons. Database files live in `DB/data/` (not in git).

Writes: nothing itself; holds the table models. Each store has one writing module, see ARCHITECTURE.md section 4.

Rules for this folder: see `ROLES.md` and `CLAUDE.md` at the repo root.
