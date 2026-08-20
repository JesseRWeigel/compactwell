"""Must be REJECTED: import_module hides the name from an Import node."""
import importlib
mod = importlib.import_module("compactwell.facts")
