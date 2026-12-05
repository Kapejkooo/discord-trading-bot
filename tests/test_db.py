import pytest

from bot.db import Database


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


def test_set_and_list_prices(db):
    db.set_price("EU", "Gold Bar", 12.5, user_id=1)
    db.set_price("eu", "Silver", 3, user_id=1)
    rows = db.prices("EU")
    assert [r["item"] for r in rows] == ["gold bar", "silver"]
    assert rows[0]["price"] == 12.5


def test_set_price_updates_existing(db):
    db.set_price("NA", "gem", 5, user_id=1)
    db.set_price("NA", "gem", 7.333, user_id=2)
    rows = db.prices("na")
    assert len(rows) == 1 and rows[0]["price"] == 7.33


def test_regions(db):
    db.set_price("NA", "a", 1, 1)
    db.set_price("EU", "a", 1, 1)
    assert db.regions() == ["eu", "na"]


@pytest.mark.parametrize("region,item,price", [("", "x", 1), ("EU", "", 1), ("EU", "x", -1), ("EU", "x" * 41, 1)])
def test_invalid_price_input(db, region, item, price):
    with pytest.raises(ValueError):
        db.set_price(region, item, price, 1)


def test_trades_and_leaderboard(db):
    db.log_trade(1, "EU", "gem", 2, 10)     # 20
    db.log_trade(2, "EU", "gem", 1, 50)     # 50
    db.log_trade(1, "NA", "gold", 1, 5)     # 25 total for user 1
    board = db.leaderboard()
    assert [(r["user_id"], r["volume"], r["trades"]) for r in board] == [(2, 50.0, 1), (1, 25.0, 2)]


def test_trade_needs_positive_quantity(db):
    with pytest.raises(ValueError):
        db.log_trade(1, "EU", "gem", 0, 10)


def test_all_trades_for_export(db):
    first = db.log_trade(1, "EU", "gem", 1, 1)
    db.log_trade(2, "EU", "gem", 3, 2)
    rows = db.all_trades()
    assert len(rows) == 2 and rows[0]["id"] == first and rows[1]["quantity"] == 3
