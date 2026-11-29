"""dupehunt: find and clean up duplicate files."""
from .core import find_duplicates, DuplicateGroup

__version__ = "0.1.0"
__all__ = ["find_duplicates", "DuplicateGroup", "__version__"]
