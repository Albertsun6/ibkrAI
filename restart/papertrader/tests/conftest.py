import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for p in (HERE.parent, HERE.parents[1] / "src", HERE.parents[2] / "autotrade/src", HERE.parents[2] / "engine/src"):
    sys.path.insert(0, str(p))
