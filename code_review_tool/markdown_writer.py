"""Markdown report assembly."""
import os
from datetime import datetime

from .models import ReviewResult


class MarkdownWriter:
    """Assembles the final .md review report."""

    @staticmethod
    def write(result: ReviewResult, output_path: str, static_analysis_md: str = "") -> str:
        """Write the complete review to a .md file. Returns the file path."""
        lines = []

        # Header
        lines.append(f"# {result.new_dir_name} ソースコードレビュー")
        lines.append("")
        lines.append(f"**レビュー日**: {result.review_date}")
        lines.append(f"**比較元**: `{result.old_dir_name}` (オリジナル)")
        lines.append(f"**比較先**: `{result.new_dir_name}` (修正版)")
        lines.append(f"**レビューア**: AI Code Reviewer (自動生成)")
        lines.append("")
        lines.append("---")
        lines.append("")

        # 1. 変更概要
        lines.append("## 1. 変更概要")
        lines.append("")
        lines.append("### 1.1 変更ファイル一覧")
        lines.append("")
        lines.append("| # | ファイル | 変更種別 | 主な変更内容 |")
        lines.append("|---|---------|---------|-------------|")
        for i, fr in enumerate(result.file_reviews, 1):
            summary_short = fr.summary.split("\n")[0][:80] if fr.summary else ""
            lines.append(f"| {i} | `{fr.file_path}` | {fr.change_type.value} | {summary_short} |")
        lines.append("")

        # 2. 静的解析結果
        if static_analysis_md:
            lines.append("---")
            lines.append("")
            lines.append("## 2. 静的解析結果")
            lines.append("")
            lines.append(static_analysis_md)
            lines.append("")
            section_offset = 1
        else:
            section_offset = 0

        # 3. 詳細レビュー
        lines.append("---")
        lines.append("")
        lines.append(f"## {2 + section_offset}. 詳細レビュー")
        lines.append("")
        for i, fr in enumerate(result.file_reviews, 1):
            lines.append(f"### {2 + section_offset}.{i} `{fr.file_path}` ({fr.change_type.value})")
            lines.append("")
            lines.append(fr.review_text)
            lines.append("")
            lines.append("---")
            lines.append("")

        # 4. 全体評価
        if result.overall_review:
            lines.append(f"## {3 + section_offset}. 全体評価")
            lines.append("")
            lines.append(result.overall_review.review_text)
            lines.append("")

        # Write to file
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
        content = "\n".join(lines)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)

        return output_path
