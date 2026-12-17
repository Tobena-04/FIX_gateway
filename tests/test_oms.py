from fixgw.oms import OMS


def test_accept_and_full_fill_small_order():
    oms = OMS()
    reports = oms.handle_new_order("01", "APPL", "1", 5.0, 100.0)

    assert len(reports) == 2
    assert reports[0]["39"] == "0"
    assert reports[0]["150"] == "0"
    assert reports[1]["39"] == "2"
    assert float(reports[1]["151"]) == 0.0


def test_accept_and_partial_then_full():
    oms = OMS()
    reports = oms.handle_new_order("01", "APPL", "1", 100.0, 150.0)

    assert len(reports) == 3
    assert reports[0]["39"] == "0"
    assert reports[1]["39"] == "1"
    assert float(reports[1]["32"]) == 50.0
    assert reports[2]["39"] == "2"
    assert float(reports[2]["151"]) == 0.0
    assert float(reports[2]["14"]) == 100.0


def test_indempotent_duplicate_clorid():
    oms = OMS()
    first = oms.handle_new_order("01", "APPL", "1", 100.0, 150.0)
    second = oms.handle_new_order("01", "APPL", "1", 100.0, 150.0)

    assert len(second) == 1
    assert second[0]["37"] == first[0]["37"]
    assert second[0]["17"] == first[-1]["17"]


def test_reject_unknown_symbol():
    oms = OMS()
    reports = oms.handle_new_order("01", "UNKWONW", "1", 10.0, 100.0)

    assert len(reports) == 1
    assert reports[0]["39"] == "8"
    assert reports[0]["150"] == "8"
    assert "Unknown symbol" in reports[0]["58"]


def test_reject_bad_side():
    oms = OMS()
    reports = oms.handle_new_order("01", "APPL", "9", 10.0, 100.0)

    assert reports[0]["39"] == "8"
    assert "Invalid side" in reports[0]["58"]


def test_reject_non_positive_quantity():
    oms = OMS()
    reports = oms.handle_new_order("01", "APPL", "1", -1.0, 100.0)

    assert reports[0]["39"] == "8"
    assert "Invalid qty" in reports[0]["58"]


def test_reject_non_positive_price():
    oms = OMS()
    reports = oms.handle_new_order("01", "APPL", "1", 10.0, -100.0)

    assert reports[0]["39"] == "8"
    assert "Invalid price" in reports[0]["58"]
