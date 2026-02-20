"""Configuration management using .env and dataclass."""
import os
from dataclasses import dataclass, field
from typing import List, Optional
from dotenv import load_dotenv


@dataclass
class Config:
    """Application configuration loaded from .env with GUI override support."""
    # AI Provider
    ai_provider: str = "openrouter"  # "openrouter" or "ollama"

    # OpenRouter settings
    openrouter_api_key: str = ""
    openrouter_endpoint: str = "https://openrouter.ai/api/v1/chat/completions"
    openrouter_model: str = "qwen/qwen3.5-plus-02-15"

    # Ollama settings
    ollama_endpoint: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:32b"

    # Directories
    old_dir: str = ""
    new_dir: str = ""
    output_dir: str = ""

    # Options
    source_extensions: List[str] = field(default_factory=lambda: [
        ".cpp", ".h", ".c", ".hpp", ".bpr", ".gsp", ".ini"
    ])
    exclude_dirs: List[str] = field(default_factory=lambda: [
        ".svn", ".git", "__history"
    ])
    max_tokens_per_request: int = 12000

    @classmethod
    def from_env(cls, env_path: Optional[str] = None) -> "Config":
        """Load configuration from .env file."""
        if env_path:
            load_dotenv(env_path, override=True)
        else:
            load_dotenv(override=True)

        cfg = cls()
        cfg.ai_provider = os.getenv("AI_PROVIDER", cfg.ai_provider).lower()
        cfg.openrouter_api_key = os.getenv("OPENROUTER_API_KEY", cfg.openrouter_api_key)
        cfg.openrouter_endpoint = os.getenv("OPENROUTER_API_ENDPOINT", cfg.openrouter_endpoint)
        cfg.openrouter_model = os.getenv("OPENROUTER_MODEL", cfg.openrouter_model)
        cfg.ollama_endpoint = os.getenv("OLLAMA_ENDPOINT", cfg.ollama_endpoint)
        cfg.ollama_model = os.getenv("OLLAMA_MODEL", cfg.ollama_model)
        cfg.old_dir = os.getenv("OLD_DIR", cfg.old_dir)
        cfg.new_dir = os.getenv("NEW_DIR", cfg.new_dir)
        cfg.output_dir = os.getenv("OUTPUT_DIR", cfg.output_dir)

        ext_str = os.getenv("SOURCE_EXTENSIONS", "")
        if ext_str:
            cfg.source_extensions = [e.strip() for e in ext_str.split(",") if e.strip()]

        excl_str = os.getenv("EXCLUDE_DIRS", "")
        if excl_str:
            cfg.exclude_dirs = [d.strip() for d in excl_str.split(",") if d.strip()]

        max_tok = os.getenv("MAX_TOKENS_PER_REQUEST", "")
        if max_tok:
            try:
                cfg.max_tokens_per_request = int(max_tok)
            except ValueError:
                pass

        return cfg

    @property
    def active_model(self) -> str:
        if self.ai_provider == "ollama":
            return self.ollama_model
        return self.openrouter_model

    @property
    def active_endpoint(self) -> str:
        if self.ai_provider == "ollama":
            return self.ollama_endpoint
        return self.openrouter_endpoint

    @property
    def active_api_key(self) -> str:
        if self.ai_provider == "ollama":
            return "ollama"
        return self.openrouter_api_key

    @property
    def base_url(self) -> str:
        """Return base_url suitable for openai.OpenAI(base_url=...)."""
        if self.ai_provider == "ollama":
            return f"{self.ollama_endpoint.rstrip('/')}/v1"
        # Strip /chat/completions suffix for OpenRouter
        endpoint = self.openrouter_endpoint.rstrip("/")
        for suffix in ["/chat/completions", "/completions"]:
            if endpoint.endswith(suffix):
                endpoint = endpoint[: -len(suffix)]
        return endpoint

    def validate(self) -> List[str]:
        """Validate configuration, return list of error messages."""
        errors = []
        if self.ai_provider not in ("openrouter", "ollama"):
            errors.append(f"不正なAI Provider: {self.ai_provider}")
        if self.ai_provider == "openrouter" and not self.openrouter_api_key:
            errors.append("OpenRouter API Keyが未設定です")
        if not self.old_dir:
            errors.append("変更前フォルダが未設定です")
        elif not os.path.isdir(self.old_dir):
            errors.append(f"変更前フォルダが存在しません: {self.old_dir}")
        if not self.new_dir:
            errors.append("変更後フォルダが未設定です")
        elif not os.path.isdir(self.new_dir):
            errors.append(f"変更後フォルダが存在しません: {self.new_dir}")
        if not self.output_dir:
            errors.append("出力先フォルダが未設定です")
        return errors
