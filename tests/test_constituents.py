import pytest

from quantlab.data.base import DataError
from quantlab.data.constituents import get_constituents

CSV = "Company Name,Industry,Symbol,Series,ISIN Code\nAcme Ltd,X,ACME,EQ,INE1\nBeta Ltd,Y,BETA,EQ,INE2\n"


def test_parses_symbols_and_caches_dated_copy(tmp_path):
    calls = []
    fetch = lambda url: (calls.append(url), CSV)[1]
    a = get_constituents("nifty100", tmp_path, fetch=fetch, today="2026-12-11")
    b = get_constituents("nifty100", tmp_path, fetch=fetch, today="2026-12-11")
    assert a == b == ["ACME", "BETA"]
    assert len(calls) == 1
    assert (tmp_path / "constituents_nifty100_2026-12-11.csv").exists()


def test_unknown_index_rejected(tmp_path):
    with pytest.raises(DataError):
        get_constituents("nifty999", tmp_path, fetch=lambda u: CSV, today="2026-12-11")


def test_bad_csv_raises_and_caches_nothing(tmp_path):
    with pytest.raises(DataError):
        get_constituents("nifty100", tmp_path, fetch=lambda u: "<html>blocked</html>", today="2026-12-11")
    assert list(tmp_path.iterdir()) == []
