# Common Python Bug Patterns

A reference for the logic reviewer agent. Each pattern includes a description,
a buggy example, and the correct fix.

---

## 1. Mutable Default Arguments

Default argument values are evaluated once at function definition time, not on
each call. Using a mutable object (list, dict, set) as a default causes it to
be shared across all calls.

```python
# BUG
def append_item(item, items=[]):
    items.append(item)
    return items

append_item(1)  # [1]
append_item(2)  # [1, 2]  ← unexpected, shares state across calls
```

```python
# FIX
def append_item(item, items=None):
    if items is None:
        items = []
    items.append(item)
    return items
```

---

## 2. Late-Binding Closures

Variables in a closure are looked up at call time, not at definition time.
In a loop, all closures end up referencing the final value of the loop variable.

```python
# BUG
funcs = [lambda: i for i in range(5)]
print(funcs[0]())  # 4, not 0
print(funcs[2]())  # 4, not 2
```

```python
# FIX — capture the value at definition time with a default argument
funcs = [lambda i=i: i for i in range(5)]
print(funcs[0]())  # 0
print(funcs[2]())  # 2
```

---

## 3. Modifying a List While Iterating

Removing or inserting elements during iteration shifts indices, causing items
to be skipped or visited twice without raising an error.

```python
# BUG
numbers = [1, 2, 3, 4, 5]
for n in numbers:
    if n % 2 == 0:
        numbers.remove(n)
# Result: [1, 3, 5] looks right here, but fails for consecutive evens:
numbers = [1, 2, 4, 5]
for n in numbers:
    if n % 2 == 0:
        numbers.remove(n)
# Result: [1, 4, 5]  ← 4 was skipped
```

```python
# FIX — iterate over a copy, or build a new list
numbers = [1, 2, 4, 5]
numbers = [n for n in numbers if n % 2 != 0]  # [1, 5]
```

---

## 4. Off-by-One in Ranges and Slices

`range(n)` produces 0 through n-1. Fencepost errors are common when
converting 1-indexed logic or when slicing.

```python
# BUG — processes one too few items
items = ["a", "b", "c", "d"]
for i in range(len(items) - 1):   # misses last element
    print(items[i])

# BUG — slice excludes intended last element
first_three = items[0:2]  # ["a", "b"], not ["a", "b", "c"]
```

```python
# FIX
for i in range(len(items)):        # or simply: for item in items
    print(items[i])

first_three = items[0:3]           # ["a", "b", "c"]
```

---

## 5. Bare `except` Clause

`except:` with no exception type catches everything, including
`KeyboardInterrupt`, `SystemExit`, and `GeneratorExit`. This can make a
program impossible to interrupt and hides unrelated bugs.

```python
# BUG
try:
    result = int(user_input)
except:
    result = 0   # also catches Ctrl-C, MemoryError, etc.
```

```python
# FIX — catch only what you expect
try:
    result = int(user_input)
except ValueError:
    result = 0
```

---

## 6. Exception Swallowing

Catching an exception and doing nothing (or only logging a generic message)
hides bugs. The program continues in a broken state without any indication of
what went wrong.

```python
# BUG
try:
    data = load_config("config.yaml")
except Exception:
    pass   # config is now None; downstream code will fail mysteriously
```

```python
# FIX — at minimum, log with the traceback
import logging

try:
    data = load_config("config.yaml")
except Exception:
    logging.exception("Failed to load config; using defaults")
    data = {}
```

---

## 7. `==` None Instead of `is None`

`==` calls `__eq__`, which can be overridden by custom classes to return
unexpected results. The idiomatic and reliable way to test for `None` is
with the identity operator `is`.

```python
# BUG
def process(value):
    if value == None:   # fragile; custom __eq__ can break this
        return "empty"
    return str(value)
```

```python
# FIX
def process(value):
    if value is None:
        return "empty"
    return str(value)
```

---

## 8. Using `is` for Value Equality

`is` tests object identity, not equality. CPython caches small integers
(-5 to 256) and interned strings, making `is` appear to work for them in
the REPL, but this is an implementation detail that breaks in general.

```python
# BUG
x = 1000
y = 1000
if x is y:          # may be False even though x == y
    print("equal")

status = get_status()
if status is "active":  # SyntaxWarning in 3.8+, semantically wrong
    ...
```

```python
# FIX
if x == y:
    print("equal")

if status == "active":
    ...
```

---

## 9. Shallow Copy Confusion

Assignment (`b = a`) makes both names point to the same object.
`list.copy()` and `dict.copy()` create a shallow copy — nested objects are
still shared. Use `copy.deepcopy()` when the structure contains nested
mutables.

```python
# BUG — alias, not copy
original = [1, [2, 3]]
alias = original
alias[0] = 99
print(original)   # [99, [2, 3]]  ← original mutated

# BUG — shallow copy still shares nested list
shallow = original.copy()
shallow[1].append(4)
print(original)   # [99, [2, 3, 4]]  ← nested object mutated
```

```python
# FIX
import copy

deep = copy.deepcopy(original)
deep[1].append(99)
print(original)   # unchanged
```

---

## 10. String Concatenation in a Loop

Strings are immutable; `+=` in a loop creates a new object on every iteration,
giving O(n²) time and memory behaviour. Use `str.join()` or a list buffer.

```python
# BUG
result = ""
for word in words:
    result += word + " "   # O(n²) allocations
```

```python
# FIX
result = " ".join(words)   # single allocation, O(n)
```

---

## 11. Not Using Context Managers for Files

Opening a file without a `with` statement means the handle is not closed if an
exception is raised before an explicit `close()` call, leaking file descriptors.

```python
# BUG
f = open("data.txt")
data = f.read()
process(data)   # if this raises, f.close() is never called
f.close()
```

```python
# FIX
with open("data.txt") as f:
    data = f.read()
process(data)   # file is always closed when the with block exits
```

---

## 12. Type Coercion Surprises in Comparisons

Python's `==` does not coerce across most types, but `bool` is a subclass of
`int`, leading to non-obvious truths: `True == 1`, `False == 0`. This can
cause incorrect branching and silent query bugs.

```python
# BUG
flag = True
if flag == 1:           # True — but conflates bool and int semantics
    run_once()

counts = {True: "yes", 1: "one"}
print(counts)           # {True: "one"} — True and 1 are the same key
```

```python
# FIX — test type explicitly when it matters
if flag is True:        # strict identity check
    run_once()

if isinstance(flag, bool) and flag:
    run_once()
```

---

## 13. Floating-Point Equality

Floating-point arithmetic is inexact. Direct `==` comparison produces false
negatives for values that are mathematically equal.

```python
# BUG
total = 0.1 + 0.2
if total == 0.3:        # False — total is 0.30000000000000004
    print("correct")
```

```python
# FIX
import math

if math.isclose(total, 0.3, rel_tol=1e-9):
    print("correct")
```

---

## 14. Class Attribute vs Instance Attribute

A mutable class attribute is shared across all instances. Mutating it via
`self` affects every instance, which is almost never intended.

```python
# BUG
class Cart:
    items = []           # shared across all Cart instances

    def add(self, item):
        self.items.append(item)   # mutates the class-level list

c1 = Cart()
c2 = Cart()
c1.add("apple")
print(c2.items)   # ["apple"]  ← c2 is polluted by c1's mutation
```

```python
# FIX — initialise mutable state in __init__
class Cart:
    def __init__(self):
        self.items = []

    def add(self, item):
        self.items.append(item)
```

---

## 15. Unguarded `dict` Key Access

Accessing a missing key with `d[key]` raises `KeyError`. Use `.get()` with a
default, or `collections.defaultdict`, to handle absent keys gracefully.

```python
# BUG
config = {"host": "localhost"}
port = config["port"]   # KeyError: 'port'
```

```python
# FIX
port = config.get("port", 8000)   # returns 8000 if key absent

# or guard explicitly
if "port" in config:
    port = config["port"]
else:
    port = 8000
```

---

## 16. Implicit `None` Return in a Branching Function

If a function lacks a `return` statement in some branches, it returns `None`
implicitly. Callers that don't check for `None` get `AttributeError` or silent
incorrect behaviour.

```python
# BUG
def get_user(user_id):
    if user_id > 0:
        return {"id": user_id, "name": "Alice"}
    # falls through and returns None if user_id <= 0

user = get_user(-1)
print(user["name"])   # TypeError: 'NoneType' object is not subscriptable
```

```python
# FIX — handle every branch explicitly
def get_user(user_id):
    if user_id > 0:
        return {"id": user_id, "name": "Alice"}
    raise ValueError(f"Invalid user_id: {user_id}")
    # or return a sentinel: return None — and document it
```

---

## 17. Missing `global` Declaration

Assigning to a name inside a function creates a local variable, shadowing any
module-level variable with the same name. Reading before assigning raises
`UnboundLocalError`.

```python
# BUG
count = 0

def increment():
    count += 1   # UnboundLocalError: referenced before assignment
                 # Python treats count as local because of the assignment

increment()
```

```python
# FIX — declare intent explicitly, or avoid global state
count = 0

def increment():
    global count
    count += 1

# Better: encapsulate state in a class or return the new value
def increment(count):
    return count + 1
```

---

## 18. Comparing with `not in` vs Negated `in`

`if not x in collection` is functionally correct but visually ambiguous — it
can be read as `if (not x) in collection`. PEP 8 recommends `if x not in
collection` for clarity.

```python
# BUG (ambiguous intent)
allowed = {"read", "write"}
if not action in allowed:
    raise PermissionError(action)
```

```python
# FIX
if action not in allowed:
    raise PermissionError(action)
```
