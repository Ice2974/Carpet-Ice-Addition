"""严格单步锁步 Minecraft Source RCON 客户端（纯 Python 标准库）。

结合 Minecraft 1.21.1–26.4 RconClient 字节码特性实现防呆约束：
1. RconClient 使用固定 1460 字节入站缓冲并校验 packetLen == bytesRead - 4，
   禁止 TCP 流水线连续写包；单条命令 UTF-8 长度上限严格检查（<= 1440 字节）。
2. RconClient.sendCmdResponse 按 4096 字符分片发送；遇到 4096 字符满片时先尝试
   读取后续分片，并在必要时于首包消费完毕后发送哨兵包确认多包结束。
3. 启用 TCP_NODELAY 避免 Nagle 延迟导致命令同步耗时膨胀。
"""

from __future__ import annotations

import re
import select
import socket
import struct
from typing import Optional

PACKET_TYPE_RESPONSE = 0
PACKET_TYPE_EXEC = 2
PACKET_TYPE_AUTH = 3

# Minecraft RconClient 入站缓冲区固定 1460 字节，减去 14 字节包头/双 NUL 后留余量
MAX_COMMAND_UTF8_BYTES = 1440
# Minecraft RconClient.sendCmdResponse 固定按 4096 字符分片
RCON_RESPONSE_CHUNK_CHARS = 4096

_SECTION_CODE_RE = re.compile(r"§.")


class RconError(RuntimeError):
    """RCON 异常基类（保留既有调用方捕获兼容性）。"""


class RconValidationError(RconError):
    """RCON 本地参数校验异常（如非回环地址、命令超长或含 NUL 字节）；不触碰底层连接。"""


class RconTransportError(RconError):
    """RCON 传输层异常（未连接、连接被关闭、网络断连或套接字超时等基础设施通信故障）。"""


class RconProtocolError(RconError):
    """RCON 协议或认证异常（认证失败、响应包长度非法或响应 ID 失同步等基础设施协议故障）。"""


def strip_formatting_codes(text: str) -> str:
    """移除可能残留的 § 格式化颜色码。"""
    return _SECTION_CODE_RE.sub("", text)


_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def assert_loopback_host(host: str) -> None:
    """限制 RCON 仅可连接本机回环地址，防止测试工具误连外部或生产服务器。"""
    if not isinstance(host, str) or host.strip().lower() not in _LOOPBACK_HOSTS:
        raise RconValidationError(f"出于隔离安全限制，RCON 仅允许连接本机回环地址，拒绝 host={host!r}")


