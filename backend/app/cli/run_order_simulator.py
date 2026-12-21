"""uv run python -m app.cli.run_order_simulator [--once]"""
import argparse
import logging

from app.core.config import get_commerce_settings
from app.database.session import get_session_factory
from app.simulator.order_simulator import run_forever, run_once


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Advance Twiggy Genie orders.")
    parser.add_argument("--once", action="store_true", help="run a single tick and exit")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    factory, settings = get_session_factory(), get_commerce_settings()
    if args.once:
        print(f"Advanced {run_once(factory, settings)} order(s)")
        return 0
    try:
        run_forever(factory, settings)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
