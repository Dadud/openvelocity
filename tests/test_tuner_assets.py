import pytest

from openvelocity import tuner_assets


def test_selects_only_exact_rmd_entries():
    items = list(tuner_assets.RESOURCE_NAMES.items())
    entries = [(name, b'test') for name, _ in items] + [('other/DGUS.bin', b'ignored')]
    assert tuner_assets.select_assets(entries) == {name: b'test' for _, name in items}
    with pytest.raises(ValueError, match='duplicate'):
        tuner_assets.select_assets(entries + entries[:1])
    with pytest.raises(ValueError, match='missing'):
        tuner_assets.select_assets(entries[1:])
