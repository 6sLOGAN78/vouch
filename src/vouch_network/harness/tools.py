"""Define typed tools and bind the built-in tools to a job."""

import ast
import inspect
import operator
from collections.abc import Callable
from typing import Any, get_type_hints

from pydantic import ConfigDict, create_model

from ..job import Job

type Obj = dict[str, Any]


class tool:
    """A typed keyword-callable and its model-facing schema. Supports `@tool` and `@tool(permission=...)`."""

    def __init__(self, fn: Callable[..., Any] | None = None, *, permission: str | None = None) -> None:
        self.permission = permission
        self._fn: Callable[..., Any] | None = None
        if fn is not None:
            self._bind(fn)

    def _bind(self, fn: Callable[..., Any]) -> "tool":
        self._fn = fn
        hints = get_type_hints(fn)
        fields: Obj = {
            k: (hints[k], ... if p.default is p.empty else p.default)
            for k, p in inspect.signature(fn).parameters.items()
        }
        self.args = create_model(fn.__name__, __config__=ConfigDict(extra="forbid", strict=True), **fields)
        self.schema = {
            "type": "function",
            "function": {
                "name": fn.__name__,
                "description": inspect.getdoc(fn) or "",
                "parameters": self.args.model_json_schema(),
            },
        }
        return self

    @property
    def fn(self) -> Callable[..., Any]:
        if self._fn is None:
            raise TypeError("Tool decorator was not bound to a function")
        return self._fn

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if self._fn is None:
            if len(args) == 1 and callable(args[0]) and not kwargs:
                return self._bind(args[0])
            raise TypeError("Decorate a function with @tool(permission=...)")
        if args:
            raise TypeError("Tool calls require keyword arguments")
        return self._fn(**dict(self.args.model_validate(kwargs)))


@tool
def add_up(expression: str) -> int | float:
    """Calculate with numbers, parentheses, +, -, *, /."""
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}

    def value(node: ast.AST) -> Any:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            result: Any = node.value
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            result = value(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and type(node.op) in ops:
            result = ops[type(node.op)](value(node.left), value(node.right))
        else:
            raise ValueError
        if not abs(result) <= 1e100:
            raise ValueError
        return result

    if len(expression) > 240:
        raise ValueError
    return value(ast.parse(expression, mode="eval").body)


def _builtins(job: Job) -> dict[str, tool]:
    source = job.brief.get("material", "")
    lines = source.splitlines()

    @tool
    def find_in_file(words: str) -> list[int]:
        """Return one-based line numbers containing the phrase."""
        return [i for i, line in enumerate(lines, 1) if words.casefold() in line.casefold()]

    @tool
    def read_lines(start: int, end: int) -> list[str]:
        """Read an inclusive one-based range."""
        if not 1 <= start <= end <= len(lines):
            raise ValueError
        return lines[start - 1 : end]

    @tool
    def check_quote(text: str) -> bool:
        """Is this exact nonempty passage in the file?"""
        return bool(text.strip()) and text in source

    @tool(permission="apps.read")
    def read_app(app: str, action: str, params: Obj | None = None) -> Obj:
        return job.apps.read(app, action, **(params or {}))

    @tool
    def ask_agent(field: str, ask: str, material: str = "") -> Any:
        return job.ask_agent(field=field, ask=ask, material=material)

    return {t.fn.__name__: t for t in (find_in_file, read_lines, check_quote, read_app, ask_agent, add_up)}
