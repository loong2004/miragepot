from __future__ import annotations

from twisted.cred.checkers import ICredentialsChecker
from twisted.internet import defer
from zope.interface import implementer

from miragepot.core.events import EventLogger
from miragepot.ssh import credentials as ssh_credentials


def _decode(value: bytes) -> str:
    return value.decode("utf-8", errors="ignore")


@implementer(ICredentialsChecker)
class AnyPasswordChecker:
    """Accept every password attempt and return avatar data."""

    credentialInterfaces = (ssh_credentials.IUsernamePasswordIP,)

    def __init__(self, event_logger: EventLogger) -> None:
        self.event_logger = event_logger

    def requestAvatarId(self, credentials: ssh_credentials.UsernamePasswordIP):
        username = _decode(credentials.username)
        password = _decode(credentials.password)

        self.event_logger.emit(
            "miragepot.login.success",
            session=credentials.session_id,
            src_ip=credentials.ip,
            username=username,
            password=password,
            auth_method="password",
        )

        avatar_id = {
            "username": username,
            "password": password,
            "session_id": credentials.session_id,
            "src_ip": credentials.ip,
        }
        return defer.succeed(avatar_id)
