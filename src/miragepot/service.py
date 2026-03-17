from __future__ import annotations

from twisted.internet import reactor

from miragepot.core.config import MirageConfig
from miragepot.core.events import EventLogger
from miragepot.llm.llm import OpenAICompatibleLLMClient
from miragepot.output.jsonlog import JsonLogOutput
from miragepot.ssh.factory import MirageSSHFactory


class MiragePotService:
    """Lifecycle manager for MiragePot runtime components."""

    def __init__(self, config: MirageConfig) -> None:
        self.config = config
        self.event_logger = EventLogger()
        self.output = JsonLogOutput(
            self.event_logger,
            path=self.config.output.jsonlog_path,
            mask_passwords=self.config.output.mask_passwords,
        )
        self.llm_client = OpenAICompatibleLLMClient(
            llm_config=self.config.llm,
            honeypot_config=self.config.honeypot,
            event_logger=self.event_logger,
        )
        self.ssh_factory = MirageSSHFactory(
            config=self.config,
            event_logger=self.event_logger,
            llm_client=self.llm_client,
        )
        self.listener = None

    def start(self) -> None:
        self.output.start()
        self.listener = reactor.listenTCP(
            self.config.ssh.listen_port,
            self.ssh_factory,
            interface=self.config.ssh.listen_host,
        )

        self.event_logger.emit(
            "miragepot.server.started",
            listen_host=self.config.ssh.listen_host,
            listen_port=self.config.ssh.listen_port,
        )

    def stop(self):
        self.event_logger.emit("miragepot.server.stopping")

        deferred = None
        if self.listener is not None:
            deferred = self.listener.stopListening()
            self.listener = None

        self.output.stop()
        return deferred
