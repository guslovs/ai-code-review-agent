# PEP 8 + Google Python Style Guide

A reference for the style reviewer agent. Covers core PEP 8 rules and selected
Google Python Style Guide additions, with bad/good code examples for each.

---

## 1. Indentation

Use **4 spaces** per indentation level. Never use tabs. Continuation lines
should align with the opening delimiter or use a 4-space hanging indent.

```python
# BAD — tabs
def foo():
	x = 1  # tab-indented

# BAD — 2-space indent
def bar():
  x = 1

# BAD — continuation line misaligned
result = some_function(arg_one, arg_two,
    arg_three)  # unclear where function args start

# GOOD — 4-space indent
def foo():
    x = 1

# GOOD — continuation aligned with opening delimiter
result = some_function(arg_one, arg_two,
                       arg_three)

# GOOD — hanging indent (4 extra spaces)
result = some_function(
    arg_one,
    arg_two,
    arg_three,
)
```

---

## 2. Line Length

Limit all lines to **79 characters** for code. Limit docstrings and comments
to **72 characters**. Long lines should be broken with parentheses (preferred
over backslash continuation).

```python
# BAD — line exceeds 79 characters
result = some_very_long_function_name(argument_one, argument_two, argument_three, argument_four)

# BAD — backslash continuation (fragile: trailing space breaks it)
result = some_very_long_function_name(argument_one, argument_two, \
    argument_three)

# GOOD — implicit continuation inside parentheses
result = some_very_long_function_name(
    argument_one,
    argument_two,
    argument_three,
)

# GOOD — breaking a long condition
if (condition_one
        and condition_two
        and condition_three):
    do_something()
```

---

## 3. Blank Lines

- **2 blank lines** before and after top-level function and class definitions.
- **1 blank line** between methods inside a class.
- Use blank lines sparingly inside functions to separate logical sections.
- No trailing whitespace on any line.

```python
# BAD — missing blank lines between top-level definitions
def foo():
    pass
def bar():
    pass
class MyClass:
    def method_one(self):
        pass
    def method_two(self):
        pass

# GOOD
def foo():
    pass


def bar():
    pass


class MyClass:
    def method_one(self):
        pass

    def method_two(self):
        pass
```

---

## 4. Imports

- One import per line. Do not import multiple modules on a single line.
- Group in order: **stdlib → third-party → local**, separated by blank lines.
- Avoid wildcard imports (`from module import *`).
- Prefer absolute imports over relative imports.

```python
# BAD
import os, sys
from os.path import *
from . import helper

# BAD — wrong grouping order (third-party before stdlib)
import requests
import os

# GOOD
import os
import sys
from pathlib import Path

import requests
from pydantic import BaseModel

from src.models.schemas import ReviewRequest
from src.agents.security import run_security_review
```

---

## 5. Whitespace in Expressions and Statements

- No spaces immediately inside parentheses, brackets, or braces.
- No space before a colon in slices; spaces around `:` in dicts.
- One space on each side of binary operators (`=`, `+`, `==`, etc.).
- No space around `=` when used for keyword arguments or default values.
- No trailing whitespace.

```python
# BAD
x = ( 1 + 2 )
my_list = [ 1, 2, 3 ]
d = {'key' : 'value'}
result = x *2 + y* 3
def foo( x = 1 ):
    pass
foo( x = 2 )

# GOOD
x = (1 + 2)
my_list = [1, 2, 3]
d = {"key": "value"}
result = x * 2 + y * 3
def foo(x=1):
    pass
foo(x=2)
```

Slice colons act like binary operators — treat both sides equally:

```python
# BAD
items[1 :3]
items[::2 ]

# GOOD
items[1:3]
items[::2]
items[1 : -1]   # spaces OK when both sides are non-trivial expressions
```

---

## 6. Naming Conventions

