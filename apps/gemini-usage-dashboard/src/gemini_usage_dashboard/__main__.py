"""Package entry point for `python -m gemini_usage_dashboard`."""

import sys

from gemini_usage_dashboard.cli import main

if __name__ == "__main__":
    sys.exit(main())
