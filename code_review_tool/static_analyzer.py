"""Static analysis for C/C++ source code diffs.

Detects common issues without external tools by pattern matching on diff content.
"""
import re
from dataclasses import dataclass, field
from typing import List
from .models import FileChange


@dataclass
class StaticIssue:
    """A single static analysis finding."""
    file_path: str
    line_hint: str  # approximate line or range
    severity: str   # CRITICAL, IMPORTANT, INFO, MINOR
    category: str   # e.g. "buffer-overflow", "null-deref", "memory-leak"
    message: str    # Japanese description
    code_snippet: str = ""


@dataclass
class StaticAnalysisResult:
    """Aggregated static analysis results."""
    issues: List[StaticIssue] = field(default_factory=list)
    summary_stats: dict = field(default_factory=dict)

    @property
    def critical_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "CRITICAL")

    @property
    def important_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "IMPORTANT")

    def to_markdown(self) -> str:
        """Render static analysis results as Markdown."""
        if not self.issues:
            return "静的解析の結果、追加された行に検出可能な問題パターンはありませんでした。\n"

        lines = []
        lines.append(f"検出件数: CRITICAL={self.critical_count}, IMPORTANT={self.important_count}, "
                      f"合計={len(self.issues)}\n")

        by_file: dict[str, list[StaticIssue]] = {}
        for issue in self.issues:
            by_file.setdefault(issue.file_path, []).append(issue)

        for fpath, issues in by_file.items():
            lines.append(f"#### `{fpath}`\n")
            for issue in issues:
                lines.append(f"**[{issue.severity}] {issue.category}** {issue.line_hint}")
                lines.append(f"- {issue.message}")
                if issue.code_snippet:
                    lines.append(f"```cpp\n{issue.code_snippet}\n```")
                lines.append("")
        return "\n".join(lines)


# ─── Pattern Rules ───────────────────────────────────────────────

_RULES: List[dict] = [
    {
        "id": "sprintf-no-bound",
        "pattern": re.compile(r"\bsprintf\s*\("),
        "severity": "CRITICAL",
        "category": "buffer-overflow",
        "message": "sprintf使用: バッファオーバーフローのリスクあり。_snprintfまたはsnprintf_sへの変更を推奨",
    },
    {
        "id": "vsprintf-no-bound",
        "pattern": re.compile(r"\bvsprintf\s*\("),
        "severity": "CRITICAL",
        "category": "buffer-overflow",
        "message": "vsprintf使用: バッファオーバーフローのリスクあり。_vsnprintfへの変更を推奨",
    },
    {
        "id": "strcpy-no-bound",
        "pattern": re.compile(r"\bstrcpy\s*\("),
        "severity": "CRITICAL",
        "category": "buffer-overflow",
        "message": "strcpy使用: バッファオーバーフローのリスクあり。strncpyまたはstrcpy_sへの変更を推奨",
    },
    {
        "id": "strcat-no-bound",
        "pattern": re.compile(r"\bstrcat\s*\("),
        "severity": "IMPORTANT",
        "category": "buffer-overflow",
        "message": "strcat使用: バッファオーバーフローのリスクあり。strncat使用を推奨",
    },
    {
        "id": "gets-deprecated",
        "pattern": re.compile(r"\bgets\s*\("),
        "severity": "CRITICAL",
        "category": "buffer-overflow",
        "message": "gets使用: 廃止された危険な関数。fgetsへの変更を推奨",
    },
    {
        "id": "malloc-no-free",
        "pattern": re.compile(r"\bmalloc\s*\("),
        "severity": "INFO",
        "category": "memory-leak",
        "message": "malloc使用: 対応するfreeが同一スコープにあるか確認が必要",
    },
    {
        "id": "new-no-delete",
        "pattern": re.compile(r"\bnew\s+\w"),
        "severity": "INFO",
        "category": "memory-leak",
        "message": "new演算子使用: 対応するdeleteまたはスマートポインタの使用を推奨",
    },
    {
        "id": "large-stack-buffer",
        "pattern": re.compile(r"\bchar\s+\w+\[\s*(\d+)\s*\]"),
        "severity": "IMPORTANT",
        "category": "stack-overflow",
        "message_fn": lambda m: f"スタック上に{m.group(1)}バイトのバッファ確保: "
                                f"{'サイズが大きすぎます。ヒープ割当またはサイズ縮小を推奨' if int(m.group(1)) >= 4096 else 'サイズ確認推奨'}",
        "condition": lambda m: int(m.group(1)) >= 4096,
    },
    {
        "id": "thread-unsafe-static",
        "pattern": re.compile(r"\bstatic\s+(?:bool|int|char|BOOL|DWORD)\s+\w+\s*[=;]"),
        "severity": "INFO",
        "category": "thread-safety",
        "message": "static変数: マルチスレッド環境での競合条件の可能性あり",
    },
    {
        "id": "goto-usage",
        "pattern": re.compile(r"\bgoto\s+\w+"),
        "severity": "MINOR",
        "category": "code-quality",
        "message": "goto使用: 構造化プログラミングの観点からループやbreak/continueへの置き換えを検討",
    },
    {
        "id": "magic-number",
        "pattern": re.compile(r"(?:==|!=|<=|>=|<|>)\s*(\d{3,})(?!\s*[xX])"),
        "severity": "MINOR",
        "category": "code-quality",
        "message": "マジックナンバー: 定数定義またはenum使用を推奨",
    },
    {
        "id": "sleep-in-code",
        "pattern": re.compile(r"\b(?:Sleep|sleep|usleep)\s*\(\s*(\d+)\s*\)"),
        "severity": "INFO",
        "category": "performance",
        "message_fn": lambda m: f"Sleep({m.group(1)})使用: 固定待機はタイミング依存のバグの原因となる可能性あり",
    },
    {
        "id": "catch-all-no-rethrow",
        "pattern": re.compile(r"catch\s*\(\s*\.\.\.\s*\)"),
        "severity": "IMPORTANT",
        "category": "error-handling",
        "message": "catch(...)使用: 全例外キャッチは問題を隠蔽する可能性あり。具体的な例外型の使用を推奨",
    },
    {
        "id": "reinterpret-cast",
        "pattern": re.compile(r"\breinterpret_cast\s*<"),
        "severity": "IMPORTANT",
        "category": "type-safety",
        "message": "reinterpret_cast使用: 型安全性の低いキャスト。必要性を確認してください",
    },
    {
        "id": "c-style-cast",
        "pattern": re.compile(r"\(\s*(?:int|char|void|DWORD|LPVOID|HANDLE|BYTE|WORD|LONG|UINT)\s*\*?\s*\)\s*\w"),
        "severity": "MINOR",
        "category": "type-safety",
        "message": "Cスタイルキャスト使用: C++ではstatic_cast/dynamic_castを推奨",
    },
    {
        "id": "delete-no-null",
        "pattern": re.compile(r"\bdelete\s+(?!this\b)(\w+)\s*;"),
        "severity": "INFO",
        "category": "memory-safety",
        "message": "delete後にポインタをNULLに設定していない可能性: ダングリングポインタのリスク",
    },
]


