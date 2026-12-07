import pytest

from conftest import AX, EX, FakeClock, FakeWeb, abs_page, fx, make_pdf
from preprint_drift import fetch
from preprint_drift.fetch import FetchError, Fetcher, parse_history
from preprint_drift.ids import parse_id

AID = parse_id("2601.00001")


def test_parse_history_dates_and_sizes():
    v = parse_history(fx("abs_v3.html").decode())
    assert [(x.version, x.date[:10], x.size) for x in v] == [
        (1, "2026-11-02", "100 KB"), (2, "2026-11-09", "98 KB"), (3, "2026-11-16", "99 KB")]


def test_user_agent_names_tool_and_repo(web3):
    f = Fetcher(use_cache=False, http_get=web3, sleep=lambda s: None)
    f.list_versions(AID)
    ua = web3.last_headers["User-Agent"]
    assert "preprint-drift/" in ua and "https://" in ua


def test_politeness_three_seconds_between_requests(web3):
    clock = FakeClock()
    times = []
    orig = web3.__call__

    def spy(url, headers, timeout):
        times.append(clock.now())
        return orig(url, headers, timeout)

    f = Fetcher(use_cache=False, http_get=spy, sleep=clock.sleep, clock=clock.now)
    for info in f.list_versions(AID):
        f.get_version(AID, info)
    assert len(times) == f.requests >= 7
    assert all(b - a >= fetch.MIN_INTERVAL for a, b in zip(times, times[1:]))
    assert clock.sleeps and all(s >= 0 for s in clock.sleeps)


def test_retries_with_backoff_then_succeeds():
    clock, state = FakeClock(), {"n": 0}

    def flaky(url, headers, timeout):
        state["n"] += 1
        return (503, b"") if state["n"] <= 2 else (200, fx("abs_v1.html"))

    f = Fetcher(use_cache=False, http_get=flaky, sleep=clock.sleep, clock=clock.now)
    assert f.list_versions(AID)
    assert state["n"] == 4        # export: 503, 503, 200; then the main site is asked as well
    assert 5 in clock.sleeps and 10 in clock.sleeps


def test_gives_up_after_three_retries():
    clock, state = FakeClock(), {"n": 0}

    def always_429(url, headers, timeout):
        state["n"] += 1
        return 429, b""

    f = Fetcher(use_cache=False, http_get=always_429, sleep=clock.sleep, clock=clock.now)
    with pytest.raises(FetchError, match="giving up"):
        f.get_version(AID, fetch.VersionInfo(1, "2026-11-02", "1 KB"))
    assert state["n"] == 1 + fetch.MAX_RETRIES
    # for the version list both hosts are tried, then the error says the list could not be read
    state["n"] = 0
    with pytest.raises(FetchError, match="submission history"):
        f.list_versions(AID)
    assert state["n"] == 2 * (1 + fetch.MAX_RETRIES)


def test_network_error_is_retried():
    clock, state = FakeClock(), {"n": 0}

    def boom(url, headers, timeout):
        state["n"] += 1
        if state["n"] == 1:
            raise ConnectionError("reset")
        return 200, fx("abs_v1.html")

    assert Fetcher(use_cache=False, http_get=boom, sleep=clock.sleep, clock=clock.now).list_versions(AID)


def test_stale_export_mirror_loses_to_longer_list_on_main_site():
    """Seen live: export.arxiv.org listed only v1 while arxiv.org listed v1-v3."""
    web = FakeWeb({f"{EX}/abs/2601.00001": (200, fx("abs_single.html").replace(b"2601.00002", b"2601.00001")),
                   f"{AX}/abs/2601.00001": (200, fx("abs_v3.html"))})
    f = Fetcher(use_cache=False, http_get=web, sleep=lambda s: None)
    assert [v.version for v in f.list_versions(AID)] == [1, 2, 3]
    # one host down (503 after retries) is fine as long as the other answers
    web2 = FakeWeb({f"{EX}/abs/2601.00001": (200, fx("abs_v3.html")), f"{AX}/abs/2601.00001": (503, b"")})
    f2 = Fetcher(use_cache=False, http_get=web2, sleep=lambda s: None)
    assert len(f2.list_versions(AID)) == 3


def test_export_host_first_then_main_mirror():
    web = FakeWeb({f"{AX}/abs/2601.00001": (200, fx("abs_v3.html"))})  # export 404s
    f = Fetcher(use_cache=False, http_get=web, sleep=lambda s: None)
    assert len(f.list_versions(AID)) == 3
    assert web.calls[0].startswith(EX) and web.calls[1].startswith(AX)


def test_unknown_id_is_a_clean_error():
    f = Fetcher(use_cache=False, http_get=FakeWeb({}), sleep=lambda s: None)
    with pytest.raises(FetchError, match="submission history"):
        f.list_versions(AID)


def test_cache_then_offline_roundtrip(web3, tmp_path):
    f1 = Fetcher(cache_dir=tmp_path, http_get=web3, sleep=lambda s: None)
    infos = f1.list_versions(AID)
    raws = [f1.get_version(AID, i) for i in infos]
    assert (tmp_path / "2601.00001" / "v2" / "abs.html").exists()
    assert (tmp_path / "2601.00001" / "v2" / "full.html").exists()
    n_calls = len(web3.calls)

    f2 = Fetcher(cache_dir=tmp_path, offline=True, http_get=web3, sleep=lambda s: None)
    again = [f2.get_version(AID, i) for i in f2.list_versions(AID)]
    assert [r.route for r in again] == ["html"] * 3 and again[0].full == raws[0].full
    assert len(web3.calls) == n_calls and f2.requests == 0 and f2.cache_hits > 0


def test_offline_with_empty_cache_fails_clearly(web3, tmp_path):
    f = Fetcher(cache_dir=tmp_path, offline=True, http_get=web3)
    with pytest.raises(FetchError, match="offline"):
        f.list_versions(AID)
    assert web3.calls == []


def test_no_cache_writes_nothing(web3, tmp_path):
    f = Fetcher(cache_dir=tmp_path / "c", use_cache=False, http_get=web3, sleep=lambda s: None)
    f.get_version(AID, f.list_versions(AID)[0])
    assert not (tmp_path / "c").exists()


def test_pdf_fallback_and_abs_only_fallback():
    hist = [(1, "Mon, 2 Nov 2026 12:00:00 UTC", "1 KB"), (2, "Mon, 9 Nov 2026 12:00:00 UTC", "1 KB")]
    routes = {f"{EX}/abs/2601.00005": (200, abs_page("2601.00005", 2, "T", "Abstract one.", hist)),
              f"{EX}/abs/2601.00005v1": (200, abs_page("2601.00005", 1, "T", "Abstract one.", hist)),
              f"{EX}/abs/2601.00005v2": (200, abs_page("2601.00005", 2, "T", "Abstract one.", hist)),
              f"{AX}/pdf/2601.00005v1": (200, make_pdf(["1 Introduction", "hello"]))}
    f = Fetcher(use_cache=False, http_get=FakeWeb(routes), sleep=lambda s: None)
    aid = parse_id("2601.00005")
    v1, v2 = [f.get_version(aid, i) for i in f.list_versions(aid)]
    assert (v1.route, v2.route) == ("pdf", "abs-only") and v2.full is None
    assert any("HTML unavailable" in e for e in f.events)
    assert any("PDF unavailable" in e for e in f.events)
