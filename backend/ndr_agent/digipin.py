"""DIGIPIN: India Post's own address grid. It turns a place into 10 letters and digits, about 4 by 4 metres.

This is the published method (github.com/INDIAPOST-gov/digipin, Apache 2.0): India is cut into 16 squares,
the right square again into 16, ten times over. No map service or AI company learns the place.
"""

import re

GRID = ("FC98", "J327", "K456", "LMPT")
SOUTH, NORTH, WEST, EAST = 2.5, 38.5, 63.5, 99.5
LETTERS = "2-9CFJKLMPT"
WRITTEN = re.compile(rf"digi ?pin[:\s-]*([{LETTERS}]{{3}}-?[{LETTERS}]{{3}}-?[{LETTERS}]{{4}})(?!\w)", re.I)


def digipin(lat: float, lon: float) -> str:
    if not (SOUTH <= lat <= NORTH and WEST <= lon <= EAST):
        raise ValueError("outside India")
    south, west, size, code = SOUTH, WEST, NORTH - SOUTH, ""
    for _ in range(10):
        size /= 4
        up, right = min(int((lat - south) / size), 3), min(int((lon - west) / size), 3)
        code += GRID[3 - up][right]
        south, west = south + up * size, west + right * size
    return code
