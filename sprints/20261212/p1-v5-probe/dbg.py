import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sprints/20261130/hil-run27-hotdebug-gfx"))
import elish_dbg

elish_dbg.MAX_RESPONSE = 1048576

if __name__ == "__main__":
    raise SystemExit(elish_dbg.main())
