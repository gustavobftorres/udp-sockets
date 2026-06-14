# Trabalho de Redes - Transferencia confiavel sobre UDP

Este repositorio contem a implementacao do trabalho da disciplina de Redes de Computadores: transmitir um arquivo grande usando sockets UDP em Python, adicionando manualmente mecanismos de confiabilidade parecidos com os do TCP.

UDP, por padrao, nao garante entrega, ordem, integridade, retransmissao nem conexao. Por isso, este projeto implementa uma pequena camada de protocolo confiavel sobre UDP, com handshake, cabecalho proprio, checksum, ACKs, temporizador, timeout, retransmissao, calculo dinamico de timeout por RTT e simulacao de erros.

## Requisitos atendidos

| Requisito do trabalho | Onde aparece |
|---|---|
| Dois programas usando socket UDP | `udp_sender.py` e `udp_receiver.py` |
| Implementacao obrigatoria em Python | Todos os arquivos principais sao `.py` |
| Transmissao de arquivo grande | `make_test_file.py` gera arquivos de dezenas de MB |
| Setup inicial tipo 3-way handshake | `SYN -> SYN_ACK -> ACK` |
| Pacotes de tamanho tipico de 1 kB | `--chunk-size 1000` |
| Cabecalho nos pacotes | Definido em `common.py` |
| Numero de sequencia | Campo `seq` |
| Checksum | CRC32 no campo `checksum` |
| Timer e timeout no remetente | `udp_sender.py` |
| ACKs enviados pelo receptor | `udp_receiver.py` |
| Retransmissao em caso de perda ou timeout | `udp_sender.py` |
| Timeout dinamico por RTT | Classe `RttEstimator` em `udp_sender.py` |
| Simulacao de erros | `--loss-rate` e `--corrupt-rate` |

## Estrutura do projeto

```text
common.py             # Protocolo, tipos de pacote, cabecalho, checksum e serializacao
udp_sender.py         # Transmissor UDP confiavel
udp_receiver.py       # Receptor UDP confiavel
make_test_file.py     # Gerador de arquivo binario grande para teste
roteiro_video.md      # Roteiro sugerido para a apresentacao em video
README.md             # Este arquivo
```

## Protocolo implementado

A estrategia usada e Stop-and-Wait ARQ:

1. O transmissor envia um pacote `DATA`.
2. O receptor valida o pacote.
3. Se o pacote estiver correto, o receptor envia `ACK`.
4. O transmissor so envia o proximo pacote depois de receber o `ACK` esperado.
5. Se o `ACK` nao chegar antes do timeout, o transmissor retransmite o pacote.

Essa estrategia e mais simples que uma implementacao com janela deslizante, mas atende ao objetivo do trabalho e facilita demonstrar timeout, ACK e retransmissao.

## Tipos de pacote

| Tipo | Funcao |
|---|---|
| `SYN` | Inicia a conexao logica e envia metadados do arquivo |
| `SYN_ACK` | Resposta do receptor ao `SYN` |
| `ACK` | Confirma handshake ou recebimento de um pacote `DATA` |
| `DATA` | Carrega um pedaco do arquivo |
| `FIN` | Solicita encerramento da transferencia |
| `FIN_ACK` | Confirma encerramento |

## Cabecalho dos pacotes

O cabecalho e definido em `common.py` com o formato:

```text
magic(4), version(1), type(1), seq(4), ack(4), length(2), checksum(4)
```

| Campo | Tamanho | Funcao |
|---|---:|---|
| `magic` | 4 bytes | Identifica o protocolo como `RUDP` |
| `version` | 1 byte | Versao do protocolo |
| `type` | 1 byte | Tipo do pacote |
| `seq` | 4 bytes | Numero de sequencia |
| `ack` | 4 bytes | Numero reconhecido pelo ACK |
| `length` | 2 bytes | Tamanho do payload |
| `checksum` | 4 bytes | CRC32 do cabecalho com checksum zerado + payload |

## Fluxo da conexao

### 1. Handshake

```text
Transmissor                         Receptor
    | -------- SYN ---------------> |
    | <------ SYN_ACK ------------- |
    | -------- ACK ---------------> |
```

O `SYN` carrega metadados do arquivo:

- nome do arquivo;
- tamanho em bytes;
- tamanho de cada bloco;
- quantidade total de pacotes.

### 2. Transferencia

```text
Transmissor                         Receptor
    | -------- DATA seq=1 --------> |
    | <------ ACK ack=1 ----------- |
    | -------- DATA seq=2 --------> |
    | <------ ACK ack=2 ----------- |
```

Se o pacote chega corrompido, o receptor descarta e nao envia ACK. Se o pacote e perdido, o receptor tambem nao envia ACK porque nao recebeu nada. Nos dois casos, o transmissor detecta timeout e retransmite.

