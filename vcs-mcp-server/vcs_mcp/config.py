import os
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)
    simulator_token: str = field(repr=False)
    port: int = 8002
    simulator_port: int = 8082

    def __post_init__(self):
        if (not re.fullmatch("[a-fA-F0-9]{32,128}", self.token)
                or not re.fullmatch("[a-fA-F0-9]{64}", self.simulator_token)
                or self.token == self.simulator_token):
            raise ValueError("VCS 演练需要两份不同的随机凭证")
        if not all(1 <= port <= 65535 for port in (self.port, self.simulator_port)):
            raise ValueError("端口无效")


def load_settings():
    return Settings(os.getenv("VCS_MCP_TOKEN", ""), os.getenv("VCS_SIM_TOKEN", ""),
                    int(os.getenv("VCS_MCP_PORT", "8002")), int(os.getenv("VCS_SIM_PORT", "8082")))
