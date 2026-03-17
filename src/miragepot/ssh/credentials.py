from __future__ import annotations

from twisted.cred.credentials import IUsernamePassword
from zope.interface import implementer


class IUsernamePasswordIP(IUsernamePassword):
    """Credentials containing username, password, source IP and session id."""


@implementer(IUsernamePasswordIP)
class UsernamePasswordIP:
    def __init__(self, username: bytes, password: bytes, ip: str, session_id: str) -> None:
        self.username = username
        self.password = password
        self.ip = ip
        self.session_id = session_id

    def checkPassword(self, password: bytes) -> bool:
        return self.password == password
