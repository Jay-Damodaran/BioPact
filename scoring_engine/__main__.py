"""Score all running pacts and refresh tiers:  python -m scoring_engine [--as-of YYYY-MM-DD]"""
import argparse
import logging
from datetime import date

from DB.engine import get_engine, init_db
from scoring_engine.run import score_all, yesterday
from scoring_engine.tiers import compute_tiers


def main() -> None:
    parser = argparse.ArgumentParser(description="Score BioPact pacts and refresh fitness tiers.")
    parser.add_argument("--as-of", type=date.fromisoformat, default=None,
                        help="last day to score (default: yesterday)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    as_of = args.as_of or yesterday()
    engine = get_engine()
    init_db(engine)
    counts = score_all(engine, as_of)
    tiers = compute_tiers(engine, as_of)
    print(f"as of {as_of}: {counts}, tiers for {len(tiers)} users")


if __name__ == "__main__":
    main()
