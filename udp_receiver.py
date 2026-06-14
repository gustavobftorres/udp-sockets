"""
udp_receiver.py — receptor UDP confiável.

Exemplo:
    python udp_receiver.py --host 0.0.0.0 --port 9000 --output-dir recebidos

O receptor:
- espera SYN com metadados
- responde SYN_ACK
- espera ACK final do handshake
- recebe DATA
- valida checksum
- envia ACK para cada DATA válido
- aceita chegada fora de ordem, usando buffer
- grava o arquivo na ordem correta
- responde FIN_ACK ao final
"""

from __future__ import annotations

import argparse
import socket
import time
from pathlib import Path

from common import (
    PacketType,
    decode_json,
    make_packet,
    parse_packet,
    PacketError,
)


def safe_output_path(output_dir: Path, file_name: str) -> Path:
    """Evita sobrescrever arquivo existente."""
    output_dir.mkdir(parents=True, exist_ok=True)
    original = output_dir / Path(file_name).name

    if not original.exists():
        return original

    stem = original.stem
    suffix = original.suffix
    counter = 1

    while True:
        candidate = output_dir / f"{stem}_recebido_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def receive_file(host: str, port: int, output_dir: Path) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, port))

    print(f"[RECEPTOR] aguardando conexões UDP em {host}:{port}")

    metadata = None
    sender_addr = None

    # Handshake: SYN -> SYN_ACK -> ACK
    while True:
        data, addr = sock.recvfrom(4096)

        try:
            packet = parse_packet(data)
        except PacketError as exc:
            print(f"[HANDSHAKE] pacote inválido ignorado: {exc}")
            continue

        if packet.packet_type == PacketType.SYN:
            metadata = decode_json(packet.payload)
            sender_addr = addr
            print(f"[HANDSHAKE] SYN recebido de {addr}. Metadados: {metadata}")

            syn_ack = make_packet(PacketType.SYN_ACK, seq=100, ack=packet.seq)
            sock.sendto(syn_ack, addr)
            print("[HANDSHAKE] SYN_ACK enviado.")
            break

    sock.settimeout(2.0)
    while True:
        try:
            data, addr = sock.recvfrom(4096)
            packet = parse_packet(data)
        except socket.timeout:
            print("[HANDSHAKE] ACK final não chegou. Reenviando SYN_ACK.")
            syn_ack = make_packet(PacketType.SYN_ACK, seq=100, ack=0)
            sock.sendto(syn_ack, sender_addr)
            continue
        except PacketError as exc:
            print(f"[HANDSHAKE] pacote inválido ignorado: {exc}")
            continue

        if addr == sender_addr and packet.packet_type == PacketType.ACK and packet.ack == 100:
            print("[HANDSHAKE] ACK final recebido. Conexão lógica estabelecida.")
            break

    file_name = metadata["file_name"]
    file_size = int(metadata["file_size"])
    total_packets = int(metadata["total_packets"])
    output_path = safe_output_path(output_dir, file_name)

    expected_seq = 1
    buffer = {}
    received_unique = set()
    checksum_errors = 0
    duplicate_packets = 0
    out_of_order_packets = 0

    start_time = time.monotonic()

    print(
        f"[RECEPÇÃO] salvando em {output_path} "
        f"esperados={total_packets} pacotes tamanho={file_size} bytes"
    )

    sock.settimeout(None)

    with output_path.open("wb") as f:
        while True:
            data, addr = sock.recvfrom(4096)

            if addr != sender_addr:
                print(f"[AVISO] pacote de outro endereço ignorado: {addr}")
                continue

            try:
                packet = parse_packet(data)
            except PacketError as exc:
                checksum_errors += 1
                print(f"[ERRO] pacote descartado por falha de validação/checksum: {exc}")
                # Não manda ACK: força timeout no transmissor.
                continue

            if packet.packet_type == PacketType.DATA:
                seq = packet.seq

                if seq in received_unique:
                    duplicate_packets += 1
                    print(f"[DUPLICADO] seq={seq}. Reenviando ACK.")
                else:
                    received_unique.add(seq)
                    buffer[seq] = packet.payload

                    if seq != expected_seq:
                        out_of_order_packets += 1
                        print(f"[FORA DE ORDEM] chegou seq={seq}, esperado={expected_seq}. Guardado no buffer.")
                    else:
                        if seq <= 10 or seq % 200 == 0 or seq == total_packets:
                            print(f"[DATA] seq={seq} recebido corretamente.")

                ack = make_packet(PacketType.ACK, ack=seq)
                sock.sendto(ack, sender_addr)

                # Escreve todos os pacotes contíguos já disponíveis.
                while expected_seq in buffer:
                    f.write(buffer.pop(expected_seq))
                    expected_seq += 1

                if len(received_unique) % 200 == 0:
                    progress = 100 * len(received_unique) / total_packets
                    print(f"[PROGRESSO] {len(received_unique)}/{total_packets} pacotes únicos ({progress:.1f}%)")

            elif packet.packet_type == PacketType.FIN:
                if expected_seq == total_packets + 1:
                    fin_ack = make_packet(PacketType.FIN_ACK, ack=packet.seq)
                    sock.sendto(fin_ack, sender_addr)
                    print("[FIN] FIN recebido e arquivo completo. FIN_ACK enviado.")
                    break
                else:
                    missing = total_packets - (expected_seq - 1)
                    print(f"[FIN] recebido antes do arquivo completo. Ainda faltam {missing} pacotes contíguos.")
                    # Não encerra: ainda espera retransmissões.

    elapsed = time.monotonic() - start_time
    actual_size = output_path.stat().st_size

    print("\n===== RESUMO DO RECEPTOR =====")
    print(f"Arquivo salvo em: {output_path}")
    print(f"Tamanho esperado: {file_size} bytes")
    print(f"Tamanho recebido: {actual_size} bytes")
    print(f"Pacotes únicos recebidos: {len(received_unique)}")
    print(f"Erros de checksum/validação: {checksum_errors}")
    print(f"Pacotes duplicados: {duplicate_packets}")
    print(f"Pacotes fora de ordem: {out_of_order_packets}")
    print(f"Tempo de recepção: {elapsed:.2f}s")

    if actual_size == file_size:
        print("[OK] arquivo reconstruído com o tamanho esperado.")
    else:
        print("[AVISO] tamanho final diferente do esperado.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Receptor UDP confiável.")
    parser.add_argument("--host", default="0.0.0.0", help="Host/IP local para bind.")
    parser.add_argument("--port", default=9000, type=int, help="Porta UDP local.")
    parser.add_argument("--output-dir", default=Path("recebidos"), type=Path, help="Diretório de saída.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    receive_file(args.host, args.port, args.output_dir)


if __name__ == "__main__":
    main()
