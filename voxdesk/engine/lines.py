"""The two phone lines and contact matching."""
import re

from . import phonelink as pl
from . import whatsapp as wa

LINES = {
    "whatsapp": {"active": lambda: wa.in_call(), "hang_up": lambda: wa.end_call()},
    "cellular": {"active": lambda: pl.in_call(), "hang_up": lambda: pl.end_call()},
}


def same_number(a, b):
    da, db = re.sub(r"\D", "", a or ""), re.sub(r"\D", "", b or "")
    return bool(da and db) and da[-8:] == db[-8:]


def find_contact(cfg, number=None, wa_name=None):
    for c in cfg.get("contacts", []):
        if number and same_number(c.get("number", ""), number):
            return c
        if wa_name:
            names = [c.get("wa_name", ""), c.get("name", "")]
            if any(n and n.strip().lower() == wa_name.strip().lower() for n in names):
                return c
    return None


def should_take(cfg, contact):
    mode = cfg["inbound"]["mode"]
    return mode == "all" or (mode == "listed" and contact is not None)
