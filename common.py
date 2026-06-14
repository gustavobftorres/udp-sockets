"""
common.py — utilidades compartilhadas para o trabalho de Redes.

Protocolo implementado sobre UDP:
- 3-way handshake: SYN -> SYN_ACK -> ACK
- DATA com número de sequência e CRC32
- ACK individual para cada DATA recebido corretamente
- FIN -> FIN_ACK para encerramento
"""

from __future__ import annotations

import json
import struct
import zlib
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

MAGIC = b"RUDP"
VERSION = 1

# magic(4), version(1), type(1), seq(4), ack(4), length(2), checksum(4)
HEADER_FORMAT = "!4sBBIIHI"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
MAX_UDP_PAYLOAD = 1200


class PacketType(IntEnum):
    SYN = 1
    SYN_ACK = 2
    ACK = 3
    DATA = 4
    FIN = 5
    FIN_ACK = 6


@dataclass
class Packet:
    packet_type: PacketType
    seq: int = 0
    ack: int = 0
    payload: bytes = b""
    checksum: int = 0


class PacketError(Exception):
    """Erro de validação de pacote."""


def _crc32(packet_type: PacketType, seq: int, ack: int, payload: bytes) -> int:
    """Calcula CRC32 do cabeçalho com checksum zerado + payload."""
    header_zero_checksum = struct.pack(
        HEADER_FORMAT,
        MAGIC,
        VERSION,
        int(packet_type),
        seq,
        ack,
        len(payload),
        0,
    )
    return zlib.crc32(header_zero_checksum + payload) & 0xFFFFFFFF


def make_packet(packet_type: PacketType, seq: int = 0, ack: int = 0, payload: bytes = b"") -> bytes:
    """Serializa um pacote válido."""
    if len(payload) > 65535:
        raise ValueError("Payload grande demais para o campo length do cabeçalho.")

    checksum = _crc32(packet_type, seq, ack, payload)
    header = struct.pack(
        HEADER_FORMAT,
        MAGIC,
        VERSION,
        int(packet_type),
        seq,
        ack,
        len(payload),
        checksum,
    )
    return header + payload


def parse_packet(data: bytes, validate_checksum: bool = True) -> Packet:
    """Desserializa e valida um pacote."""
    if len(data) < HEADER_SIZE:
        raise PacketError("Pacote menor que o cabeçalho.")

    magic, version, raw_type, seq, ack, length, received_checksum = struct.unpack(
        HEADER_FORMAT, data[:HEADER_SIZE]
    )

    if magic != MAGIC:
        raise PacketError("Magic inválido.")
    if version != VERSION:
        raise PacketError("Versão incompatível.")
    if len(data) != HEADER_SIZE + length:
        raise PacketError("Tamanho informado no cabeçalho não bate com o pacote recebido.")

    try:
        packet_type = PacketType(raw_type)
    except ValueError as exc:
        raise PacketError("Tipo de pacote desconhecido.") from exc

    payload = data[HEADER_SIZE:]

    if validate_checksum:
        expected_checksum = _crc32(packet_type, seq, ack, payload)
        if expected_checksum != received_checksum:
            raise PacketError(
                f"Checksum inválido. esperado={expected_checksum} recebido={received_checksum}"
            )

    return Packet(
        packet_type=packet_type,
        seq=seq,
        ack=ack,
        payload=payload,
        checksum=received_checksum,
    )


def corrupt_packet(data: bytes) -> bytes:
    """
    Corrompe propositalmente 1 byte do payload.
    Se não houver payload, corrompe o último byte do pacote.
    """
    if not data:
        return data

    mutable = bytearray(data)
    index = HEADER_SIZE if len(mutable) > HEADER_SIZE else len(mutable) - 1
    mutable[index] ^= 0xFF
    return bytes(mutable)


def encode_json(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def decode_json(payload: bytes) -> dict:
    return json.loads(payload.decode("utf-8"))
