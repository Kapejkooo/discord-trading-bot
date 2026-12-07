import pytest

from bot.trade.store import Store

G = 1  # one test server


@pytest.fixture
def s():
    return Store(":memory:", max_age_days=14)


def test_offer_meets_want(s):
    a = s.add(G, 100, offers=["knife"], wants=["gold"], now=1000)
    b = s.add(G, 200, offers=["gold"], wants=["knife"], now=1001)
    m = s.find_matches(b, now=1002)
    assert len(m) == 1 and m[0].user_id == 100 and m[0].listing_id == a
    assert m[0].they_give == ["knife"] and m[0].they_want == ["gold"] and m[0].perfect


def test_one_sided_match(s):
    s.add(G, 100, offers=["knife"], wants=[], now=1000)
    b = s.add(G, 200, offers=["sword"], wants=["knife"], now=1001)
    m = s.find_matches(b, now=1002)
    assert len(m) == 1 and not m[0].perfect and m[0].they_give == ["knife"]


def test_no_self_match_and_other_server(s):
    s.add(G, 200, offers=["knife"], wants=[], now=1000)        # same user
    s.add(2, 100, offers=["knife"], wants=[], now=1000)        # other server
    b = s.add(G, 200, offers=[], wants=["knife"], now=1001)
    assert s.find_matches(b, now=1002) == []


def test_closed_and_expired_are_ignored(s):
    a = s.add(G, 100, offers=["knife"], wants=[], now=1000)
    s.add(G, 300, offers=["knife"], wants=[], now=1000)
    assert s.close(a, 100) and not s.close(a, 100)
    b = s.add(G, 200, offers=[], wants=["knife"], now=1000 + 15 * 86400)
    assert s.find_matches(b, now=1000 + 15 * 86400) == []      # 300's post is older than 14 days


def test_perfect_matches_first(s):
    s.add(G, 100, offers=["knife"], wants=[], now=1000)
    s.add(G, 300, offers=["knife"], wants=["gold"], now=1001)
    b = s.add(G, 200, offers=["gold"], wants=["knife"], now=1002)
    assert [m.user_id for m in s.find_matches(b, now=1003)] == [300, 100]


def test_user_listings_and_expire(s):
    s.add(G, 100, offers=["a"], wants=["b"], now=0)
    s.add(G, 100, offers=["c"], wants=[], now=10 ** 9)
    assert s.expire_old(now=10 ** 9) == 1
    assert [o for _, o, _ in s.user_listings(G, 100)] == [["c"]]
