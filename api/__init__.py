"""HTTP boundary. Business modules resolve from the shared backend source."""
from pathlib import Path
import sys
BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
