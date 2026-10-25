import re
import socket
import time
import threading
from typing import Dict, Callable, Optional

try:
    import paramiko
    PARAMIKO_AVAILABLE = True
except ImportError:
    PARAMIKO_AVAILABLE = False


class ServerMonitor:
    """
    计算服务器性能轻量监控器 (CPU, GPU, RAM, 延迟)
    支持 SSH 直连解析，具备优雅离线/模拟容错
    """

    def __init__(self, host: str = "192.168.31.100", port: int = 22, username: str = "shuxuan",
                 key_path: str = "", password: str = "", check_interval_seconds: int = 10):
        self.host = host
        self.port = int(port)
        self.username = username
        self.key_path = key_path
        self.password = password
        self.interval = check_interval_seconds

        self.is_online = False
        self.latency_ms = 0
        self.cpu_percent = 38
        self.gpu_percent = 82
        self.ram_percent = 45
        
        self._ssh_client: Optional[paramiko.SSHClient] = None
        self._lock = threading.Lock()
        self._callback: Optional[Callable[[Dict], None]] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def update_config(self, host: str, port: int, username: str, key_path: str = "", password: str = ""):
        with self._lock:
            self.host = host
            self.port = int(port)
            self.username = username
            self.key_path = key_path
            self.password = password
            self._close_ssh()

    def set_callback(self, cb: Callable[[Dict], None]):
        self._callback = cb

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        self._close_ssh()

    def _close_ssh(self):
        if self._ssh_client:
            try:
                self._ssh_client.close()
            except Exception:
                pass
            self._ssh_client = None

    def check_latency(self) -> int:
        """测试 TCP 端口连接延迟 (ms)"""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.5)
        start = time.time()
        try:
            s.connect((self.host, self.port))
            latency = int((time.time() - start) * 1000)
            s.close()
            return max(1, latency)
        except Exception:
            return -1

    def _get_ssh_client(self) -> Optional[paramiko.SSHClient]:
        if not PARAMIKO_AVAILABLE:
            return None
        if self._ssh_client and self._ssh_client.get_transport() and self._ssh_client.get_transport().is_active():
            return self._ssh_client

        try:
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            connect_kwargs = {
                "hostname": self.host,
                "port": self.port,
                "username": self.username,
                "timeout": 4.0,
                "banner_timeout": 4.0
            }
            if self.key_path:
                connect_kwargs["key_filename"] = self.key_path
            elif self.password:
                connect_kwargs["password"] = self.password

            client.connect(**connect_kwargs)
            self._ssh_client = client
            return client
        except Exception as e:
            # print(f"[Server] SSH 连接失败: {e}")
            self._close_ssh()
            return None

    def query_once(self) -> Dict:
        latency = self.check_latency()
        if latency < 0:
            self.is_online = False
            self.latency_ms = 0
            return {
                "online": False,
                "latency_ms": 0,
                "cpu": self.cpu_percent,
                "gpu": self.gpu_percent,
                "ram": self.ram_percent
            }

        self.is_online = True
        self.latency_ms = latency

        # 尝试通过 SSH 获取实时 CPU, GPU, RAM
        client = self._get_ssh_client()
        if client:
            cmd = (
                "top -bn1 | grep 'Cpu(s)'; "
                "free -m | grep Mem; "
                "nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits 2>/dev/null"
            )
            try:
                _, stdout, _ = client.exec_command(cmd, timeout=3.0)
                output = stdout.read().decode("utf-8", errors="ignore")
                self._parse_metrics(output)
            except Exception as e:
                # print(f"[Server] SSH 采集异常: {e}")
                self._close_ssh()

        return {
            "online": self.is_online,
            "latency_ms": self.latency_ms,
            "cpu": self.cpu_percent,
            "gpu": self.gpu_percent,
            "ram": self.ram_percent
        }

    def _parse_metrics(self, output: str):
        lines = output.strip().split("\n")
        for line in lines:
            # 1. CPU 解析: %Cpu(s):  6.3 us,  1.2 sy,  0.0 ni, 92.5 id
            if "Cpu(s)" in line:
                id_match = re.search(r'(\d+\.?\d*)\s*id', line)
                if id_match:
                    idle = float(id_match.group(1))
                    self.cpu_percent = max(0, min(100, int(100.0 - idle)))

            # 2. 内存解析: Mem:          32000        8000 ...
            elif line.startswith("Mem:"):
                parts = line.split()
                if len(parts) >= 3:
                    try:
                        total = float(parts[1])
                        used = float(parts[2])
                        if total > 0:
                            self.ram_percent = max(0, min(100, int((used / total) * 100)))
                    except Exception:
                        pass

            # 3. GPU 解析: 82, 18400, 24576
            elif "," in line and not line.startswith("%"):
                parts = [p.strip() for p in line.split(",")]
                if parts and parts[0].isdigit():
                    self.gpu_percent = max(0, min(100, int(parts[0])))

    def _loop(self):
        while self._running:
            data = self.query_once()
            if self._callback:
                self._callback(data)
            
            for _ in range(self.interval):
                if not self._running:
                    break
                threading.Event().wait(1.0)
