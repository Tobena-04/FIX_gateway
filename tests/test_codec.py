import pytest

from fixgw.codec import FixDecodeError, FixMessage, SOH, decode, encode


def test_hand_verified_heartbeat():
    msg = FixMessage()
    msg.set(35, "0")
    encoded = encode(msg)
    expected = b"8=FIX.4.4\x019=5\x0135=0\x0110=163\x01"
    assert encoded == expected


def test_round_trip():
    msg = FixMessage()
    msg.set(35, "D")
    msg.set(11, "ORDER-001")
    msg.set(55, "AAPL")
    msg.set(54, "1")
    msg.set(38, "100")
    msg.set(44, "150.00")
    encoded = encode(msg)
    decoded = decode(encoded)
    assert decoded.get(35) == "D"
    assert decoded.get(11) == "ORDER-001"
    assert decoded.get(55) == "AAPL"
    assert decoded.get(54) == "1"
    assert decoded.get(38) == "100"
    assert decoded.get(44) == "150.00"


def test_bad_checksum():
    msg = FixMessage()
    msg.set(35, "0")
    encoded = encode(msg)
    corrupt = encoded[:-4] + b"999\x01"
    with pytest.raises(FixDecodeError) as exc:
        decode(corrupt)
    assert exc.value.code == "BAD_CHECKSUM"


def test_bad_body_length():
    msg = FixMessage()
    msg.set(35, "0")
    encoded = encode(msg)
    bad = encoded.replace(b"9=5\x01", b"9=6\x01", 1)
    with pytest.raises(FixDecodeError) as exc:
        decode(bad)
    assert exc.value.code in ("TRUNCATED", "BAD_CHECKSUM", "MISSING_TRAILER")


def test_value_containing_equals():
    msg = FixMessage()
    msg.set(35, "D")
    msg.set(58, "a=b")
    encoded = encode(msg)
    decoded = decode(encoded)
    assert decoded.get(58) == "a=b"


def test_truncated_missing_trailer():
    msg = FixMessage()
    msg.set(35, "0")
    encoded = encode(msg)
    with pytest.raises(FixDecodeError) as exc:
        decode(encoded[:-1])
    assert exc.value.code in ("TRUNCATED", "MISSING_TRAILER")


def test_missing_begin_string():
    raw = b"35=0\x0110=000\x01"
    with pytest.raises(FixDecodeError) as exc:
        decode(raw)
    assert exc.value.code in ("MISSING_BEGIN_STRING", "MISSING_SOH", "MISSING_BODY_LENGTH")


def test_unsupported_begin_string():
    msg = FixMessage()
    msg.set(35, "0")
    encoded = encode(msg).replace(b"FIX.4.4", b"FIX.4.2", 1)
    with pytest.raises(FixDecodeError) as exc:
        decode(encoded)
    assert exc.value.code == "UNSUPPORTED_BEGIN_STRING"


def test_cannot_set_8_9_10():
    msg = FixMessage()
    msg.set(35, "0")
    msg.set(8, "FIX.4.4")
    with pytest.raises(ValueError):
        encode(msg)
