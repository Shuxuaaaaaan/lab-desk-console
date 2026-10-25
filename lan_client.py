import socket
import json
import time
import hashlib
import threading
from typing import Optional, List, Dict, Any, Tuple
from Crypto.Cipher import AES


class MijiaLanClient:
    """
    米家智能显示器挂灯 1S 本地局域网直连客户端 (UDP 54321)
    100% 离线脱机运行，零云端依赖，毫秒级即时响应
    """

    def __init__(self, ip: str = "", token: str = "", did: str = ""):
        self.ip = str(ip).strip()
        self.token_hex = str(token).strip().lower()
        self.did = str(did).strip()

        self._lock = threading.Lock()
        self._dev_id_bytes = b""
        self._stamp = 0
        self._last_handshake = 0.0
        self._token_bytes = b""
        self._key = b""
        self._iv = b""

        self._init_crypto()

    def _init_crypto(self):
        if len(self.token_hex) == 32:
            try:
                self._token_bytes = bytes.fromhex(self.token_hex)
                self._key = hashlib.md5(self._token_bytes).digest()
                self._iv = hashlib.md5(self._key + self._token_bytes).digest()
            except Exception as e:
                print(f"[LAN Client] 初始化密钥失败: {e}")

    def update_config(self, ip: str, token: str, did: str = ""):
        with self._lock:
            self.ip = str(ip).strip()
            self.token_hex = str(token).strip().lower()
            if did:
                self.did = str(did).strip()
            self._init_crypto()
            self._last_handshake = 0.0
            self._dev_id_bytes = b""

    @property
    def is_configured(self) -> bool:
        return bool(self.ip and len(self.token_hex) == 32)

    def _handshake(self, sock: socket.socket) -> bool:
        """MiIO UDP 54321 握手包，获取 stamp 和 device_id"""
        try:
            hello = bytes.fromhex("21310020ffffffffffffffffffffffffffffffffffffffffffffffffffffffff")
            sock.sendto(hello, (self.ip, 54321))
            data, _ = sock.recvfrom(1024)
            if len(data) >= 32 and data[:2] == b"\x21\x31":
                self._dev_id_bytes = data[8:12]
                if not self.did:
                    self.did = str(int.from_bytes(self._dev_id_bytes, "big"))
                self._stamp = int.from_bytes(data[12:16], "big")
                self._last_handshake = time.time()
                return True
        except Exception:
            pass
        return False

    def send_command(self, method: str, params: Any, timeout: float = 2.0) -> Optional[dict]:
        """向局域网挂灯发送加密指令 (MiIO AES-128-CBC)"""
        if not self.is_configured:
            return None

        with self._lock:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(timeout)
            try:
                now = time.time()
                # 握手刷新机制：若超时或首次连接，先执行握手
                if now - self._last_handshake > 60 or not self._dev_id_bytes:
                    if not self._handshake(sock):
                        return None
                else:
                    self._stamp += 1

                req = {
                    "id": int(now * 1000) % 1000000,
                    "method": method,
                    "params": params
                }
                payload = json.dumps(req).encode("utf-8")
                pad_len = 16 - (len(payload) % 16)
                payload += bytes([pad_len]) * pad_len

                cipher = AES.new(self._key, AES.MODE_CBC, self._iv)
                enc = cipher.encrypt(payload)

                length = (32 + len(enc)).to_bytes(2, "big")
                stamp_bytes = self._stamp.to_bytes(4, "big")
                header = bytes.fromhex("2131") + length + bytes(4) + self._dev_id_bytes + stamp_bytes
                chk = hashlib.md5(header + self._token_bytes + enc).digest()
                packet = header + chk + enc

                sock.sendto(packet, (self.ip, 54321))
                resp_data, _ = sock.recvfrom(4096)

                if len(resp_data) <= 32:
                    return None

                resp_enc = resp_data[32:]
                dec_cipher = AES.new(self._key, AES.MODE_CBC, self._iv)
                dec = dec_cipher.decrypt(resp_enc)
                pad_val = dec[-1]
                dec_text = dec[:-pad_val].decode("utf-8")
                return json.loads(dec_text)
            except Exception as e:
                self._last_handshake = 0.0
                return None
            finally:
                sock.close()

    def get_properties(self, queries: List[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
        """读取 MIoT 属性 (开关、亮度、色温)"""
        res = self.send_command("get_properties", queries)
        if res and "result" in res and isinstance(res["result"], list):
            return res["result"]
        return None

    def set_properties(self, commands: List[Dict[str, Any]]) -> bool:
        """下发 MIoT 属性控制指令"""
        res = self.send_command("set_properties", commands)
        if res and "result" in res and isinstance(res["result"], list):
            return all(item.get("code") == 0 for item in res["result"])
        return False

    def test_connection(self) -> Tuple[bool, float, str]:
        """测试局域网连接及延迟"""
        if not self.is_configured:
            return False, 0.0, "未配置有效的 IP 或 32位 Token"

        t0 = time.time()
        props = self.get_properties([
            {"did": self.did, "siid": 2, "piid": 1},
            {"did": self.did, "siid": 2, "piid": 2},
            {"did": self.did, "siid": 2, "piid": 3}
        ])
        latency_ms = (time.time() - t0) * 1000

        if props and isinstance(props, list):
            state = {}
            for item in props:
                piid = item.get("piid")
                val = item.get("value")
                if piid == 1:
                    state["power"] = "开启" if val else "关闭"
                elif piid == 2:
                    state["bright"] = f"{val}%"
                elif piid == 3:
                    state["temp"] = f"{val}K"
            desc = f"状态: {state.get('power', '未知')} | 亮度: {state.get('bright', '--')} | 色温: {state.get('temp', '--')}"
            return True, latency_ms, desc
        return False, latency_ms, "连接挂灯超时或 Token 不匹配"

    @staticmethod
    def discover_devices(timeout: float = 2.0) -> List[Dict[str, Any]]:
        """全网段 UDP 广播搜索局域网中的 MiIO 设备"""
        found = []
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(timeout)
        hello = bytes.fromhex("21310020ffffffffffffffffffffffffffffffffffffffffffffffffffffffff")
        try:
            # 广播到通用与内网广播地址
            sock.sendto(hello, ("255.255.255.255", 54321))
            sock.sendto(hello, ("192.168.1.255", 54321))
            start = time.time()
            while time.time() - start < timeout:
                try:
                    data, addr = sock.recvfrom(1024)
                    if len(data) >= 32 and data[:2] == b"\x21\x31":
                        dev_id = int.from_bytes(data[8:12], "big")
                        if not any(d["ip"] == addr[0] for d in found):
                            found.append({
                                "ip": addr[0],
                                "did": str(dev_id),
                            })
                except socket.timeout:
                    break
        except Exception:
            pass
        finally:
            sock.close()
        return found
