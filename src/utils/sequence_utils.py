import re
from typing import List


def generate_sequential_names(basename: str, count: int, padding: int = 2) -> List[str]:
    """Generate sequential basenames like basename01, basename02 preserving basename as atomic.

    padding controls zero-padding width.
    """
    out = []
    for i in range(1, count + 1):
        out.append(f"{basename}{str(i).zfill(padding)}")
    return out
