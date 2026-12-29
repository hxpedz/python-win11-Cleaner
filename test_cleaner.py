"""Self-check for the deleting logic. Run: python test_cleaner.py"""
import subprocess
import tempfile
from pathlib import Path

import cleaner

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    keep, root = tmp / "keep", tmp / "root"
    keep.mkdir()
    (keep / "precious.txt").write_text("x")
    (root / "a/b").mkdir(parents=True)
    (root / "a/b/junk.txt").write_text("junk")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "link"), str(keep)], check=True, capture_output=True)

    # young files are kept
    cleaner.wipe(root, min_age=3600)
    assert (root / "a/b/junk.txt").exists()

    cleaner.wipe(root)
    assert root.is_dir() and not (root / "a").exists()
    assert (keep / "precious.txt").exists(), "wipe followed a junction"

    (root / "e1/e2").mkdir(parents=True)
    (root / "full").mkdir()
    (root / "full/f").write_text("x")
    (root / ".git/refs").mkdir(parents=True)
    found = [Path(p).relative_to(root).as_posix() for p in cleaner.find_empty(root)]
    assert found == ["e1/e2", "e1"], found

    junk = tmp / "recycle_me"
    junk.mkdir()
    assert cleaner.recycle(junk) and not junk.exists()

names = {"googlechrome", "discord", "obsstudio"}
assert cleaner.is_owned("Discord", names)
assert cleaner.is_owned("Google", names)
assert cleaner.is_owned("obs-studio", names)
assert cleaner.is_owned("Microsoft", set())
assert not cleaner.is_owned("SomeOldGame", names)
print("all checks passed")
