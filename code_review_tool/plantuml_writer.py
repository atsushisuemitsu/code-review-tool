"""PlantUML block extraction and .puml file saving."""
import os
import re
from typing import List

from .models import ReviewResult


class PlantUMLWriter:
    """Extracts PlantUML blocks from review and saves as .puml files."""

    @staticmethod
    def extract_and_save(result: ReviewResult, diagrams_dir: str) -> List[str]:
        """Extract PlantUML blocks and save to individual .puml files.

        Returns list of saved file paths.
        """
        os.makedirs(diagrams_dir, exist_ok=True)
        saved_paths = []

        if not result.overall_review:
            return saved_paths

        blocks = result.overall_review.plantuml_blocks
        if not blocks:
            return saved_paths

        for i, block in enumerate(blocks, 1):
            # Try to extract a title for the filename
            title = PlantUMLWriter._extract_title(block)
            if title:
                # Clean title for filename
                safe_title = re.sub(r'[\\/:*?"<>|]', '_', title)
                safe_title = safe_title.strip()[:50]
                filename = f"{i:02d}_{safe_title}.puml"
            else:
                filename = f"{i:02d}_diagram.puml"

            filepath = os.path.join(diagrams_dir, filename)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(block)

            saved_paths.append(filepath)

        return saved_paths

    @staticmethod
    def _extract_title(puml_block: str) -> str:
        """Extract title from PlantUML block."""
        # Look for 'title ...' line
        for line in puml_block.split("\n"):
            stripped = line.strip()
            if stripped.lower().startswith("title "):
                return stripped[6:].strip()
        return ""
