"""Folder comparison and unified diff generation."""
import os
import difflib
from typing import List, Set

from .models import FileChange, ChangeType


def _should_include(path: str, extensions: List[str], exclude_dirs: List[str]) -> bool:
    """Check if a file path matches inclusion criteria."""
    # Check extension
    _, ext = os.path.splitext(path)
    if ext.lower() not in [e.lower() for e in extensions]:
        return False
    # Check excluded directories
    parts = path.replace("\\", "/").split("/")
    for part in parts:
        if part.lower() in [d.lower() for d in exclude_dirs]:
            return False
    return True


_WINDOWS_RESERVED = frozenset([
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
])


def _is_reserved_name(name: str) -> bool:
    """Check if a filename is a Windows reserved device name."""
    base = name.split(".")[0].lower()
    return base in _WINDOWS_RESERVED


def _collect_files(directory: str, extensions: List[str], exclude_dirs: List[str]) -> Set[str]:
    """Collect all matching files relative to directory."""
    result = set()
    for root, dirs, files in os.walk(directory):
        # Prune excluded directories
        dirs[:] = [d for d in dirs if d.lower() not in [e.lower() for e in exclude_dirs]]
        for fname in files:
            if _is_reserved_name(fname):
                continue
            try:
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, directory).replace("\\", "/")
            except ValueError:
                continue
            if _should_include(rel_path, extensions, exclude_dirs):
                result.add(rel_path)
    return result


def _read_file_lines(filepath: str) -> List[str]:
    """Read file lines with encoding fallback."""
    for encoding in ["utf-8", "cp932", "shift_jis", "latin-1"]:
        try:
            with open(filepath, "r", encoding=encoding, errors="replace") as f:
                return f.readlines()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return []


def get_unified_diff(old_dir: str, new_dir: str, rel_path: str) -> str:
    """Generate unified diff for a single file."""
    old_file = os.path.join(old_dir, rel_path)
    new_file = os.path.join(new_dir, rel_path)

    old_lines = _read_file_lines(old_file) if os.path.exists(old_file) else []
    new_lines = _read_file_lines(new_file) if os.path.exists(new_file) else []

    diff = difflib.unified_diff(
        old_lines,
        new_lines,
        fromfile=f"a/{rel_path}",
        tofile=f"b/{rel_path}",
        lineterm=""
    )
    return "\n".join(diff)


def find_changed_files(
    old_dir: str,
    new_dir: str,
    extensions: List[str],
    exclude_dirs: List[str]
) -> List[FileChange]:
    """Find all changed files between two directories."""
    old_files = _collect_files(old_dir, extensions, exclude_dirs)
    new_files = _collect_files(new_dir, extensions, exclude_dirs)

    changes: List[FileChange] = []

    # Files only in new (added)
    for rel_path in sorted(new_files - old_files):
        new_lines = _read_file_lines(os.path.join(new_dir, rel_path))
        changes.append(FileChange(
            relative_path=rel_path,
            change_type=ChangeType.ADDED,
            diff_text=f"--- /dev/null\n+++ b/{rel_path}\n" +
                      "\n".join(f"+{line.rstrip()}" for line in new_lines),
            new_content="".join(new_lines),
        ))

    # Files only in old (deleted)
    for rel_path in sorted(old_files - new_files):
        old_lines = _read_file_lines(os.path.join(old_dir, rel_path))
        changes.append(FileChange(
            relative_path=rel_path,
            change_type=ChangeType.DELETED,
            diff_text=f"--- a/{rel_path}\n+++ /dev/null\n" +
                      "\n".join(f"-{line.rstrip()}" for line in old_lines),
            old_content="".join(old_lines),
        ))

    # Common files (check for modifications)
    for rel_path in sorted(old_files & new_files):
        diff_text = get_unified_diff(old_dir, new_dir, rel_path)
        if diff_text.strip():
            changes.append(FileChange(
                relative_path=rel_path,
                change_type=ChangeType.MODIFIED,
                diff_text=diff_text,
            ))

    return changes
