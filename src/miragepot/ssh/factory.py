from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from twisted.conch.ssh import connection, factory, keys
from twisted.cred import portal

from miragepot.core.config import MirageConfig
from miragepot.core.events import EventLogger
from miragepot.llm.llm import OpenAICompatibleLLMClient
from miragepot.ssh.checkers import AnyPasswordChecker
from miragepot.ssh.realm import MirageRealm
from miragepot.ssh.transport import MirageSSHTransport
from miragepot.ssh.userauth import MirageSSHUserAuthServer


class MirageSSHFactory(factory.SSHFactory):
    """SSH factory for MiragePot interactive sessions."""

    protocol = MirageSSHTransport
    services = {
        b"ssh-userauth": MirageSSHUserAuthServer,
        b"ssh-connection": connection.SSHConnection,
    }

    def __init__(
        self,
        config: MirageConfig,
        event_logger: EventLogger,
        llm_client: OpenAICompatibleLLMClient,
    ) -> None:
        self.config = config
        self.event_logger = event_logger
        self.llm_client = llm_client

        realm = MirageRealm(
            llm_client=self.llm_client,
            event_logger=self.event_logger,
            config=self.config,
        )
        checker = AnyPasswordChecker(event_logger=self.event_logger)
        self.portal = portal.Portal(realm, [checker])

        self.authentication_timeout = config.honeypot.authentication_timeout
        self.interactive_timeout = config.honeypot.interactive_timeout
        self.privateKeys = {}
        self.publicKeys = {}
        self.ourVersionString = config.ssh.version.encode("ascii", errors="ignore")

        super().__init__()

    def startFactory(self) -> None:
        self._ensure_host_keys(self.config.ssh.host_key_path)
        self._load_host_keys(self.config.ssh.host_key_path)
        super().startFactory()

    def buildProtocol(self, addr):
        transport = super().buildProtocol(addr)
        transport.ourVersionString = self.ourVersionString
        transport.supportedPublicKeys = list(self.privateKeys.keys())
        return transport

    def _ensure_host_keys(self, key_path: Path) -> None:
        key_path.parent.mkdir(parents=True, exist_ok=True)
        pub_path = Path(f"{key_path}.pub")
        key_type = self.config.ssh.host_key_type.lower()

        if not key_path.exists():
            if shutil.which("ssh-keygen") is None:
                raise RuntimeError("ssh-keygen is required to generate SSH host keys")

            if key_type == "ed25519":
                keygen_cmd = [
                    "ssh-keygen",
                    "-t",
                    "ed25519",
                    "-N",
                    "",
                    "-f",
                    str(key_path),
                ]
            elif key_type == "rsa":
                keygen_cmd = [
                    "ssh-keygen",
                    "-t",
                    "rsa",
                    "-b",
                    "3072",
                    "-N",
                    "",
                    "-f",
                    str(key_path),
                ]
            else:
                raise RuntimeError(f"Unsupported host key type: {key_type}")

            subprocess.run(
                keygen_cmd,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            os.chmod(key_path, 0o600)

        if not pub_path.exists():
            if shutil.which("ssh-keygen") is None:
                raise RuntimeError("ssh-keygen is required to build the public host key")

            result = subprocess.run(
                ["ssh-keygen", "-y", "-f", str(key_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            pub_path.write_text(result.stdout, encoding="utf-8")

    def _load_host_keys(self, key_path: Path) -> None:
        private_key = keys.Key.fromFile(str(key_path))
        public_key = keys.Key.fromFile(f"{key_path}.pub")
        self.privateKeys = {private_key.sshType(): private_key}
        self.publicKeys = {public_key.sshType(): public_key}
