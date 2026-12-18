from __future__ import annotations

import logging
import socket
import threading
from typing import Optional

from fixgw.codec import FixDecodeError, decode, encode
from fixgw.framer import Framer
from fixgw.oms import OMS
from fixgw.session import Session, SessionError


log = logging.getLogger(__name__)


class FixServer:
    def __init__(
            self,
            host: str = "127.0.0.1",
            port: int = 9876,
            event_log_path: Optional[str] = None,
    ) -> None:
        self.host = host
        self.oms = OMS(event_log_path=event_log_path)
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((host, port))
        self.port = self.server_socket.getsockname()[1]
        self.server_socket.listen(5)
        self.server_socket.settimeout(0.5)
        self._stop = threading.Event()
        self._conns: list[socket.socket] = []

    def serve_forever(self) -> None:
        log.info("FIX gateway listening on %s:%s", self.host, self.port)

        while not self._stop.is_set():
            try:
                conn, addr = self.server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            log.info("connection from %s", addr)
            self._conns.append(conn)

            t = threading.Thread(
                target=self._handle_client, args=(conn, addr), daemon=True
            )
            t.start()

    def stop(self) -> None:
        self._stop.set()

        try:
            self.server_socket.close()
        except OSError:
            pass

        for c in self._conns:
            try:
                c.close()
            except OSError:
                pass

        self._conns.clear()

    def _handle_client(self, conn: socket.socket, addr) -> None:
        session = Session(
            sender_comp_id="SERVER", target_comp_id="CLIENT", oms=self.oms
        )
        framer = Framer()

        try:
            while not self._stop.is_set():
                try:
                    data = conn.recv(4096)
                except (ConnectionError, OSError):
                    break

                if not data:
                    break
                for raw in framer.feed(data):
                    try:
                        msg = decode(raw)
                    except FixDecodeError as e:
                        log.warning("decode error (%s): %s", e.code, e)
                        continue

                    try:
                        responses = session.handle(msg)
                    except SessionError as e:
                        log.warning("session error: %s", e)
                        return

                    for resp in responses:
                        conn.sendall(encode(resp))
        finally:
            try:
                conn.close()
            except OSError:
                pass


if __name__ == "__main__":
    import os

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )

    host = os.getenv("FIXGW_HOST", "0.0.0.0")
    port = int(os.getenv("FIXGW_PORT", "9876"))
    server = FixServer(host=host, port=port, event_log_path="run/events.jsonl")
    print(f"FIX gateway listening of {server.host}:{server.port}")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.stop()
        print("stopped")