def _extract_added_lines(diff_text: str) -> List[tuple]:
    """Extract added lines from unified diff with approximate line numbers."""
    results = []
    current_line = 0
    for line in diff_text.split("\n"):
        if line.startswith("@@"):
            # Parse hunk header: @@ -old,count +new,count @@
            m = re.search(r"\+(\d+)", line)
            if m:
                current_line = int(m.group(1))
            continue
        if line.startswith("+") and not line.startswith("+++"):
            results.append((current_line, line[1:]))  # strip leading '+'
            current_line += 1
        elif not line.startswith("-"):
            current_line += 1
    return results


def analyze_file(file_change: FileChange) -> List[StaticIssue]:
    """Run static analysis rules on added lines of a file change."""
    issues = []
    added_lines = _extract_added_lines(file_change.diff_text)

    for line_no, line_text in added_lines:
        for rule in _RULES:
            match = rule["pattern"].search(line_text)
            if not match:
                continue

            # Check condition if present
            if "condition" in rule and not rule["condition"](match):
                continue

            # Build message
            if "message_fn" in rule:
                message = rule["message_fn"](match)
            else:
                message = rule["message"]

            issues.append(StaticIssue(
                file_path=file_change.relative_path,
                line_hint=f"L{line_no}" if line_no else "",
                severity=rule["severity"],
                category=rule["category"],
                message=message,
                code_snippet=line_text.strip()[:200],
            ))

    return issues


def analyze_all(file_changes: List[FileChange]) -> StaticAnalysisResult:
    """Run static analysis on all changed files."""
    result = StaticAnalysisResult()

    for fc in file_changes:
        # Only analyze C/C++ source files
        ext = fc.relative_path.rsplit(".", 1)[-1].lower() if "." in fc.relative_path else ""
        if ext not in ("cpp", "c", "h", "hpp", "cxx", "cc"):
            continue
        issues = analyze_file(fc)
        result.issues.extend(issues)

    # Summary stats
    by_category: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for issue in result.issues:
        by_category[issue.category] = by_category.get(issue.category, 0) + 1
        by_severity[issue.severity] = by_severity.get(issue.severity, 0) + 1
    result.summary_stats = {"by_category": by_category, "by_severity": by_severity}

    return result
