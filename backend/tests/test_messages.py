import re

from ndr_agent.messages import PROMISE_WORDS, all_templates


def test_templates_never_mention_refunds_or_discounts():
    assert not [t for t in all_templates() if PROMISE_WORDS.search(t[2])]


def test_every_language_uses_the_same_fields():
    fields = {}
    for name, _, text in all_templates():
        fields.setdefault(name, set()).add(frozenset(re.findall(r"{(\w+)}", text)))
    assert {n for n, f in fields.items() if len(f) > 1} == set()
