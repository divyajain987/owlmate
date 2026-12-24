"""A tiny SMTP server that just keeps the messages it receives, for tests and browser trials."""

from __future__ import annotations

import socketserver
import threading
from email import message_from_bytes
from email.message import Message


class _Handler(socketserver.StreamRequestHandler):
    def reply(self, text: str) -> None:
        self.wfile.write(text.encode() + b"\r\n")

    def handle(self) -> None:
        self.reply("220 sink ready")
        data_mode, lines = False, []
        for raw in self.rfile:
            if data_mode:
                if raw in (b".\r\n", b".\n"):
                    self.server.messages.append(message_from_bytes(b"".join(lines)))  # type: ignore[attr-defined]
                    data_mode, lines = False, []
                    self.reply("250 queued")
                else:
                    lines.append(raw[1:] if raw.startswith(b"..") else raw)
                continue
            cmd = raw.decode(errors="replace").strip().upper()
            if cmd.startswith(("EHLO", "HELO")):
                self.reply("250 sink")
            elif cmd.startswith(("MAIL", "RCPT", "RSET", "NOOP")):
                self.reply("250 ok")
            elif cmd.startswith("DATA"):
                self.reply("354 go on")
                data_mode = True
            elif cmd.startswith("QUIT"):
                self.reply("221 bye")
                return
            else:
                self.reply("502 not supported")


class SmtpSink(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, port: int = 0) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.messages: list[Message] = []
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def port(self) -> int:
        return self.server_address[1]


if __name__ == "__main__":  # python -m tests.smtp_sink 1025: print each message as it arrives
    import sys
    import time

    sink = SmtpSink(int(sys.argv[1]) if len(sys.argv) > 1 else 1025)
    print(f"Listening on 127.0.0.1:{sink.port}", flush=True)
    seen = 0
    while True:
        while seen < len(sink.messages):
            m = sink.messages[seen]
            print(f"--- To: {m['To']}  Subject: {m['Subject']}\n{m.get_payload()}", flush=True)
            seen += 1
        time.sleep(0.2)
