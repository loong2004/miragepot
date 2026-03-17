from __future__ import annotations

from twisted.conch import avatar
from twisted.conch.interfaces import ISession
from twisted.conch.ssh import session as ssh_session
from twisted.python import components

from miragepot.ssh import session as mirage_session


class MirageUser(avatar.ConchUser):
    """Authenticated SSH user bound to one honeypot session."""

    def __init__(self, avatar_data: dict, mind: dict | None, llm_client, event_logger, config) -> None:
        super().__init__()

        mind = mind or {}
        self.username = str(avatar_data.get("username", "root"))
        self.password = str(avatar_data.get("password", ""))
        self.session_id = str(mind.get("session_id", avatar_data.get("session_id", "unknown")))

        self.src_ip = str(mind.get("src_ip", avatar_data.get("src_ip", "unknown")))
        self.src_port = int(mind.get("src_port", 0) or 0)
        self.dst_ip = str(mind.get("dst_ip", "unknown"))
        self.dst_port = int(mind.get("dst_port", 0) or 0)

        self.hostname = config.honeypot.hostname
        self.config = config
        self.event_logger = event_logger
        self.llm_client = llm_client
        self.environ: dict[str, str] = {}

        self.channelLookup[b"session"] = ssh_session.SSHSession

    def logout(self) -> None:
        self.event_logger.emit(
            "miragepot.session.logout",
            session=self.session_id,
            username=self.username,
            src_ip=self.src_ip,
        )


components.registerAdapter(mirage_session.SSHSessionForMirageUser, MirageUser, ISession)
