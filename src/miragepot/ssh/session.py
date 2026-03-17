from __future__ import annotations

from twisted.conch.insults import insults
from twisted.conch.interfaces import ISession
from twisted.conch.ssh import session
from zope.interface import implementer

from miragepot.ssh import protocol


@implementer(ISession)
class SSHSessionForMirageUser:
    """Bind SSH channels to MiragePot interactive and exec protocols."""

    def __init__(self, avatar, reactor=None) -> None:
        self.avatar = avatar
        self.protocol = None
        self.environ: dict[str, str] = {}

    def getPty(self, terminal: bytes, windowSize, attrs) -> None:
        self.environ["TERM"] = terminal.decode("utf-8", errors="ignore")
        self.avatar.environ = dict(self.environ)

        self.avatar.event_logger.emit(
            "miragepot.client.size",
            session=self.avatar.session_id,
            width=windowSize[1],
            height=windowSize[0],
        )

    def openShell(self, processprotocol) -> None:
        self.avatar.environ = dict(self.environ)
        self.protocol = insults.ServerProtocol(protocol.MirageInteractiveProtocol, self.avatar)
        self.protocol.makeConnection(processprotocol)
        processprotocol.makeConnection(session.wrapProtocol(self.protocol))

    def execCommand(self, processprotocol, cmd: bytes) -> None:
        self.avatar.environ = dict(self.environ)
        self.protocol = insults.ServerProtocol(protocol.MirageExecProtocol, self.avatar, cmd)
        self.protocol.makeConnection(processprotocol)
        processprotocol.makeConnection(session.wrapProtocol(self.protocol))

    def eofReceived(self) -> None:
        if self.protocol and hasattr(self.protocol, "eofReceived"):
            self.protocol.eofReceived()

    def closed(self) -> None:
        if self.protocol:
            self.protocol.connectionLost("disconnected")
            self.protocol = None

    def windowChanged(self, windowSize) -> None:
        self.avatar.event_logger.emit(
            "miragepot.client.size",
            session=self.avatar.session_id,
            width=windowSize[1],
            height=windowSize[0],
        )
