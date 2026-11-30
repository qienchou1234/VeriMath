"""VeriMath：一个会自我验算的数学解题 Agent。"""

__version__ = "0.1.0"

from .agent import VeriMathAgent  # noqa: E402
from .models import Problem, Solution, ToolResult, VerificationReport  # noqa: E402

__all__ = [
    "VeriMathAgent",
    "Problem",
    "Solution",
    "ToolResult",
    "VerificationReport",
    "__version__",
]