| Identifier type | Convention | Example |
|----------------|------------|---------|
| Functions, methods, variables | `snake_case` | `get_user`, `max_retries` |
| Classes | `PascalCase` | `ReviewRequest`, `HttpClient` |
| Constants (module-level) | `UPPER_SNAKE_CASE` | `MAX_CHUNK_SIZE`, `DEFAULT_TIMEOUT` |
| "Private" names | `_single_leading_underscore` | `_internal_helper` |
| Name-mangled class attrs | `__double_leading` | `__secret` |
| Dunder / magic methods | `__double_both__` | `__init__`, `__repr__` |
| Type variables | `PascalCase` or single cap | `T`, `KT`, `UserType` |

```python
# BAD
def GetUser(UserID):     # function should be snake_case
    pass

class http_client:       # class should be PascalCase
    MaxRetries = 3       # constant as PascalCase in a class is ok,
                         # but module-level should be UPPER_SNAKE_CASE

MAX_retries = 3          # inconsistent casing

# GOOD
def get_user(user_id):
    pass

class HttpClient:
    MAX_RETRIES = 3

MAX_RETRIES = 3
```

---

## 7. Comments

- Block comments: full sentences, start with `# ` (capital first word, period at end).
- Inline comments: at least 2 spaces from code, sparingly, only when non-obvious.
- Never restate what the code does — explain *why*.
- Docstrings: use triple double-quotes for all public modules, functions, classes,
  and methods. First line is a short summary. Blank line before extended description.

```python
# BAD — restates the code
x = x + 1  # increment x by 1

# BAD — no space after #
#increment counter
counter += 1

# BAD — inline comment too close to code
result = calculate()# compute the result

# GOOD — explains why, not what
x = x + 1  # compensate for the fence-post in the upstream API

# GOOD — docstring
def get_chunk_size(token_count: int, overlap: int) -> int:
    """Return the effective chunk size after subtracting overlap.

    Args:
        token_count: Total tokens in the source document.
        overlap: Number of tokens shared between adjacent chunks.

    Returns:
        Effective unique tokens per chunk.
    """
    return token_count - overlap
```

Google-style docstring format (preferred over reStructuredText):

```python
# GOOD — Google style
def fetch_user(user_id: int, timeout: float = 5.0) -> dict:
    """Retrieve a user record from the database.

    Args:
        user_id: Primary key of the user.
        timeout: Maximum seconds to wait for the query.

    Returns:
        A dict with keys 'id', 'name', and 'email'.

    Raises:
        ValueError: If user_id is not a positive integer.
        TimeoutError: If the query exceeds timeout seconds.
    """
```

---

## 8. Comparisons

- Use `is` / `is not` to compare with **singletons** (`None`, `True`, `False`).
- Use `==` / `!=` for **value equality**.
- Use `not x` rather than `x == False` or `x is False`.
- Use `isinstance()` rather than `type(x) == SomeType`.
- Prefer `if x not in collection` over `if not x in collection`.

```python
# BAD
if x == None:
    pass

if x is "active":       # identity check on a string
    pass

if x == False:
    pass

if type(x) == int:
    pass

if not x in allowed:    # ambiguous
    pass

# GOOD
if x is None:
    pass

if x == "active":
    pass

if not x:               # or: if x is False — only when bool type matters
    pass

if isinstance(x, int):
    pass

if x not in allowed:
    pass
```

---

## 9. Type Annotations (Google Style addition)

All public functions should have type annotations for parameters and return
values. Use `from __future__ import annotations` for forward references, or
quote them as strings.

```python
# BAD — no annotations on a public function
def process(data, threshold):
    return [x for x in data if x > threshold]

# BAD — annotation on return missing
def get_name(user_id: int):
    return lookup(user_id)

# GOOD
from __future__ import annotations

def process(data: list[float], threshold: float) -> list[float]:
    """Return elements from data that exceed threshold."""
    return [x for x in data if x > threshold]

def get_name(user_id: int) -> str:
    """Return the display name for the given user ID."""
    return lookup(user_id)
```

Use `X | None` (Python 3.10+) or `Optional[X]` for nullable types:

```python
# GOOD
def find_user(user_id: int) -> dict | None:
    ...

# Also acceptable (older codebases)
from typing import Optional
def find_user(user_id: int) -> Optional[dict]:
    ...
```
