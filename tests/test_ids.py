import pytest

from preprint_drift.ids import parse_id


@pytest.mark.parametrize("text,base,ver", [
    ("2611.34924", "2611.34924", None),
    ("2611.34924v3", "2611.34924", 3),
    ("arXiv:2611.34924", "2611.34924", None),
    ("0704.0001", "0704.0001", None),
    ("hep-th/9901001", "hep-th/9901001", None),
    ("hep-th/9901001v2", "hep-th/9901001", 2),
    ("math.GT/0309136", "math.GT/0309136", None),
    ("https://arxiv.org/abs/2611.34924", "2611.34924", None),
    ("https://arxiv.org/abs/2611.34924v2", "2611.34924", 2),
    ("http://export.arxiv.org/abs/2611.34924v1", "2611.34924", 1),
    ("https://arxiv.org/pdf/2611.34924v2.pdf", "2611.34924", 2),
    ("https://arxiv.org/pdf/2611.34924", "2611.34924", None),
    ("https://arxiv.org/html/2611.34924v1", "2611.34924", 1),
    ("https://arxiv.org/abs/hep-th/9901001v1", "hep-th/9901001", 1),
    ("  https://arxiv.org/abs/2611.34924?context=hep-th ", "2611.34924", None),
])
def test_parse_ok(text, base, ver):
    aid = parse_id(text)
    assert (aid.base, aid.version) == (base, ver)


@pytest.mark.parametrize("bad", ["", "hello", "2611.349", "26111.34924", "https://example.com/abs/2611.34924",
                                 "2611.34924x2", "hep-th/99010"])
def test_parse_bad(bad):
    with pytest.raises(ValueError):
        parse_id(bad)


def test_str_and_safe():
    aid = parse_id("hep-th/9901001v2")
    assert str(aid) == "hep-th/9901001v2" and aid.safe == "hep-th_9901001"
    assert str(parse_id("2611.34924")) == "2611.34924"
