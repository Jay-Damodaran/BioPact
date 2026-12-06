"""Run a sync from the command line:  python -m data_sync [--days 14]"""
import argparse
import logging

import configs
from data_sync.client import SensorBioClient
from data_sync.sync import sync_all
from DB.engine import get_engine, init_db


def main() -> None:
    parser = argparse.ArgumentParser(description="Pull SensorBio data into the BioPact database.")
    parser.add_argument("--days", type=int, default=configs.SYNC_DAYS_BACK,
                        help="how many days back to fetch for new users")
    parser.add_argument("--refetch-days", type=int, default=2,
                        help="days to fetch again for existing users (use --days to backfill all)")
    args = parser.parse_args()
    if args.days < 1 or args.refetch_days < 1:
        parser.error("--days and --refetch-days must be at least 1")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    # httpx logs full request URLs, which contain SensorBio user IDs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    engine = get_engine()
    init_db(engine)
    with SensorBioClient.from_configs() as client:
        report = sync_all(engine, client, days_back=args.days, refetch_days=args.refetch_days)
    print(report)


if __name__ == "__main__":
    main()
