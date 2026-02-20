"""Entry point for the Code Review Tool GUI."""
import logging
import sys
import os

# Add parent directory to path for package imports
sys.path.insert(0, os.path.dirname(__file__))

# Setup logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler()],
)

if __name__ == "__main__":
    from code_review_tool.app import CodeReviewApp

    app = CodeReviewApp()
    app.mainloop()
