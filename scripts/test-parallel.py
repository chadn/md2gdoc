#!/usr/bin/env python3
"""Run the test suite one test class a process, on every core: `python3 scripts/test-parallel.py`.

The same tests as `python3 -m unittest discover -s tests -p 'test_*.py'`, in less time. Exit 0 only when
every class passes and the count of tests run is printed; a failing class prints its own output.
"""
import concurrent.futures
import os
import re
import subprocess
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def classes():
    """Every test class of the suite, as `module.Class`, in the order discovery gives them."""
    seen = []

    def walk(suite):
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            else:
                name = f"{type(item).__module__}.{type(item).__qualname__}"
                if name not in seen:
                    seen.append(name)

    walk(unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), pattern="test_*.py"))
    return seen


def run(name):
    """One class in a process of its own: (name, exit code, tests run, seconds, output)."""
    start = time.time()
    done = subprocess.run([sys.executable, "-m", "unittest", name], cwd=os.path.join(ROOT, "tests"),
                          capture_output=True, text=True)
    out = done.stdout + done.stderr
    ran = re.search(r"^Ran (\d+) tests?", out, re.M)
    return name, done.returncode, int(ran.group(1)) if ran else 0, time.time() - start, out


def main():
    start = time.time()
    names = classes()
    if any(name.startswith("unittest.loader") for name in names):
        print("a test module failed to load; run the plain discover command to see why")
        return 1
    with concurrent.futures.ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        results = list(pool.map(run, names))
    failed = [r for r in results if r[1] != 0]
    for name, _, _, _, out in failed:
        print(f"FAILED {name}\n{out}")
    slow = sorted(results, key=lambda r: -r[3])[:5]
    print("slowest: " + ", ".join(f"{name.split('.', 1)[1]} {seconds:.0f}s" for name, _, _, seconds, _ in slow))
    print(f"Ran {sum(r[2] for r in results)} tests of {len(names)} classes in {time.time() - start:.0f}s: "
          + ("OK" if not failed else f"{len(failed)} classes FAILED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
