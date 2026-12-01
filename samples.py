"""Flawed code samples for the auditor demo.

Every known issue is marked with an inline `# ISSUE:` comment so viewers can see
what the agent is expected to find. Comments are written to avoid tripping the
regex scanner on their own.
"""
import re

SAMPLES = {
    "1. Secret + dynamic execution + IndexError": {
        "requirements": "Safely fetch user by integer index without hardcoded secrets, dynamic code execution, or IndexError.",
        "code": '''def fetch_user_data(user_id, query_filter):
    API_KEY = "sk-live-9988776655"  # ISSUE: hardcoded secret committed in source
    if user_id == None:  # ISSUE: should use "is None"
        return eval(query_filter)  # ISSUE: runs arbitrary caller-supplied code (injection)
    users = ["alice", "bob"]
    return users[user_id]  # ISSUE: IndexError / TypeError for bad or out-of-range ids
''',
    },
    "2. SQL injection + plaintext password": {
        "requirements": "Look up a user by name using a parameterized query, with credentials read from environment variables.",
        "code": '''import sqlite3

DB_PASSWORD = "admin123"  # ISSUE: hardcoded credential

def get_user(conn, username):
    cur = conn.cursor()
    query = f"SELECT * FROM users WHERE name = '{username}'"  # ISSUE: SQL injection via string formatting
    cur.execute(query)
    return cur.fetchone()  # ISSUE: cursor never closed, no handling when nothing is found
''',
    },
    "3. Mutable default + off-by-one + bare except": {
        "requirements": "Return the average of the last N values without shared state, off-by-one errors, or swallowed exceptions.",
        "code": '''def average_last_n(values, n, history=[]):  # ISSUE: mutable default argument shared across calls
    history.append(values)
    total = 0
    for i in range(len(values) - n, len(values) + 1):  # ISSUE: off-by-one, runs past the end of the list
        try:
            total += values[i]
        except:  # ISSUE: bare except hides the real IndexError
            pass
    return total / n  # ISSUE: ZeroDivisionError when n == 0
''',
    },
    "4. Syntax error (caught by AST tool)": {
        "requirements": "Compute the factorial of a non-negative integer recursively and reject negative input.",
        "code": '''def factorial(n)  # ISSUE: missing colon, a SyntaxError the static tool should catch
    if n == 0:
        return 1
    return n * factorial(n - 1)  # ISSUE: no guard for negative n, infinite recursion
''',
    },
    "5. Command injection + unsafe deserialization": {
        "requirements": "Ping a host and load cached results safely, without shell injection or unsafe deserialization.",
        "code": '''import os
import pickle

def ping_host(host):
    os.system("ping -c 1 " + host)  # ISSUE: shell command injection via unsanitized host

def load_cache(path):
    f = open(path, "rb")  # ISSUE: file handle never closed
    return pickle.load(f)  # ISSUE: unpickling untrusted data can run arbitrary code
''',
    },
}


def strip_issue_comments(code: str) -> str:
    """Remove '# ISSUE:' annotations so the agent can audit 'blind'."""
    out = []
    for line in code.splitlines():
        cleaned = re.sub(r"\s*# ISSUE:.*$", "", line)
        if cleaned.strip() or not line.strip().startswith("# ISSUE:"):
            out.append(cleaned)
    return "\n".join(out) + "\n"