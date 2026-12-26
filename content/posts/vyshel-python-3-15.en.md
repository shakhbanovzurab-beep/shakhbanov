---
title: "Python 3.15 is out: lazy imports, frozendict and UTF-8 by default"
slug: python-3-15-released
post: vyshel-python-3-15
locale: en
lead: "Python 3.15.0 shipped on 9 October 2026 with lazy imports, a built-in frozendict, UTF-8 as the default encoding and the Tachyon profiler."
seo_title: "Python 3.15 released: lazy imports and frozendict"
seo_description: "Python 3.15.0 shipped on 9 October 2026. What's new: lazy import, frozendict, sentinel, UTF-8 by default, a 7–12% faster JIT and support until 2031."
seo_keywords: "python 3.15, python 3.15 release, what's new in python 3.15, lazy import, frozendict, pep 810, pep 814"
og_title: "Python 3.15 is out"
og_description: "Lazy imports, frozendict, UTF-8 by default and the Tachyon profiler: the essentials of the new release."
updated: 2026-10-12
---

## In short

- Python 3.15.0 was released on 9 October 2026.
- The headline features are `lazy import` (PEP 810) and a built-in immutable mapping, `frozendict` (PEP 814).
- UTF-8 is now the default encoding on every platform (PEP 686).
- Bugfix releases continue for two years, security fixes until about October 2031.

## What was released

Python 3.15.0 is the new major version of the language, released on 9 October 2026. The release team was Hugo van Kemenade, Ned Deily and Steve Dower, with van Kemenade as release manager for both 3.14 and 3.15. The team counts 5,643 commits from 1,012 contributors in this version.

## What changed in the language

### Lazy imports with lazy import (PEP 810)

The `lazy` keyword defers loading a module until the name is first used. Python binds a lightweight proxy instead, and the real import happens on first access. Programs that import heavy libraries up front, just in case, start faster.

```python
lazy import json
lazy from pathlib import Path

print("Starting up...")  # json and pathlib are not loaded yet

data = json.loads('{"key": "value"}')  # json is loaded here
```

### frozendict and sentinel (PEP 814, PEP 661)

`frozendict` is a built-in mapping that cannot change after creation. It is not a subclass of `dict`, it is hashable when all its keys and values are hashable, and it keeps insertion order while ignoring order in comparisons. A `frozendict` with hashable contents can therefore serve as a dictionary key or a set member.

The new built-in `sentinel` type creates unique marker values, for example for "argument not passed" when `None` is a valid input.

### Unpacking in comprehensions (PEP 798)

List, set and dictionary comprehensions now accept `*` and `**` unpacking:

```python
lists = [[1, 2], [3, 4], [5]]
[*L for L in lists]  # [1, 2, 3, 4, 5]
```

## UTF-8 by default: what to check in your code

Starting with 3.15, Python uses UTF-8 as its default encoding regardless of system settings (PEP 686). Calling `open("file.txt")` without an `encoding` argument now reads and writes UTF-8 on Windows too. Code that relied on the locale encoding can restore the old behaviour with `PYTHONUTF8=0` or the `-X utf8=0` flag.

## How much faster Python 3.15 is

The experimental JIT compiler was reworked substantially. According to the release team, it delivers a 7–8% geometric-mean speedup on x86-64 Linux over the standard interpreter and 11–12% on AArch64 macOS over the tail-calling interpreter. The official 64-bit Windows binaries now use the tail-calling interpreter, and the macOS installers include free-threading support by default.

## The new Tachyon profiler

Python's profiling tools now live in a single `profiling` package (PEP 799). It adds Tachyon, a statistical sampling profiler available as `profiling.sampling`. Tachyon attaches to a running process without code changes or a restart and samples at up to 1,000,000 Hz. The old `profile` module is deprecated and will be removed in Python 3.17.

## How long Python 3.15 will be supported

Under the release schedule (PEP 790), 3.15 gets bugfix releases roughly every two months for two years. Source-only security releases follow for three more years, until about October 2031.

## Sources

- [Python 3.15.0 (final) is here! — Python Insider, 9 October 2026](https://blog.python.org/2026/10/python-3150-final-is-here/) (accessed 12 October 2026)
- [What’s new in Python 3.15 — Python documentation](https://docs.python.org/3/whatsnew/3.15.html) (accessed 12 October 2026)
- [PEP 790 — Python 3.15 Release Schedule](https://peps.python.org/pep-0790/) (accessed 12 October 2026)
