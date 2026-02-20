"""Two-phase review generation with progress callbacks."""
import logging
from datetime import datetime
from typing import Callable, List, Optional

from .ai_client import AIClient, AIError
from .config import Config
from .models import (
    FileChange, FileReview, OverallReview, ReviewResult,
)
from .prompts import (
    FILE_REVIEW_SYSTEM, FILE_REVIEW_USER,
    OVERALL_REVIEW_SYSTEM, OVERALL_REVIEW_USER,
)
from .static_analyzer import StaticAnalysisResult, analyze_all
from .token_manager import chunk_diff, estimate_tokens

logger = logging.getLogger(__name__)

# Type alias for progress callback: (current_step, total_steps, message)
ProgressCallback = Callable[[int, int, str], None]


class ReviewGenerator:
    """Orchestrates the two-phase AI review process."""

    def __init__(self, config: Config):
        self.config = config
        self.client = AIClient(config)

    def generate(
        self,
        file_changes: List[FileChange],
        progress_callback: Optional[ProgressCallback] = None,
    ) -> ReviewResult:
        """Generate complete review with static analysis + AI review.

        Phase 1: Static analysis + per-file AI review
        Phase 2: Overall evaluation + PlantUML generation
        """
        if progress_callback is None:
            progress_callback = lambda c, t, m: None

        total_steps = len(file_changes) + 1  # +1 for overall review phase
        result = ReviewResult(
            review_date=datetime.now().strftime("%Y-%m-%d"),
            old_dir_name=self.config.old_dir.replace("\\", "/").rstrip("/").split("/")[-1],
            new_dir_name=self.config.new_dir.replace("\\", "/").rstrip("/").split("/")[-1],
        )

        # Run static analysis on all files
        progress_callback(0, total_steps, "静的解析を実行中...")
        static_result = analyze_all(file_changes)
        logger.info(f"静的解析完了: {len(static_result.issues)}件の指摘")

        # Build per-file static issues map
        static_by_file: dict[str, list] = {}
        for issue in static_result.issues:
            static_by_file.setdefault(issue.file_path, []).append(issue)

        # ── Phase 1: Per-file AI review ──
        for idx, fc in enumerate(file_changes, 1):
            progress_callback(idx, total_steps, f"[Phase1] {fc.relative_path} レビュー中...")
            logger.info(f"Phase1: {fc.relative_path} ({fc.change_type.value})")

            try:
                review_text = self._review_file(fc, static_by_file.get(fc.relative_path, []))
            except AIError as e:
                logger.error(f"AI Error for {fc.relative_path}: {e.display_text()}")
                review_text = f"[AIエラー] {e.display_text()}"
                raise  # re-raise to be caught by GUI

            file_review = FileReview(
                file_path=fc.relative_path,
                change_type=fc.change_type,
                review_text=review_text,
                summary=self._extract_summary(review_text),
            )
            result.file_reviews.append(file_review)

        # ── Phase 2: Overall review + PlantUML ──
        progress_callback(total_steps, total_steps, "[Phase2] 全体評価・PlantUML生成中...")
        logger.info("Phase2: 全体評価生成")

        try:
            overall = self._generate_overall(result.file_reviews, static_result)
        except AIError as e:
            logger.error(f"AI Error for overall review: {e.display_text()}")
            overall = OverallReview(
                review_text=f"[AIエラー] {e.display_text()}",
            )
            raise

        result.overall_review = overall
        return result

    def _review_file(self, fc: FileChange, static_issues: list) -> str:
        """Review a single file, chunking if necessary."""
        max_tokens = self.config.max_tokens_per_request

        # Build static analysis section for this file
        static_section = ""
        if static_issues:
            static_lines = ["### 静的解析結果 (このファイル)"]
            for issue in static_issues:
                static_lines.append(f"- **[{issue.severity}]** {issue.category} {issue.line_hint}: {issue.message}")
                if issue.code_snippet:
                    static_lines.append(f"  ```cpp\n  {issue.code_snippet}\n  ```")
            static_section = "\n".join(static_lines)

        chunks = chunk_diff(fc.diff_text, max_tokens)

        if len(chunks) == 1:
            user_prompt = FILE_REVIEW_USER.format(
                file_path=fc.relative_path,
                change_type=fc.change_type.value,
                diff_text=fc.diff_text,
                static_analysis_section=static_section,
            )
            return self.client.chat(FILE_REVIEW_SYSTEM, user_prompt)

        # Multi-chunk: review each chunk, then merge
        logger.info(f"  Large diff: {len(chunks)} chunks")
        chunk_reviews = []
        for i, chunk in enumerate(chunks, 1):
            user_prompt = FILE_REVIEW_USER.format(
                file_path=f"{fc.relative_path} (part {i}/{len(chunks)})",
                change_type=fc.change_type.value,
                diff_text=chunk,
                static_analysis_section=static_section if i == 1 else "",
            )
            chunk_review = self.client.chat(FILE_REVIEW_SYSTEM, user_prompt)
            chunk_reviews.append(chunk_review)

        return "\n\n---\n\n".join(chunk_reviews)

    def _generate_overall(self, file_reviews: List[FileReview], static_result: StaticAnalysisResult) -> OverallReview:
        """Generate overall review with PlantUML diagrams."""
        # Build summaries
        summaries = []
        for fr in file_reviews:
            summaries.append(f"#### `{fr.file_path}` ({fr.change_type.value})\n{fr.summary}")

        # Static analysis summary
        static_summary = static_result.to_markdown() if static_result.issues else "静的解析で検出された問題はありません。"

        user_prompt = OVERALL_REVIEW_USER.format(
            file_count=len(file_reviews),
            old_dir_name=file_reviews[0].file_path if file_reviews else "old",
            new_dir_name=file_reviews[0].file_path if file_reviews else "new",
            file_summaries="\n\n".join(summaries),
            static_analysis_summary=static_summary,
        )
        # Fix: use actual dir names from config
        user_prompt = user_prompt.replace(
            f"- **比較元**: `{file_reviews[0].file_path if file_reviews else 'old'}`",
            f"- **比較元**: `{self.config.old_dir.replace(chr(92), '/').rstrip('/').split('/')[-1]}`"
        ).replace(
            f"- **比較先**: `{file_reviews[0].file_path if file_reviews else 'new'}`",
            f"- **比較先**: `{self.config.new_dir.replace(chr(92), '/').rstrip('/').split('/')[-1]}`"
        )

        review_text = self.client.chat(OVERALL_REVIEW_SYSTEM, user_prompt)

        # Extract PlantUML blocks
        plantuml_blocks = self._extract_plantuml(review_text)

        return OverallReview(
            review_text=review_text,
            plantuml_blocks=plantuml_blocks,
        )

    @staticmethod
    def _extract_summary(review_text: str, max_chars: int = 500) -> str:
        """Extract a summary from the review text (first paragraph or truncated)."""
        lines = review_text.strip().split("\n")
        summary_lines = []
        total = 0
        for line in lines:
            if total + len(line) > max_chars:
                break
            summary_lines.append(line)
            total += len(line)
            if not line.strip() and summary_lines:
                break
        return "\n".join(summary_lines).strip()

    @staticmethod
    def _extract_plantuml(text: str) -> List[str]:
        """Extract PlantUML blocks from markdown text."""
        blocks = []
        import re
        # Match ```plantuml ... ``` blocks
        pattern = re.compile(r"```plantuml\s*\n(.*?)```", re.DOTALL)
        for match in pattern.finditer(text):
            block = match.group(1).strip()
            if "@startuml" in block:
                blocks.append(block)

        # Also match bare @startuml ... @enduml blocks
        pattern2 = re.compile(r"(@startuml.*?@enduml)", re.DOTALL)
        for match in pattern2.finditer(text):
            block = match.group(1).strip()
            if block not in blocks:
                blocks.append(block)

        return blocks
