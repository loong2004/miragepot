from __future__ import annotations

from twisted.conch.interfaces import IConchUser
from twisted.cred.portal import IRealm
from zope.interface import implementer

from miragepot.ssh.avatar import MirageUser


@implementer(IRealm)
class MirageRealm:
    """Create MirageUser avatars for authenticated SSH sessions."""

    def __init__(self, llm_client, event_logger, config) -> None:
        self.llm_client = llm_client
        self.event_logger = event_logger
        self.config = config

    def requestAvatar(self, avatarId, mind, *interfaces):
        if IConchUser in interfaces:
            user = MirageUser(
                avatar_data=avatarId,
                mind=mind,
                llm_client=self.llm_client,
                event_logger=self.event_logger,
                config=self.config,
            )
            return interfaces[0], user, user.logout

        raise NotImplementedError("Only IConchUser is supported")
