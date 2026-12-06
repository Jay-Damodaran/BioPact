"""Run the automatic checks:  python -m fair_play [--as-of YYYY-MM-DD]"""
import argparse
import logging
from datetime import date

from DB.engine import get_engine, init_db
from fair_play.service import detect
from scoring_engine.run import yesterday


def main() -> None:
    parser = argparse.ArgumentParser(description="Flag unusual data (impossible values, spikes, shared bands).")
    parser.add_argument("--as-of", type=date.fromisoformat, default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    engine = get_engine()
    init_db(engine)
    print(detect(engine, args.as_of or yesterday()))


if __name__ == "__main__":
    main()
