from __future__ import annotations

import time
import uuid

from twisted.conch.ssh import transport
from twisted.internet.protocol import connectionDone
from twisted.protocols.policies import TimeoutMixin


class MirageSSHTransport(transport.SSHServerTransport, TimeoutMixin):
    """Server transport with session tracking and timeout handling."""

    session_id: str

    def connectionMade(self) -> None:
        self.session_id = uuid.uuid4().hex[:12]
        self._started_at = time.time()
        super().connectionMade()

        peer = self.transport.getPeer()
        host = self.transport.getHost()
        self.factory.event_logger.emit(
            "miragepot.session.connect",
            session=self.session_id,
            src_ip=peer.host,
            src_port=peer.port,
            dst_ip=host.host,
            dst_port=host.port,
            protocol="ssh",
        )
        self.setTimeout(self.factory.authentication_timeout)

    def timeoutConnection(self) -> None:
        self.factory.event_logger.emit(
            "miragepot.session.timeout",
            session=getattr(self, "session_id", "unknown"),
        )
        self.transport.loseConnection()

    def setService(self, service) -> None:
        if service.name == b"ssh-connection":
            self.setTimeout(self.factory.interactive_timeout)
        super().setService(service)

    def connectionLost(self, reason=connectionDone) -> None:
        self.setTimeout(None)

        duration = max(0.0, time.time() - getattr(self, "_started_at", time.time()))
        reason_text = (
            reason.getErrorMessage() if hasattr(reason, "getErrorMessage") else str(reason)
        )

        self.factory.event_logger.emit(
            "miragepot.session.closed",
            session=getattr(self, "session_id", "unknown"),
            duration=f"{duration:.2f}",
            reason=reason_text,
        )
        super().connectionLost(reason)
