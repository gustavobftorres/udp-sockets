# Trabalho de Redes — Transferência confiável sobre UDP em Python

Este projeto implementa dois programas usando `socket UDP`:

- `udp_sender.py`: transmissor
- `udp_receiver.py`: receptor

A comunicação é feita via UDP, mas com recursos típicos de TCP implementados manualmente:
- 3-way handshake
- pacotes DATA com payload de aproximadamente 1 kB
- cabeçalho próprio
- número de sequência
- checksum CRC32
- ACKs enviados pelo receptor
- timer e timeout no remetente
- retransmissão de pacotes perdidos/corrompidos
- cálculo dinâmico de timeout por medições de RTT
- simulação aleatória de perda e corrupção de pacotes

## Arquivos

```text
common.py             # protocolo, cabeçalho, checksum e serialização
udp_sender.py         # transmissor UDP confiável
udp_receiver.py       # receptor UDP confiável
make_test_file.py     # gera arquivo grande para teste
roteiro_video.md      # roteiro sugerido para apresentação
```

## Como executar

### 1. Gerar arquivo grande

```bash
python make_test_file.py --output arquivo_grande.bin --mb 30
```

### 2. Rodar o receptor

Em um terminal:

```bash
python udp_receiver.py --host 0.0.0.0 --port 9000 --output-dir recebidos
```

### 3. Rodar o transmissor

Em outro terminal, na mesma máquina:

```bash
python udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000
```

### 4. Testar com perda e corrupção simuladas

```bash
python udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000 --loss-rate 0.03 --corrupt-rate 0.02
```

Nesse exemplo:
- `--loss-rate 0.03`: aproximadamente 3% dos pacotes DATA serão simulados como perdidos.
- `--corrupt-rate 0.02`: aproximadamente 2% dos pacotes DATA serão enviados com erro proposital de checksum.

## Como provar que o arquivo chegou corretamente

No macOS/Linux:

```bash
shasum -a 256 arquivo_grande.bin
shasum -a 256 recebidos/arquivo_grande.bin
```

Os hashes devem ser iguais.

No Windows PowerShell:

```powershell
Get-FileHash arquivo_grande.bin -Algorithm SHA256
Get-FileHash recebidos\arquivo_grande.bin -Algorithm SHA256
```

## Explicação do protocolo

### Cabeçalho

O cabeçalho tem os seguintes campos:

| Campo | Tamanho | Função |
|---|---:|---|
| magic | 4 bytes | Identifica o protocolo como `RUDP` |
| version | 1 byte | Versão do protocolo |
| type | 1 byte | SYN, SYN_ACK, ACK, DATA, FIN ou FIN_ACK |
| seq | 4 bytes | Número de sequência do pacote |
| ack | 4 bytes | Número reconhecido pelo ACK |
| length | 2 bytes | Tamanho do payload |
| checksum | 4 bytes | CRC32 do cabeçalho + payload |

### Handshake

1. O transmissor envia `SYN` com metadados do arquivo.
2. O receptor responde `SYN_ACK`.
3. O transmissor responde `ACK`.

Após isso, a transferência dos dados começa.

### Transferência

- O arquivo é dividido em pedaços de `chunk-size`, por padrão 1000 bytes.
- Cada pedaço vira um pacote `DATA`.
- O receptor valida o checksum.
- Se estiver correto, envia `ACK` daquele número de sequência.
- Se estiver corrompido, descarta e não envia ACK.
- O transmissor retransmite se o ACK não chegar antes do timeout.

### Timeout dinâmico

O transmissor calcula o timeout a partir de medições de RTT:

```text
EstimatedRTT = 0.875 * EstimatedRTT + 0.125 * SampleRTT
DevRTT       = 0.75  * DevRTT       + 0.25  * |SampleRTT - EstimatedRTT|
Timeout      = EstimatedRTT + 4 * DevRTT
```

Para evitar estimativas erradas, pacotes retransmitidos não são usados para atualizar o RTT.

## Observação

A implementação usa stop-and-wait ARQ: envia um pacote DATA, espera o ACK correspondente e só então envia o próximo. Essa escolha deixa o comportamento de timeout e retransmissão simples de demonstrar e explicar no vídeo.
