from fixgw.codec import FixMessage, encode
from fixgw.framer import Framer


def _heartbeat():
    msg = FixMessage()
    msg.set(35, "0")
    return encode(msg)


def test_byte_at_a_time():
    framer = Framer()
    encoded = _heartbeat()
    out = []

    for byte in encoded:
        out.extend(framer.feed(bytes([byte])))

    assert len(out) == 1
    assert out[0] == encoded


def test_two_messages_one_feed():
    e1 = _heartbeat()
    e2 = _heartbeat()
    framer = Framer()

    out = framer.feed(e1 + e2)
    assert out == [e1, e2]


def test_split_into_three_chunks():
    msg = FixMessage()
    msg.set(35, "D")
    msg.set(11, "01")
    encoded = encode(msg)
    framer = Framer()

    out = []
    n = len(encoded)//3
    out.extend(framer.feed(encoded[0:n]))
    out.extend(framer.feed(encoded[n:n * 2]))
    out.extend(framer.feed(encoded[n * 2:]))
    assert out == [encoded]


def test_garbage_prefix_is_discarded():
    encoded = _heartbeat()
    framer = Framer()
    out = framer.feed(b"rubbish!trash" + encoded)

    assert out == [encoded]


def test_partial_message_leaves_buffer_intact():
    encode = _heartbeat()
    framer = Framer()

    assert framer.feed(encode[:5]) == []
    assert framer.feed(encode[5:]) == [encode]
