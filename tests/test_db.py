import pytest

from bot.db import Database

G = 1


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


def test_set_and_list_prices(db):
    db.set_price(G, "EU", "Gold Bar", 12.5, user_id=1)
    db.set_price(G, "eu", "Silver", 3, user_id=1)
    rows = db.prices(G, "EU")
    assert [r["item"] for r in rows] == ["gold bar", "silver"]
    assert rows[0]["price"] == 12.5


def test_set_price_updates_existing(db):
    db.set_price(G, "NA", "gem", 5, user_id=1)
    db.set_price(G, "NA", "gem", 7.333, user_id=2)
    rows = db.prices(G, "na")
    assert len(rows) == 1 and rows[0]["price"] == 7.33


def test_regions(db):
    db.set_price(G, "NA", "a", 1, 1)
    db.set_price(G, "EU", "a", 1, 1)
    assert db.regions(G) == ["eu", "na"]


@pytest.mark.parametrize("region,item,price", [("", "x", 1), ("EU", "", 1), ("EU", "x", -1), ("EU", "x" * 41, 1)])
def test_invalid_price_input(db, region, item, price):
    with pytest.raises(ValueError):
        db.set_price(G, region, item, price, 1)


def test_trades_and_leaderboard(db):
    db.log_trade(G, 1, "EU", "gem", 2, 10)     # 20
    db.log_trade(G, 2, "EU", "gem", 1, 50)     # 50
    db.log_trade(G, 1, "NA", "gold", 1, 5)     # 25 total for user 1
    board = db.leaderboard(G)
    assert [(r["user_id"], r["volume"], r["trades"]) for r in board] == [(2, 50.0, 1), (1, 25.0, 2)]


def test_trade_needs_positive_quantity(db):
    with pytest.raises(ValueError):
        db.log_trade(G, 1, "EU", "gem", 0, 10)


def test_all_trades_for_export(db):
    first = db.log_trade(G, 1, "EU", "gem", 1, 1)
    db.log_trade(G, 2, "EU", "gem", 3, 2)
    rows = db.all_trades(G)
    assert len(rows) == 2 and rows[0]["id"] == first and rows[1]["quantity"] == 3


def test_servers_do_not_see_each_other(db):
    db.set_price(1, "EU", "gem", 5, 1)
    db.log_trade(2, 9, "EU", "gem", 1, 5)
    assert db.prices(2, "EU") == [] and db.regions(2) == []
    assert db.leaderboard(1) == [] and len(db.all_trades(2)) == 1
    assert db.stats(2) == {"trades": 1, "volume": 5.0, "prices": 0}


def test_migrates_version_1(tmp_path):
    import sqlite3
    path = str(tmp_path / "old.sqlite")
    c = sqlite3.connect(path)
    c.executescript("CREATE TABLE prices (region TEXT, item TEXT, price REAL, updated_by INTEGER, updated_at TEXT, PRIMARY KEY(region,item));"
                    "CREATE TABLE trades (id INTEGER PRIMARY KEY, user_id INTEGER, region TEXT, item TEXT, quantity INTEGER, price REAL, created_at TEXT);"
                    "INSERT INTO prices VALUES ('eu','gem',3,1,'x'); INSERT INTO trades VALUES (1,5,'eu','gem',2,3,'x');")
    c.commit(); c.close()
    d = Database(path)
    assert d.prices(0, "eu")[0]["price"] == 3 and d.all_trades(0)[0]["user_id"] == 5
