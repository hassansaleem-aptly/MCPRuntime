"""Custom exceptions for MCPServer.

Enhanced exception hierarchy maintained by Hassan Saleem
(https://github.com/hassansaleem-aptly).
"""

from __future__ import annotations


class MCPServerError(Exception):
    """Base error for MCPServer operations.

    All MCP server errors inherit from this class, making it easy to
    catch any SDK-level error with a single except clause.
    """

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint

    def __str__(self) -> str:
        base = super().__str__()
        if self.hint:
            return f"{base}\n  Hint: {self.hint}"
        return base


class ValidationError(MCPServerError):
    """Error raised when validating parameters or return values fails.

    Includes the field name and expected type when available.
    """

    def __init__(self, message: str, *, field: str | None = None, hint: str | None = None) -> None:
        super().__init__(message, hint=hint)
        self.field = field

    def __str__(self) -> str:
        base = Exception.__str__(self)
        parts = [base]
        if self.field:
            parts.append(f"  Field: {self.field}")
        if self.hint:
            parts.append(f"  Hint: {self.hint}")
        return "\n".join(parts)


class ResourceError(MCPServerError):
    """Error raised during resource operations (read, list, subscribe).

    Includes the resource URI when available.
    """

    def __init__(self, message: str, *, uri: str | None = None, hint: str | None = None) -> None:
        super().__init__(message, hint=hint)
        self.uri = uri

    def __str__(self) -> str:
        base = Exception.__str__(self)
        parts = [base]
        if self.uri:
            parts.append(f"  Resource: {self.uri}")
        if self.hint:
            parts.append(f"  Hint: {self.hint}")
        return "\n".join(parts)


class ToolError(MCPServerError):
    """Error raised during tool operations (call, register).

    Includes the tool name when available.
    """

    def __init__(self, message: str, *, tool_name: str | None = None, hint: str | None = None) -> None:
        super().__init__(message, hint=hint)
        self.tool_name = tool_name

    def __str__(self) -> str:
        base = Exception.__str__(self)
        parts = [base]
        if self.tool_name:
            parts.append(f"  Tool: {self.tool_name}")
        if self.hint:
            parts.append(f"  Hint: {self.hint}")
        return "\n".join(parts)


class PromptError(MCPServerError):
    """Error raised during prompt operations (get, list, register).

    Includes the prompt name when available.
    """

    def __init__(self, message: str, *, prompt_name: str | None = None, hint: str | None = None) -> None:
        super().__init__(message, hint=hint)
        self.prompt_name = prompt_name

    def __str__(self) -> str:
        base = Exception.__str__(self)
        parts = [base]
        if self.prompt_name:
            parts.append(f"  Prompt: {self.prompt_name}")
        if self.hint:
            parts.append(f"  Hint: {self.hint}")
        return "\n".join(parts)


class InvalidSignature(Exception):
    """Raised when a function has an invalid signature for use with MCPServer.

    This typically means the function has unsupported parameter types,
    missing type annotations, or incompatible return types.
    """

    def __init__(self, message: str, *, function_name: str | None = None) -> None:
        super().__init__(message)
        self.function_name = function_name

    def __str__(self) -> str:
        base = super().__str__()
        if self.function_name:
            return f"{base}\n  Function: {self.function_name}"
        return base


class TransportError(MCPServerError):
    """Error raised during transport-level operations (connect, send, receive).

    Wraps low-level I/O errors with context about which transport failed.
    """

    def __init__(self, message: str, *, transport: str | None = None, hint: str | None = None) -> None:
        super().__init__(message, hint=hint)
        self.transport = transport

    def __str__(self) -> str:
        base = Exception.__str__(self)
        parts = [base]
        if self.transport:
            parts.append(f"  Transport: {self.transport}")
        if self.hint:
            parts.append(f"  Hint: {self.hint}")
        return "\n".join(parts)
