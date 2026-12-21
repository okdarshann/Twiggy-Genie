"""python -m app.cli.import_dataset [--apply]   (dry run unless --apply is given)"""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.database.session import get_session_factory
from app.services.dataset_importer import MappingError, run_import

MAX_PRINTED = 50


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import restaurants and dishes.")
    parser.add_argument("--source", type=Path, default=Path("data/source"))
    parser.add_argument("--mapping", type=Path, default=Path("config/import_mapping.json"))
    parser.add_argument("--restaurants-file", help="overrides the mapping; relative to --source")
    parser.add_argument("--dishes-file", help="overrides the mapping; relative to --source")
    parser.add_argument("--report", type=Path, default=Path("data/reports/import_report.json"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="default")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        mapping = json.loads(args.mapping.read_text(encoding="utf-8"))
        for entity, override in (("restaurants", args.restaurants_file),
                                 ("dishes", args.dishes_file)):
            if override:
                mapping[entity]["file"] = override
        with get_session_factory()() as session:
            report = run_import(session, args.source, mapping, apply=args.apply)
    except (OSError, ValueError, KeyError, MappingError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(f"error: database failure, rolled back ({type(exc).__name__})", file=sys.stderr)
        return 3
    result = asdict(report)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2), encoding="utf-8")
    result["errors"] = result["errors"][:MAX_PRINTED]
    print(json.dumps(result, indent=2))
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
