import socket

from netpulse.checks.tcp import check_tcp_port
from netpulse.models import CLOSED, OPEN


# Only 127.0.0.1 is used, so the test needs no network.
def test_tcp_open_and_closed_on_localhost():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert check_tcp_port("127.0.0.1", port, 1).state == OPEN
    # The listener is closed now, so the same port answers with a reset.
    assert check_tcp_port("127.0.0.1", port, 1).state == CLOSED
