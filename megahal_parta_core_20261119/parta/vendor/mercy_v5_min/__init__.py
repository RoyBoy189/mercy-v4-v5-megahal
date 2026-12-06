"""Sub-package of the vendored events.py and contracts.py (BUILD_SPEC S20.3).

events.py does `from .contracts import ...`, so the two files sit in one package. This
file is stage-2 code, not a vendored file. Load the two modules with parta.vendor.load.
"""
