import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "20261130/hil-run27-hotdebug-gfx"))
import elish_dbg
elish_dbg.MAX_RESPONSE = 1048576
sys.exit(elish_dbg.main())
