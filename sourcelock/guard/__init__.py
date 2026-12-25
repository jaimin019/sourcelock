"""Public entry point for deterministic policy evaluation."""

from .models import Context, Decision
from .policy import evaluate

__all__ = ["Context", "Decision", "evaluate"]
