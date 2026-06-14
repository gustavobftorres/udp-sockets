"""
udp_sender.py — transmissor UDP confiável.

Exemplo:
    python udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 \
        --chunk-size 1000 --loss-rate 0.03 --corrupt-rate 0.02

O programa implementa:
- 3-way handshake
- pacotes DATA de ~1 kB
- número de sequência
- checksum CRC32
- ACKs do receptor
- timeout e retransmissão
- cálculo dinâmico de timeout por medições de RTT
- simulação aleatória de perda e corrupção

Estratégia de confiabilidade usada: stop-and-wait ARQ.
Ou seja: envia um DATA, espera o ACK correspondente e só então envia o próximo DATA.
"""

from __future__ import annotations

import argparse
import math
import random
import socket
import time
from pathlib import Path

from common import (
    PacketType,
    corrupt_packet,
    encode_json,
    make_packet,
    parse_packet,
    PacketError,
)


class RttEstimator:
    """
    Estimador inspirado no TCP:
        EstimatedRTT = (1-alpha) * EstimatedRTT + alpha * SampleRTT
        DevRTT       = (1-beta)  * DevRTT       + beta  * |SampleRTT - EstimatedRTT|
        Timeout      = EstimatedRTT + 4 * DevRTT

    Seguindo a ideia de Karn, só usamos amostras de pacotes que não foram retransmitidos.
    """
    def __init__(self, initial_timeout: float = 0.5):
        self.alpha = 0.125
        self.beta = 0.25
        self.estimated_rtt = None
        self.dev_rtt = 0.0
        self.timeout = initial_timeout

    def update(self, sample_rtt: float) -> None:
        if self.estimated_rtt is None:
            self.estimated_rtt = sample_rtt
            self.dev_rtt = sample_rtt / 2
        else:
            self.dev_rtt = (1 - self.beta) * self.dev_rtt + self.beta * abs(sample_rtt - self.estimated_rtt)
            self.estimated_rtt = (1 - self.alpha) * self.estimated_rtt + self.alpha * sample_rtt

        self.timeout = self.estimated_rtt + 4 * self.dev_rtt
        self.timeout = max(0.05, min(self.timeout, 5.0))

    def backoff(self) -> None:
        self.timeout = min(self.timeout * 2, 5.0)


def send_with_simulation(
    sock: socket.socket,
    packet: bytes,
    address,
    loss_rate: float,
    corrupt_rate: float,
    seq: int,
) -> str:
    """
    Envia um pacote DATA podendo simular perda/corrupção.
    Retorna: 'sent', 'lost' ou 'corrupted'.
    """
    draw = random.random()

    if draw < loss_rate:
        print(f"[SIMULAÇÃO] pacote seq={seq} perdido: não foi enviado")
        return "lost"

    if draw < loss_rate + corrupt_rate:
        print(f"[SIMULAÇÃO] pacote seq={seq} corrompido antes do envio")
        sock.sendto(corrupt_packet(packet), address)
        return "corrupted"

    sock.sendto(packet, address)
    return "sent"


def wait_for_packet(sock: socket.socket):
    data, addr = sock.recvfrom(4096)
    return parse_packet(data), addr


def handshake(sock: socket.socket, receiver_addr, file_path: Path, chunk_size: int, total_packets: int) -> None:
    metadata = {
        "file_name": file_path.name,
        "file_size": file_path.stat().st_size,
        "chunk_size": chunk_size,
        "total_packets": total_packets,
    }

    syn = make_packet(PacketType.SYN, seq=0, payload=encode_json(metadata))
    sock.settimeout(0.5)

    while True:
        print("[HANDSHAKE] enviando SYN com metadados do arquivo...")
        sock.sendto(syn, receiver_addr)

        try:
            packet, _ = wait_for_packet(sock)
        except (socket.timeout, PacketError) as exc:
            print(f"[HANDSHAKE] sem SYN_ACK válido ({exc}); reenviando SYN.")
            continue

        if packet.packet_type == PacketType.SYN_ACK and packet.ack == 0:
            print("[HANDSHAKE] SYN_ACK recebido. Enviando ACK final.")
            ack = make_packet(PacketType.ACK, seq=0, ack=packet.seq)
            sock.sendto(ack, receiver_addr)
            return


def finish(sock: socket.socket, receiver_addr, fin_seq: int) -> None:
    fin = make_packet(PacketType.FIN, seq=fin_seq)
    sock.settimeout(0.5)

    while True:
        print("[FIN] enviando FIN...")
        sock.sendto(fin, receiver_addr)

        try:
            packet, _ = wait_for_packet(sock)
        except (socket.timeout, PacketError) as exc:
            print(f"[FIN] sem FIN_ACK válido ({exc}); reenviando FIN.")
            continue

        if packet.packet_type == PacketType.FIN_ACK and packet.ack == fin_seq:
            print("[FIN] FIN_ACK recebido. Transferência encerrada.")
            return


