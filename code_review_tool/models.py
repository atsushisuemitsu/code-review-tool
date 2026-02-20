"""Data models for the code review tool."""
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class ChangeType(Enum):
    MODIFIED = "修正"
    ADDED = "追加"
    DELETED = "削除"


class Severity(Enum):
    CRITICAL = "CRITICAL"
    IMPORTANT = "IMPORTANT"
    INFO = "INFO"
    MINOR = "MINOR"


@dataclass
class FileChange:
    """Represents a changed file between two versions."""
    relative_path: str
    change_type: ChangeType
    diff_text: str = ""
    old_content: str = ""
    new_content: str = ""


@dataclass
class FileReview:
    """AI-generated review for a single file."""
    file_path: str
    change_type: ChangeType
    summary: str = ""
    review_text: str = ""
    severity_tags: List[str] = field(default_factory=list)


@dataclass
class OverallReview:
    """AI-generated overall review across all files."""
    summary: str = ""
    review_text: str = ""
    plantuml_blocks: List[str] = field(default_factory=list)


@dataclass
class ReviewResult:
    """Complete review result."""
    project_name: str = ""
    review_date: str = ""
    old_dir_name: str = ""
    new_dir_name: str = ""
    file_reviews: List[FileReview] = field(default_factory=list)
    overall_review: Optional[OverallReview] = None