class RconClient:
    """面向隔离测试服的同步锁步 RCON 客户端。"""

    def __init__(self, host: str, port: int, password: str, timeout: float = 10.0) -> None:
        assert_loopback_host(host)
        self.host = host
        self.port = port
        self.password = password
        self.timeout = timeout
        self._sock: Optional[socket.socket] = None
        self._next_id = 1

    def connect(self) -> None:
        """建立 TCP 连接并完成 RCON 认证。"""
        self.close()
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(self.timeout)
        except OSError as exc:
            raise RconTransportError(f"无法建立 RCON TCP 连接 ({self.host}:{self.port}): {exc}") from exc
        self._sock = sock

        try:
            req_id = self._alloc_id()
            self._send_packet(req_id, PACKET_TYPE_AUTH, self.password)
            resp_id, resp_type, _ = self._recv_packet()
        except Exception:
            self.close()
            raise

        # Minecraft RCON 认证成功返回 (req_id, type=2)，失败返回 (-1, type=2)
        if resp_id == -1 or resp_id != req_id or resp_type != PACKET_TYPE_EXEC:
            self.close()
            raise RconProtocolError(
                f"RCON 认证失败: host={self.host}:{self.port}, resp_id={resp_id}, resp_type={resp_type}"
            )

    def close(self) -> None:
        """关闭 RCON 连接。"""
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    @property
    def connected(self) -> bool:
        return self._sock is not None

    def command(self, cmd: str, timeout: Optional[float] = None) -> str:
        """同步执行单条服务端命令并返回完整响应文本。"""
        if not isinstance(cmd, str):
            raise RconValidationError(f"RCON 命令必须为字符串，实际类型: {type(cmd).__name__}")

        normalized = cmd.lstrip("/")
        if "\x00" in normalized:
            raise RconValidationError("RCON 命令包含非法 NUL 字节，已拒绝发送")

        encoded_len = len(normalized.encode("utf-8"))
        if encoded_len > MAX_COMMAND_UTF8_BYTES:
            raise RconValidationError(
                f"RCON 命令超出入站长度限制（{encoded_len} > {MAX_COMMAND_UTF8_BYTES} 字节）: {normalized[:80]}..."
            )

        if self._sock is None:
            raise RconTransportError("RCON 尚未连接")

        old_timeout = self._sock.gettimeout()
        if timeout is not None:
            self._sock.settimeout(timeout)

        try:
            req_id = self._alloc_id()
            self._send_packet(req_id, PACKET_TYPE_EXEC, normalized)
            resp_id, _, payload = self._recv_packet()
            if resp_id != req_id:
                raise RconProtocolError(f"RCON 响应 ID 不匹配: expected={req_id}, actual={resp_id}")

            chunks = [payload]
            # 仅当收到满 4096 字符分片时才继续排空后续分片（避免流水线发送触发服务端断链）
            if len(payload) >= RCON_RESPONSE_CHUNK_CHARS:
                while True:
                    try:
                        ready, _, _ = select.select([self._sock], [], [], 0.05)
                    except OSError as exc:
                        raise RconTransportError(f"RCON 轮询多包响应失败: {exc}") from exc
                    if ready:
                        next_id, _, next_payload = self._recv_packet()
                        if next_id != req_id:
                            raise RconProtocolError(
                                f"RCON 多包续片 ID 不匹配: expected={req_id}, actual={next_id}"
                            )
                        chunks.append(next_payload)
                        if len(next_payload) < RCON_RESPONSE_CHUNK_CHARS:
                            break
                    else:
                        # 精确 4096 倍数场景：此时服务端已完成本轮发送，发哨兵包确认排空
                        sentinel_id = self._alloc_id()
                        self._send_packet(sentinel_id, PACKET_TYPE_RESPONSE, "")
                        while True:
                            sid, _, spayload = self._recv_packet()
                            if sid == sentinel_id:
                                break
                            if sid == req_id:
                                chunks.append(spayload)
                            else:
                                raise RconProtocolError(
                                    f"RCON 哨兵排空收到意外响应 ID: expected={req_id} 或 {sentinel_id}, actual={sid}"
                                )
                        break

            return "".join(chunks)
        finally:
            if self._sock is not None and timeout is not None:
                try:
                    self._sock.settimeout(old_timeout)
                except OSError:
                    pass

    def _alloc_id(self) -> int:
        req_id = self._next_id
        self._next_id = (self._next_id % 0x7FFF_0000) + 1
        return req_id

    def _send_packet(self, req_id: int, packet_type: int, payload: str) -> None:
        assert self._sock is not None
        body = payload.encode("utf-8")
        # 包体 = request_id(4) + type(4) + payload + \x00\x00(2)
        packet_len = 4 + 4 + len(body) + 2
        frame = struct.pack("<iii", packet_len, req_id, packet_type) + body + b"\x00\x00"
        try:
            self._sock.sendall(frame)
        except OSError as exc:
            raise RconTransportError(f"RCON 发送数据包失败: {type(exc).__name__}: {exc}") from exc

    def _recv_exact(self, size: int) -> bytes:
        assert self._sock is not None
        buf = bytearray()
        while len(buf) < size:
            try:
                chunk = self._sock.recv(size - len(buf))
            except OSError as exc:
                raise RconTransportError(f"RCON 读取数据包失败: {type(exc).__name__}: {exc}") from exc
            if not chunk:
                raise RconTransportError("RCON 连接被服务端关闭")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_packet(self) -> tuple[int, int, str]:
        header = self._recv_exact(4)
        (packet_len,) = struct.unpack("<i", header)
        if packet_len < 10 or packet_len > 1024 * 1024:
            raise RconProtocolError(f"非法的 RCON 响应包长度: {packet_len}")
        data = self._recv_exact(packet_len)
        req_id, packet_type = struct.unpack("<ii", data[:8])
        # 末尾保留两个 NUL 字节
        payload_bytes = data[8:-2]
        return req_id, packet_type, payload_bytes.decode("utf-8", errors="replace")
