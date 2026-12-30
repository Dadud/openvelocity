import pytest

from openvelocity.xwchc import decode


@pytest.mark.parametrize("word, expected", [
    (0x314a, ("lhu", 10, 10, 36)),   # observed rim helper, file 0x5888
    (0x30c0, ("lbu", 8, 9, 5)),     # binutils proposal test vectors
    (0x24a2, ("lhu", 8, 9, 10)),
    (0x8790, ("lbu", 12, 2, 15)),
    (0x87b0, ("lhu", 12, 2, 30)),
    (0xa4a2, ("sh", 8, 9, 10)),
    (0xa000, ("sb", 8, 8, 0)),
    (0x87d0, ("sb", 12, 2, 15)),
    (0x87f0, ("sh", 12, 2, 30)),
    (0x8082, None),
])
def test_context_specific_decode(word, expected):
    assert decode(word) == expected
