"""Run the VoxDesk MCP server from source: python voxdesk_mcp.py [--http]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from voxdesk.mcp_server import main  # noqa: E402

main()
