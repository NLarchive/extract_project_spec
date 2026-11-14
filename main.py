"""Entry point of the unit.  python main.py describe | schema | run <tool> | serve   (protocol)   or the existing command line (app.py)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("describe", "schema", "run", "serve"):
        from lib._prims.shell import dispatch
        from lib.ops import OPS
        return dispatch(argv, OPS, HERE / "schema.json")
    from app import main as cli
    return cli()


if __name__ == "__main__":
    sys.exit(main())
