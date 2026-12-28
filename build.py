#!/usr/bin/env python3
"""Pack everything into one file, atb.pyz, that runs with any Python 3.6 or newer."""
import os
import shutil
import tempfile
import zipapp

here = os.path.dirname(os.path.abspath(__file__))
with tempfile.TemporaryDirectory() as tmp:
    shutil.copytree(os.path.join(here, "atb"), os.path.join(tmp, "atb"),
                    ignore=shutil.ignore_patterns("__pycache__", ".*"))
    os.makedirs(os.path.join(here, "dist"), exist_ok=True)
    out = os.path.join(here, "dist", "atb.pyz")
    with open(os.path.join(tmp, "__main__.py"), "w") as fh:
        fh.write("import sys\nfrom atb.cli import main\nsys.exit(main())\n")
    zipapp.create_archive(tmp, out, interpreter="/usr/bin/env python3")
print(out, os.path.getsize(out), "bytes")
