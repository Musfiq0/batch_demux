from pathlib import Path


def preserve_leading_zero_basename(original: str, index: int, padding: int) -> str:
    """Create a new basename with zero-padded index while preserving any original leading zeros in the original numeric tokens when present.

    This function does not strip leading zeros from original; it composes a name using provided padding.
    """
    # original is treated as atomic when not explicitly numeric
    return f"{original}{str(index).zfill(padding)}"


def split_ext_keep(name: str):
    p = Path(name)
    return p.stem, p.suffix
