"""Exclude the entire reserved-name grammar without opening private cases or names."""
from seal_name_corpus import FAMILY, GIVEN

INITIAL=frozenset(FAMILY)
REST=frozenset(GIVEN)


def possible_reserved(text):
    return any(a in INITIAL and b in REST and c in REST for a,b,c in zip(text,text[1:],text[2:]))
