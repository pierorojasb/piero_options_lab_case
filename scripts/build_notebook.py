"""Rebuild valuation_option_lab.ipynb = pristine course notebook (cells untouched) + Part II extension."""
import json, re, copy, nbformat
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
nb = nbformat.read(ROOT/"original/valuation_option_lab_original.ipynb", as_version=4)
src = (ROOT/"scripts/module5_extension.py").read_text()
for blk in re.split(r"^# %%", src, flags=re.M)[1:]:
    first, _, body = blk.partition("\n")
    if first.strip().startswith("[markdown]"):
        text = "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in body.strip("\n").split("\n"))
        nb.cells.append(nbformat.v4.new_markdown_cell(text))
    else:
        nb.cells.append(nbformat.v4.new_code_cell(body.strip("\n")))
nbformat.write(nb, ROOT/"valuation_option_lab.ipynb")
print("cells:", len(nb.cells))
