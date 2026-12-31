"""Deterministic verdict. The model never changes it."""
from math import asin, cos, radians, sin, sqrt

MISMATCH_M = 500          # same value as PHOTO_PIN_MISMATCH_M
DUPLICATE_BITS = 4        # hamming distance at or below this = same photo (tune on real photos)


def distance_m(a, b) -> float:
    la1, lo1, la2, lo2 = map(radians, (*a, *b))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(h))


def judge(e: dict):
    reasons = []
    before, after = e.get("before_hash"), e.get("after_hash")
    if e.get("confirmation") == "DISPUTED":
        reasons.append("CITIZEN_DISPUTED")
    if before and after and bin(int(before, 16) ^ int(after, 16)).count("1") <= DUPLICATE_BITS:
        reasons.append("DUPLICATE_PHOTO")
    if e.get("pin") and e.get("after_location") and distance_m(e["pin"], e["after_location"]) > MISMATCH_M:
        reasons.append("LOCATION_MISMATCH")
    if e.get("before_label") and e.get("after_label") and e["before_label"] != e["after_label"]:
        reasons.append("SCENE_MISMATCH")
    if reasons:
        return "SUSPICIOUS", reasons
    if not after:
        return "INSUFFICIENT", ["NO_AFTER_PHOTO"]
    if not before:
        return "INSUFFICIENT", ["NO_BEFORE_PHOTO"]
    if not (e.get("pin") and e.get("after_location")):
        return "INSUFFICIENT", ["NO_LOCATION"]
    return "CONSISTENT", []
