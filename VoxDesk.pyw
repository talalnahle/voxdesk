"""Double-click launcher (runs VoxDesk from source without a console window)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from voxdesk.app import main  # noqa: E402

main()
