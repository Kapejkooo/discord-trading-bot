from bot.trade.parser import normalize, parse


def test_basic_post():
    offers, wants = parse("O: AK Redline, 2x Gold Bars\nF: Karambit")
    assert offers == ["ak redline", "gold bar"]
    assert wants == ["karambit"]


def test_long_words_and_separators():
    offers, wants = parse("offer = sword / shield + helmet\nwant: 50 gems and potion")
    assert offers == ["sword", "shield", "helmet"]
    assert wants == ["50 gem", "potion"]


def test_not_a_trade():
    assert parse("hello everyone, anyone online?") == ([], [])


def test_normalize_quantities_and_case():
    assert normalize("  3X Diamonds!! ") == normalize("diamond x3") == "diamond"
    assert normalize("Glass") == "glass"   # 'ss' is not a plural


def test_duplicates_removed():
    assert parse("O: gem, Gems, GEM")[0] == ["gem"]
