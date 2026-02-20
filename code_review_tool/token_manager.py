"""Token estimation and diff chunking."""
from typing import List


def estimate_tokens(text: str) -> int:
    """Estimate token count. Approximation: 1 token ~ 3 chars for C++/Japanese mix."""
    if not text:
        return 0
    return max(1, len(text) // 3)


def chunk_diff(diff_text: str, max_tokens: int) -> List[str]:
    """Split a large diff into chunks at hunk boundaries.

    Tries to split at '@@' hunk headers to keep context coherent.
    """
    if not diff_text:
        return []

    if estimate_tokens(diff_text) <= max_tokens:
        return [diff_text]

    lines = diff_text.split("\n")
    chunks: List[str] = []
    current_chunk: List[str] = []
    current_tokens = 0
    # Keep the first 2 lines (--- and +++ header) for each chunk
    header_lines = []
    for line in lines[:4]:
        if line.startswith("---") or line.startswith("+++"):
            header_lines.append(line)

    for line in lines:
        line_tokens = estimate_tokens(line)

        # If adding this line exceeds the limit and we have content
        if current_tokens + line_tokens > max_tokens and current_chunk:
            # Try to split at hunk boundary
            if line.startswith("@@"):
                chunks.append("\n".join(current_chunk))
                current_chunk = list(header_lines)
                current_tokens = sum(estimate_tokens(h) for h in header_lines)
            elif current_tokens > max_tokens * 0.8:
                # Force split if well over budget
                chunks.append("\n".join(current_chunk))
                current_chunk = list(header_lines)
                current_tokens = sum(estimate_tokens(h) for h in header_lines)

        current_chunk.append(line)
        current_tokens += line_tokens

    if current_chunk:
        chunks.append("\n".join(current_chunk))

    return chunks if chunks else [diff_text]