def transmit_file(
    host: str,
    port: int,
    file_path: Path,
    chunk_size: int,
    loss_rate: float,
    corrupt_rate: float,
) -> None:
    receiver_addr = (host, port)
    file_size = file_path.stat().st_size
    total_packets = math.ceil(file_size / chunk_size)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    handshake(sock, receiver_addr, file_path, chunk_size, total_packets)

    print(
        f"[ENVIO] arquivo={file_path} tamanho={file_size} bytes "
        f"pacotes={total_packets} chunk={chunk_size} bytes estratégia=stop-and-wait"
    )

    rtt = RttEstimator(initial_timeout=0.5)
    acked_count = 0
    retransmissions = 0
    simulated_losses = 0
    simulated_corruptions = 0

    start_time = time.monotonic()

    with file_path.open("rb") as f:
        for seq in range(1, total_packets + 1):
            payload = f.read(chunk_size)
            packet = make_packet(PacketType.DATA, seq=seq, payload=payload)
            attempts = 0
            first_send_status = None

            while True:
                if attempts == 0:
                    status = send_with_simulation(
                        sock, packet, receiver_addr, loss_rate, corrupt_rate, seq
                    )
                    first_send_status = status

                    if status == "lost":
                        simulated_losses += 1
                    elif status == "corrupted":
                        simulated_corruptions += 1
                else:
                    print(f"[RETRANSMISSÃO] reenviando seq={seq}")
                    sock.sendto(packet, receiver_addr)

                sent_at = time.monotonic()
                sock.settimeout(rtt.timeout)

                try:
                    while True:
                        ack_packet, _ = wait_for_packet(sock)

                        if ack_packet.packet_type == PacketType.ACK and ack_packet.ack == seq:
                            sample_rtt = time.monotonic() - sent_at

                            # Karn: só atualiza RTT se o primeiro envio foi normal e não houve retransmissão.
                            if attempts == 0 and first_send_status == "sent":
                                rtt.update(sample_rtt)
                                if seq <= 10 or seq % 200 == 0 or seq == total_packets:
                                    print(
                                        f"[ACK/RTT] seq={seq} SampleRTT={sample_rtt:.4f}s "
                                        f"TimeoutAtual={rtt.timeout:.4f}s"
                                    )
                            else:
                                if seq <= 10 or seq % 200 == 0 or seq == total_packets:
                                    print(f"[ACK] seq={seq} recebido após erro/retransmissão; RTT não usado.")

                            acked_count += 1
                            break

                        # ACK antigo ou de outro pacote: ignora.
                    break

                except socket.timeout:
                    elapsed = time.monotonic() - sent_at
                    print(
                        f"[TIMEOUT] seq={seq} sem ACK por {elapsed:.4f}s "
                        f"(limite={rtt.timeout:.4f}s)."
                    )
                    retransmissions += 1
                    attempts += 1
                    rtt.backoff()

                except PacketError as exc:
                    print(f"[AVISO] pacote de controle inválido ignorado: {exc}")

            if seq % 200 == 0 or seq == total_packets:
                progress = 100 * seq / total_packets
                print(f"[PROGRESSO] {seq}/{total_packets} pacotes confirmados ({progress:.1f}%)")

    elapsed = time.monotonic() - start_time
    finish(sock, receiver_addr, fin_seq=total_packets + 1)

    print("\n===== RESUMO DO TRANSMISSOR =====")
    print(f"Pacotes DATA: {total_packets}")
    print(f"ACKs recebidos: {acked_count}")
    print(f"Retransmissões reais: {retransmissions}")
    print(f"Perdas simuladas: {simulated_losses}")
    print(f"Corrupções simuladas: {simulated_corruptions}")
    print(f"Tempo total: {elapsed:.2f}s")
    print(f"Throughput aproximado: {(file_size / max(elapsed, 1e-9)) / (1024 * 1024):.2f} MB/s")
    print(f"Timeout final calculado: {rtt.timeout:.4f}s")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Transmissor UDP confiável.")
    parser.add_argument("--file", required=True, type=Path, help="Arquivo a ser transmitido.")
    parser.add_argument("--host", default="127.0.0.1", help="IP/host do receptor.")
    parser.add_argument("--port", default=9000, type=int, help="Porta UDP do receptor.")
    parser.add_argument("--chunk-size", default=1000, type=int, help="Tamanho do payload DATA em bytes.")
    parser.add_argument("--loss-rate", default=0.0, type=float, help="Probabilidade de simular perda de DATA.")
    parser.add_argument("--corrupt-rate", default=0.0, type=float, help="Probabilidade de simular corrupção de DATA.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not args.file.exists():
        raise SystemExit(f"Arquivo não encontrado: {args.file}")
    if args.chunk_size <= 0 or args.chunk_size > 1400:
        raise SystemExit("Use um chunk-size entre 1 e 1400 bytes.")
    if not (0 <= args.loss_rate <= 1 and 0 <= args.corrupt_rate <= 1):
        raise SystemExit("loss-rate e corrupt-rate precisam estar entre 0 e 1.")
    if args.loss_rate + args.corrupt_rate > 1:
        raise SystemExit("loss-rate + corrupt-rate não pode passar de 1.")

    transmit_file(
        host=args.host,
        port=args.port,
        file_path=args.file,
        chunk_size=args.chunk_size,
        loss_rate=args.loss_rate,
        corrupt_rate=args.corrupt_rate,
    )


if __name__ == "__main__":
    main()
