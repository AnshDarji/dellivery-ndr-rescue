import pytest

from ndr_agent.digipin import digipin
from ndr_agent.privacy import mask
from ndr_agent.understand import parse_address


def test_matches_the_examples_india_post_publishes():
    assert digipin(13.11179621, 80.20264269) == "4T396F42L7"
    assert digipin(28.622788, 77.213033).startswith("39J49LL8")  # Dak Bhawan, New Delhi


def test_neighbours_share_most_of_the_code_and_abroad_is_refused():
    assert digipin(19.0760, 72.8777)[:7] == digipin(19.0761, 72.8778)[:7]
    with pytest.raises(ValueError):
        digipin(51.5, -0.12)


@pytest.mark.parametrize("text", ["DIGIPIN 4T396F42L7", "my digipin: 4T3-96F-42L7", "digipin is near, DIGIPIN 4t396f42l7"])
def test_is_read_as_the_place_and_never_as_a_pincode(text):
    a = parse_address(text)
    assert a.digipin == "4T396F42L7" and a.pincode is None and a.bad_pincode is None
    assert "4T396F42L7" not in mask(text).upper()
