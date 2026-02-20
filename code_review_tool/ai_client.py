"""AI client abstraction for OpenRouter and Ollama providers."""
import time
import logging
from typing import Optional

from openai import OpenAI, APIError, APIConnectionError, RateLimitError, APITimeoutError

from .config import Config

logger = logging.getLogger(__name__)


class AIError(Exception):
    """AI API error with user-friendly Japanese message."""
    def __init__(self, error_type: str, message: str, suggestion: str, original: Optional[Exception] = None):
        self.error_type = error_type
        self.message = message
        self.suggestion = suggestion
        self.original = original
        super().__init__(f"[{error_type}] {message}")

    def display_text(self) -> str:
        return f"エラー種別: {self.error_type}\n内容: {self.message}\n対処法: {self.suggestion}"


class AIClient:
    """Unified AI client for OpenRouter and Ollama via openai library."""

    MAX_RETRIES = 3
    BASE_DELAY = 2.0  # seconds

    def __init__(self, config: Config):
        self.config = config
        self.client = OpenAI(
            base_url=config.base_url,
            api_key=config.active_api_key,
        )
        self.model = config.active_model
        logger.info(f"AIClient初期化: provider={config.ai_provider}, model={self.model}, base_url={config.base_url}")

    def chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        """Send a chat completion request with retry logic."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        last_error = None
        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                logger.debug(f"AI呼出し attempt {attempt}/{self.MAX_RETRIES}")
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                )
                content = response.choices[0].message.content
                if content is None:
                    content = ""
                logger.debug(f"AI応答受信: {len(content)} chars")
                return content

            except RateLimitError as e:
                last_error = e
                delay = self.BASE_DELAY * (2 ** (attempt - 1))
                logger.warning(f"Rate limit hit, waiting {delay}s before retry...")
                if attempt < self.MAX_RETRIES:
                    time.sleep(delay)
                else:
                    raise AIError(
                        "Rate Limit",
                        "APIのレート制限に達しました",
                        "しばらく待ってから再実行するか、別のモデルを使用してください",
                        e,
                    )

            except APITimeoutError as e:
                last_error = e
                if attempt < self.MAX_RETRIES:
                    delay = self.BASE_DELAY * attempt
                    logger.warning(f"Timeout, retrying in {delay}s...")
                    time.sleep(delay)
                else:
                    raise AIError(
                        "Timeout",
                        "AI APIからの応答がタイムアウトしました",
                        "ネットワーク接続を確認するか、リクエストサイズを小さくしてください",
                        e,
                    )

            except APIConnectionError as e:
                last_error = e
                provider = self.config.ai_provider
                if provider == "ollama":
                    suggestion = f"Ollamaが起動しているか確認してください: {self.config.ollama_endpoint}"
                else:
                    suggestion = "ネットワーク接続とエンドポイントURLを確認してください"
                raise AIError(
                    "Connection Error",
                    f"AI APIに接続できません ({self.config.base_url})",
                    suggestion,
                    e,
                )

            except APIError as e:
                last_error = e
                status = getattr(e, "status_code", None)
                if status == 401:
                    raise AIError(
                        "Authentication",
                        "API認証に失敗しました",
                        "API Keyが正しいか確認してください",
                        e,
                    )
                elif status == 404:
                    raise AIError(
                        "Not Found",
                        f"モデル '{self.model}' が見つかりません",
                        "モデル名とエンドポイントURLを確認してください",
                        e,
                    )
                elif status and status >= 500:
                    if attempt < self.MAX_RETRIES:
                        delay = self.BASE_DELAY * attempt
                        logger.warning(f"Server error {status}, retrying in {delay}s...")
                        time.sleep(delay)
                    else:
                        raise AIError(
                            "Server Error",
                            f"AIサーバーエラー (HTTP {status})",
                            "しばらく待ってから再実行してください",
                            e,
                        )
                else:
                    raise AIError(
                        "API Error",
                        f"AI APIエラー: {e}",
                        "設定を確認してください",
                        e,
                    )

            except Exception as e:
                raise AIError(
                    "Unknown Error",
                    f"予期しないエラー: {e}",
                    "ログを確認して原因を特定してください",
                    e,
                )

        # Should not reach here, but just in case
        raise AIError(
            "Max Retries",
            "最大リトライ回数に達しました",
            "ネットワーク接続とAI設定を確認してください",
            last_error,
        )
