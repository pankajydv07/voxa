"""Screen diff detection — only process screenshots that have changed."""

import hashlib
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class ScreenDiffDetector:
    """Detects meaningful changes between consecutive screenshots.

    Uses perceptual hashing to avoid reprocessing unchanged screens.
    Falls back to simple MD5 comparison for MVP.
    """

    def __init__(self, threshold: float = 0.02):
        self._last_hash: Optional[str] = None
        self._threshold = threshold
        self._skip_count = 0

    def has_changed(self, screenshot_b64: str) -> bool:
        """Check if the screenshot differs meaningfully from the last one.

        Args:
            screenshot_b64: Base64-encoded PNG screenshot.

        Returns:
            True if the screen has changed or it's the first screenshot.
        """
        current_hash = hashlib.md5(screenshot_b64.encode()).hexdigest()

        if self._last_hash is None:
            self._last_hash = current_hash
            logger.debug("First screenshot captured")
            return True

        if current_hash == self._last_hash:
            self._skip_count += 1
            if self._skip_count % 10 == 0:
                logger.debug(f"Skipped {self._skip_count} unchanged screenshots")
            return False

        self._last_hash = current_hash
        self._skip_count = 0
        logger.debug("Screen change detected")
        return True

    def reset(self) -> None:
        """Reset the diff detector state."""
        self._last_hash = None
        self._skip_count = 0
