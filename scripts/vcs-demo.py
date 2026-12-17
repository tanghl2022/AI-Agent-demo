"""Local VCS exercise. Starts only the isolated Java simulator and VCS MCP."""
import asyncio
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from wms_agent.apps.warehouse.agent.devices import answer_devices, device_question
from wms_agent.integrations.mcp.config import McpSettings
from wms_agent.integrations.mcp.devices import device_reader


def java17():
    if os.getenv("VCS_JAVA"):
        return os.environ["VCS_JAVA"]
    if os.name == "nt":
        matches = sorted(Path(os.environ["ProgramFiles"], "Java").glob("jdk-17*/bin/java.exe"))
        if matches:
            return str(matches[-1])
    return shutil.which("java") or "java"


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def service(command, cwd, env, listen):
    child = subprocess.Popen(command, cwd=cwd, env={**os.environ, **env},
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        deadline = time.monotonic() + 45
        while True:
            if child.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError(f"启动失败：{command[0]}，请检查 JDK 17、模块位置和 Python 环境")
            try:
                with socket.create_connection(("127.0.0.1", listen), timeout=.5):
                    break
            except OSError:
                time.sleep(.15)
        yield
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


async def main():
    source = ROOT.parent / "wms-service/vcs-simulator/src/main/java/demo/vcs/Simulator.java"
    if not source.is_file():
        raise SystemExit(f"找不到 Java 模拟器 {source}")
    with ExitStack() as stack:
        java_port = port()
        sim = {"VCS_SIM_PORT":str(java_port), "VCS_SIM_TOKEN":secrets.token_hex(32)}
        stack.enter_context(service([java17(),str(source)], source.parent, sim, java_port))
        mcp_port = port()
        key = secrets.token_hex(32)
        stack.enter_context(service([sys.executable,"-m","vcs_mcp.server"], ROOT / "vcs-mcp-server",
                                    {**sim, "VCS_MCP_PORT":str(mcp_port), "VCS_MCP_TOKEN":key}, mcp_port))
        read = device_reader(McpSettings(url=f"http://127.0.0.1:{mcp_port}/mcp", token=key, timeout=10))

        async def ask(text):
            if not device_question(text):
                print("仅支持设备演练，例如：查询设备概览、ST02 有什么故障、AGV02 在线吗？")
                return False
            reply = await answer_devices(text, read)
            print(reply["answer"], flush=True)
            return reply["status"] != "FAILED"

        if sys.argv[1:]:
            passed = [await ask(text) for text in sys.argv[1:]]
            return int(not all(passed))
        print("只读设备演练，输入 exit 退出。试试：设备概览、ST02 状态、哪些设备有告警？")
        while True:
            try:
                text = input("问 > ").strip()
            except EOFError:
                break
            if text.lower() in {"退出","exit","quit"}:
                break
            await ask(text)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        pass
