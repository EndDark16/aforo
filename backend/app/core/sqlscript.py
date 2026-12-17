"""Split a multi-statement SQL script into single statements.

asyncpg prepares every statement, and a prepared statement cannot contain more than
one command, so migrations run scripts statement by statement. Dollar-quoted bodies
(``$$ ... $$``) and single-quoted strings are respected.
"""

from __future__ import annotations


def split_sql(script: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    in_dollar = False
    in_quote = False
    i = 0
    n = len(script)
    while i < n:
        ch = script[i]
        if not in_quote and script.startswith("$$", i):
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        if not in_dollar and ch == "'":
            in_quote = not in_quote
        if not in_dollar and not in_quote and script.startswith("--", i):
            end = script.find("\n", i)
            i = n if end == -1 else end
            continue
        if ch == ";" and not in_dollar and not in_quote:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements
