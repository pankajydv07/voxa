"""Audio encoding/decoding utilities."""

import base64
import struct
from typing import Optional


def pcm_to_base64(pcm_bytes: bytes) -> str:
    """Encode raw PCM audio bytes to base64 string."""
    return base64.b64encode(pcm_bytes).decode("utf-8")


def base64_to_pcm(b64_string: str) -> bytes:
    """Decode base64 string to raw PCM audio bytes."""
    return base64.b64decode(b64_string)


def compute_rms(pcm_bytes: bytes) -> float:
    """Compute RMS audio level from 16-bit PCM data."""
    if not pcm_bytes or len(pcm_bytes) < 2:
        return 0.0

    samples = struct.unpack(f"<{len(pcm_bytes) // 2}h", pcm_bytes)
    if not samples:
        return 0.0

    sum_squares = sum(s * s for s in samples)
    return (sum_squares / len(samples)) ** 0.5


def is_speech(pcm_bytes: bytes, threshold: float = 500.0) -> bool:
    """Simple voice activity detection via RMS threshold."""
    return compute_rms(pcm_bytes) > threshold
