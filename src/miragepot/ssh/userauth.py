from __future__ import annotations

from twisted.conch.interfaces import IConchUser
from twisted.conch.ssh import userauth
from twisted.conch.ssh.common import getNS

from miragepot.ssh import credentials as ssh_credentials


class MirageSSHUserAuthServer(userauth.SSHUserAuthServer):
    """Authentication service that accepts any username/password pair."""

    def serviceStarted(self) -> None:
        self.interfaceToMethod[ssh_credentials.IUsernamePasswordIP] = b"password"
        userauth.SSHUserAuthServer.serviceStarted(self)

    def auth_password(self, packet: bytes):
        password = getNS(packet[1:])[0]
        if password == b"\x00":
            return None

        peer = self.transport.transport.getPeer()  # type: ignore[attr-defined]
        host = self.transport.transport.getHost()  # type: ignore[attr-defined]
        session_id = getattr(self.transport, "session_id", "unknown")

        creds = ssh_credentials.UsernamePasswordIP(
            username=self.user,
            password=password,
            ip=peer.host,
            session_id=session_id,
        )
        mind = {
            "session_id": session_id,
            "src_ip": peer.host,
            "src_port": peer.port,
            "dst_ip": host.host,
            "dst_port": host.port,
        }
        return self.portal.login(creds, mind, IConchUser).addErrback(self._ebPassword)