### 3. Encerramento

```text
Transmissor                         Receptor
    | -------- FIN ---------------> |
    | <------ FIN_ACK ------------- |
```

## Timeout dinamico por RTT

O transmissor mede o tempo entre o envio de um pacote e o recebimento do ACK correspondente. Essa medida e o `SampleRTT`.

O timeout e atualizado dinamicamente com uma formula inspirada no TCP:

```text
EstimatedRTT = 0.875 * EstimatedRTT + 0.125 * SampleRTT
DevRTT       = 0.75  * DevRTT       + 0.25  * |SampleRTT - EstimatedRTT|
Timeout      = EstimatedRTT + 4 * DevRTT
```

O programa tambem usa a ideia de Karn: pacotes retransmitidos nao entram no calculo do RTT, porque nao da para saber se o ACK recebido corresponde ao envio original ou a retransmissao.

## Pre-requisitos

- Python 3.9 ou superior.
- Nao ha dependencias externas obrigatorias.
- Os comandos abaixo funcionam em macOS, Linux e Windows, ajustando apenas o comando de hash quando necessario.

Verificar versao do Python:

```bash
python3 --version
```

Se no seu sistema o comando for `python` em vez de `python3`, substitua `python3` por `python` nos exemplos.

## Comandos principais

### 1. Gerar um arquivo grande

Gera um arquivo de 30 MB:

```bash
python3 make_test_file.py --output arquivo_grande.bin --mb 30
```

Gerar um arquivo menor para testes rapidos:

```bash
python3 make_test_file.py --output teste_1mb.bin --mb 1
```

### 2. Rodar o receptor

Abra um terminal e execute:

```bash
python3 udp_receiver.py --host 0.0.0.0 --port 9000 --output-dir recebidos
```

Na mesma maquina, tambem pode usar `127.0.0.1`:

```bash
python3 udp_receiver.py --host 127.0.0.1 --port 9000 --output-dir recebidos
```

### 3. Rodar o transmissor sem erros simulados

Abra outro terminal e execute:

```bash
python3 udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000
```

### 4. Rodar o transmissor com perda e corrupcao simuladas

```bash
python3 udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000 --loss-rate 0.03 --corrupt-rate 0.02
```

Neste exemplo:

- `--loss-rate 0.03` simula perda de aproximadamente 3% dos pacotes `DATA`;
- `--corrupt-rate 0.02` simula corrupcao de aproximadamente 2% dos pacotes `DATA`.

Quando um erro e simulado, a saida mostra mensagens como:

```text
[SIMULACAO] pacote seq=151 perdido: nao foi enviado
[TIMEOUT] seq=151 sem ACK ...
[RETRANSMISSAO] reenviando seq=151
```

ou:

```text
[SIMULACAO] pacote seq=31 corrompido antes do envio
[ERRO] pacote descartado por falha de validacao/checksum ...
[TIMEOUT] seq=31 sem ACK ...
[RETRANSMISSAO] reenviando seq=31
```

## Opcoes dos programas

### `udp_sender.py`

```bash
python3 udp_sender.py --help
```

Opcoes:

| Opcao | Padrao | Descricao |
|---|---:|---|
| `--file` | obrigatorio | Arquivo que sera enviado |
| `--host` | `127.0.0.1` | IP/host do receptor |
| `--port` | `9000` | Porta UDP do receptor |
| `--chunk-size` | `1000` | Tamanho do payload de cada pacote `DATA` |
| `--loss-rate` | `0.0` | Probabilidade de simular perda |
| `--corrupt-rate` | `0.0` | Probabilidade de simular corrupcao |

### `udp_receiver.py`

```bash
python3 udp_receiver.py --help
```

Opcoes:

| Opcao | Padrao | Descricao |
|---|---:|---|
| `--host` | `0.0.0.0` | Host/IP local para bind |
| `--port` | `9000` | Porta UDP local |
| `--output-dir` | `recebidos` | Diretorio onde o arquivo recebido sera salvo |

### `make_test_file.py`

```bash
python3 make_test_file.py --help
```

Opcoes:

| Opcao | Padrao | Descricao |
|---|---:|---|
| `--output` | `arquivo_grande.bin` | Caminho do arquivo gerado |
| `--mb` | `30` | Tamanho do arquivo em megabytes |

## Validar que o arquivo chegou corretamente

### macOS ou Linux

```bash
shasum -a 256 arquivo_grande.bin
shasum -a 256 recebidos/arquivo_grande.bin
```

Os hashes precisam ser iguais.

Tambem e possivel usar `diff`:

```bash
diff arquivo_grande.bin recebidos/arquivo_grande.bin
```

