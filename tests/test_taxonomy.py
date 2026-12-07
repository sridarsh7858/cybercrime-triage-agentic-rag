import sys
from pathlib import Path

from app import taxonomy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from i4c_taxonomy import REAL_MAP  # noqa: E402


def test_menu_matches_dataset_labels():
    """The LLM menu and the dataset labels must be exactly the same 29 ids."""
    assert set(taxonomy.LABEL_IDS) == set(REAL_MAP.values())
    assert len(taxonomy.LABEL_IDS) == 29


def test_categories_cover_every_label():
    assert {taxonomy.cat_of(l) for l in taxonomy.LABEL_IDS} == set(taxonomy.CATEGORIES)
    assert len(taxonomy.CATEGORIES) == 13


def test_catch_all_is_last_and_descriptions_are_one_line():
    assert taxonomy.LABEL_IDS[-1] == taxonomy.CATCH_ALL
    for desc in list(taxonomy.LABELS.values()) + list(taxonomy.CATEGORIES.values()):
        assert "\n" not in desc and 20 < len(desc) < 260


def test_subs_of():
    assert len(taxonomy.subs_of("financial_fraud")) == 7
    assert taxonomy.subs_of("ransomware") == ["ransomware/general"]
