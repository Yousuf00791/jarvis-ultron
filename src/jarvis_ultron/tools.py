from __future__ import annotations

import ast
import operator
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ToolResult:
    name: str
    output: str
    needs_approval: bool = False


def get_time() -> ToolResult:
    now = datetime.now()
    return ToolResult("time", now.strftime("It is %I:%M %p."))


def get_date() -> ToolResult:
    now = datetime.now()
    return ToolResult("date", now.strftime("Today is %A, %B %d, %Y."))


_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported expression")


def safe_calc(expr: str) -> float:
    """Evaluate arithmetic WITHOUT eval(). Only numbers + - * / // % ( ) allowed."""
    expr = expr.strip().rstrip("?").strip()
    if not expr or any(c.isalpha() for c in expr):
        raise ValueError("only numeric expressions are allowed")
    try:
        tree = ast.parse(expr, mode="eval")
        result = _eval(tree)
    except ZeroDivisionError:
        raise ValueError("division by zero") from None
    except (SyntaxError, ValueError, TypeError):
        raise ValueError(f"could not evaluate: {expr!r}") from None
    return int(result) if float(result).is_integer() else round(result, 6)


def open_app_stub(app: str, allow: bool = False) -> ToolResult:
    """Safety gate demo: side-effecting actions need explicit approval.

    Even with approval this scaffold does NOT launch anything — it is a stub
    marking exactly where a real launcher (subprocess/pyautogui) would go.
    """
    if not allow:
        return ToolResult(
            "open_app",
            f"Opening '{app}' needs your approval first (run with --allow-actions to permit stubs).",
            needs_approval=True,
        )
    return ToolResult("open_app", f"[stub] Would open: {app}")


def normalize_calc_words(text: str) -> str:
    t = text.lower()
    t = t.replace("times", "*").replace("multiplied by", "*")
    t = t.replace("divided by", "/").replace("plus", "+").replace("minus", "-")
    t = t.replace("x", "*") if " " not in t.strip()[1:-1] else t
    return t