Se o comando nao imprimir nada, os arquivos sao iguais.

### Windows PowerShell

```powershell
Get-FileHash arquivo_grande.bin -Algorithm SHA256
Get-FileHash recebidos\arquivo_grande.bin -Algorithm SHA256
```

Os hashes precisam ser iguais.

## Exemplos completos

### Teste rapido local com arquivo de 1 MB

Terminal 1:

```bash
python3 make_test_file.py --output teste_1mb.bin --mb 1
python3 udp_receiver.py --host 127.0.0.1 --port 9000 --output-dir recebidos
```

Terminal 2:

```bash
python3 udp_sender.py --file teste_1mb.bin --host 127.0.0.1 --port 9000 --chunk-size 1000
```

Validacao:

```bash
shasum -a 256 teste_1mb.bin recebidos/teste_1mb.bin
```

### Teste grande local com arquivo de 30 MB

Terminal 1:

```bash
python3 make_test_file.py --output arquivo_grande.bin --mb 30
python3 udp_receiver.py --host 127.0.0.1 --port 9000 --output-dir recebidos
```

Terminal 2:

```bash
python3 udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000
```

Validacao:

```bash
shasum -a 256 arquivo_grande.bin recebidos/arquivo_grande.bin
```

### Teste com perda e corrupcao

Terminal 1:

```bash
python3 udp_receiver.py --host 127.0.0.1 --port 9000 --output-dir recebidos
```

Terminal 2:

```bash
python3 udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000 --loss-rate 0.03 --corrupt-rate 0.02
```

Validacao:

```bash
shasum -a 256 arquivo_grande.bin recebidos/arquivo_grande.bin
```

## Saida esperada

Durante o envio, o transmissor mostra:

- progresso da transferencia;
- ACKs recebidos;
- amostras de RTT;
- timeout atual calculado;
- timeouts;
- retransmissoes;
- perdas e corrupcoes simuladas;
- resumo final com quantidade de pacotes, ACKs e throughput.

Durante a recepcao, o receptor mostra:

- handshake recebido;
- metadados do arquivo;
- pacotes recebidos;
- erros de checksum;
- progresso;
- confirmacao de `FIN`;
- resumo final com tamanho esperado e recebido.

No final, o receptor deve mostrar:

```text
[OK] arquivo reconstruido com o tamanho esperado.
```

E os hashes do arquivo original e recebido devem ser iguais.

## Observacoes importantes

- O receptor evita sobrescrever arquivos existentes. Se `recebidos/arquivo_grande.bin` ja existir, ele salva como `arquivo_grande_recebido_1.bin`, `arquivo_grande_recebido_2.bin` e assim por diante.
- Se isso acontecer, compare o hash com o nome real mostrado no resumo do receptor.
- A simulacao de erros acontece apenas em pacotes `DATA`, nao no handshake.
- O projeto usa Stop-and-Wait ARQ, entao e correto que exista apenas um pacote pendente de ACK por vez.
- Em rede local, o timeout calculado costuma ficar no limite minimo configurado, porque o RTT e muito baixo.

## Roteiro de demonstracao sugerido

1. Mostrar a estrutura dos arquivos.
2. Explicar o cabecalho em `common.py`.
3. Explicar o handshake `SYN -> SYN_ACK -> ACK`.
4. Rodar o receptor.
5. Rodar o transmissor sem erros.
6. Comparar o hash do arquivo original e recebido.
7. Rodar novamente com `--loss-rate` e `--corrupt-rate`.
8. Mostrar timeout e retransmissao aparecendo no terminal.
9. Comparar o hash novamente para provar que o arquivo chegou integro.

## Comandos usados em uma verificacao real

Estes comandos foram usados para validar o funcionamento local:

```bash
python3 udp_receiver.py --host 127.0.0.1 --port 19001 --output-dir /private/tmp/rudp_verify_clean
python3 udp_sender.py --file test.bin --host 127.0.0.1 --port 19001 --chunk-size 1000
shasum -a 256 test.bin /private/tmp/rudp_verify_clean/test.bin
```

```bash
python3 udp_receiver.py --host 127.0.0.1 --port 19002 --output-dir /private/tmp/rudp_verify_error
python3 udp_sender.py --file test.bin --host 127.0.0.1 --port 19002 --chunk-size 1000 --loss-rate 0.03 --corrupt-rate 0.02
shasum -a 256 test.bin /private/tmp/rudp_verify_error/test.bin
```

```bash
python3 udp_receiver.py --host 127.0.0.1 --port 19003 --output-dir /private/tmp/rudp_verify_large
python3 udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 19003 --chunk-size 1000
shasum -a 256 arquivo_grande.bin /private/tmp/rudp_verify_large/arquivo_grande.bin
```
