"""A copy of the database to present from on another laptop.

    python -m demo.make_copy --keep "Jay"          # -> DB/data/biopact_share.db

- Real participants are renamed "Participant N" (the same numbers as the Season replay),
  except the presenters named with --keep, so they can claim their login on the new laptop.
- Every login (email + password hash) is removed: demo accounts come back when the app
  starts in demo mode, and presenters run demo.claim_account again on the new laptop.
- Everything else (data, pacts, scores, rewards, consent) is kept as is.

Writes only the copy, never the live database. The copy holds health data: send it straight
to the teammate (not a public link) and never commit it (*.db is git-ignored).
"""
import argparse
import sqlite3
from pathlib import Path

import configs

DEFAULT_OUT = configs.DB_PATH.parent / "biopact_share.db"
DEMO_PREFIX = "demo:"


def make_copy(source: Path, out: Path, keep: tuple[str, ...] = ()) -> dict[str, int]:
    """Copy `source` to `out`, pseudonymised as above. Returns counts."""
    if out.resolve() == source.resolve():
        raise ValueError("The copy must be a different file from the live database.")
    out.parent.mkdir(parents=True, exist_ok=True)
    for stale in (out, Path(f"{out}-wal"), Path(f"{out}-shm")):
        stale.unlink(missing_ok=True)
    with sqlite3.connect(source) as src, sqlite3.connect(out) as dst:
        src.backup(dst)  # consistent even while the app is running
    keep_lower = [k.strip().lower() for k in keep if k.strip()]
    counts = {"renamed": 0, "kept": 0, "logins_removed": 0}
    with sqlite3.connect(out) as db:
        # One self-contained file (no -wal side file), and deleted data is overwritten.
        db.execute("pragma journal_mode = delete")
        db.execute("pragma secure_delete = on")
    with sqlite3.connect(out) as db:
        n = 0
        for user_id, name, sb_id in db.execute("select id, display_name, sensorbio_user_id from user order by id").fetchall():
            if (sb_id or "").startswith(DEMO_PREFIX):
                continue
            n += 1  # same numbering as scoring_engine.replay
            if any(k in (name or "").lower() for k in keep_lower):
                counts["kept"] += 1
                continue
            db.execute("update user set display_name = ? where id = ?", (f"Participant {n}", user_id))
            counts["renamed"] += 1
        counts["logins_removed"] = db.execute("delete from credential").rowcount
    db = sqlite3.connect(out)
    try:
        db.execute("vacuum")  # so removed names and password hashes don't linger in free pages
    finally:
        db.close()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Make a pseudonymised copy of the database to share.")
    parser.add_argument("--keep", action="append", default=[],
                        help="a presenter whose real name stays (part of their name); repeat for each")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"where to write it (default {DEFAULT_OUT})")
    args = parser.parse_args()
    counts = make_copy(configs.DB_PATH, args.out, tuple(args.keep))
    print(f"Wrote {args.out}")
    print(f"{counts['renamed']} participants renamed 'Participant N', {counts['kept']} kept by name, "
          f"{counts['logins_removed']} logins removed.")
    if args.keep and counts["kept"] == 0:
        print("Warning: no participant matched --keep, so nobody can claim a login by real name.")
    elif counts["kept"] > len(args.keep):
        print("Warning: --keep matched more people than you named. Use more of each name.")


if __name__ == "__main__":
    main()
