# Roteiro sugerido para o vídeo

## 1. Abertura

Olá, meu nome é [Nome do aluno 1].  
Olá, meu nome é [Nome do aluno 2].  
Olá, meu nome é [Nome do aluno 3].

Neste trabalho da disciplina de Redes de Computadores, implementamos uma transferência confiável de arquivo grande usando sockets UDP em Python. A ideia foi usar UDP, que originalmente não garante entrega, ordem ou integridade, e implementar manualmente mecanismos semelhantes aos do TCP.

## 2. Objetivo do trabalho

O objetivo do programa é transmitir um arquivo de algumas dezenas de megabytes de um transmissor para um receptor usando UDP.

Como UDP não possui conexão, confirmação, retransmissão nem controle de erro, implementamos:
- handshake inicial;
- pacotes com cabeçalho;
- número de sequência;
- checksum;
- ACKs;
- temporizador no transmissor;
- timeout;
- retransmissão;
- cálculo dinâmico de timeout baseado no RTT;
- simulação de perda e corrupção de pacotes.

## 3. Estrutura do projeto

O projeto está dividido em quatro arquivos principais.

O arquivo `common.py` contém a definição do protocolo: tipos de pacote, formato do cabeçalho, cálculo de checksum e funções para criar e interpretar pacotes.

O arquivo `udp_receiver.py` é o receptor. Ele espera uma conexão lógica via handshake, recebe os pacotes, valida o checksum, envia ACKs e reconstrói o arquivo.

O arquivo `udp_sender.py` é o transmissor. Ele lê o arquivo, divide em blocos de aproximadamente 1 kB, envia os pacotes, mede RTT, calcula timeout e retransmite pacotes quando necessário.

O arquivo `make_test_file.py` apenas gera um arquivo grande aleatório para teste.

## 4. Cabeçalho dos pacotes

Cada pacote possui um cabeçalho próprio. Os campos principais são:

- `magic`, que identifica nosso protocolo;
- `version`, que representa a versão;
- `type`, que indica se o pacote é SYN, SYN_ACK, ACK, DATA, FIN ou FIN_ACK;
- `seq`, que é o número de sequência;
- `ack`, que indica qual pacote está sendo reconhecido;
- `length`, que informa o tamanho do payload;
- `checksum`, calculado com CRC32.

O checksum permite que o receptor detecte se o pacote foi corrompido. Se houver erro, o pacote é descartado e nenhum ACK é enviado.

## 5. Handshake inicial

Antes de enviar o arquivo, o transmissor realiza um setup semelhante ao 3-way handshake.

Primeiro, o transmissor envia um pacote `SYN`, contendo metadados do arquivo, como nome, tamanho e quantidade de pacotes.

Depois, o receptor responde com `SYN_ACK`.

Por fim, o transmissor envia um `ACK`, confirmando o recebimento do `SYN_ACK`.

A partir desse ponto, os dois lados consideram a conexão lógica estabelecida e a transmissão de dados começa.

## 6. Transmissão de dados

O transmissor divide o arquivo em blocos de 1000 bytes, que são enviados como pacotes `DATA`.

Cada pacote recebe um número de sequência. O receptor usa esse número para saber a posição correta do bloco no arquivo final.

Quando um pacote chega corretamente, o receptor envia um `ACK` com o número daquele pacote. Como usamos stop-and-wait, o transmissor só envia o próximo pacote depois do ACK do pacote atual. Por isso, a ordem fica naturalmente controlada pelo número de sequência.

## 7. Timer, timeout e retransmissão

O transmissor mantém um temporizador para cada pacote enviado e ainda não confirmado.

Se um pacote não receber ACK dentro do tempo limite, ocorre timeout. Nesse caso, o transmissor considera que o pacote foi perdido ou que o ACK se perdeu, e então retransmite o mesmo pacote.

Isso garante confiabilidade mesmo usando UDP.

## 8. Timeout dinâmico por RTT

Para buscar a nota máxima, o timeout não é fixo. Ele é calculado dinamicamente a partir de medições do RTT.

Quando um pacote é enviado e depois recebe ACK, o transmissor mede o tempo entre envio e recebimento do ACK. Esse tempo é o `SampleRTT`.

O programa atualiza uma média suavizada do RTT e também uma estimativa de variação. O timeout é calculado como:

```text
Timeout = EstimatedRTT + 4 * DevRTT
```

Também usamos a ideia de Karn: se um pacote foi retransmitido, o RTT dele não é usado, porque não dá para saber se o ACK corresponde ao envio original ou à retransmissão.

## 9. Simulação de erros

Como em uma rede local os erros dificilmente aparecem, o transmissor permite simular perda e corrupção.

Usamos os parâmetros:
- `--loss-rate`, para simular pacotes que deixam de ser enviados;
- `--corrupt-rate`, para enviar pacotes com erro proposital no checksum.

Quando um pacote é perdido, o receptor não recebe nada, então não manda ACK. O transmissor percebe o timeout e retransmite.

Quando um pacote é corrompido, o receptor detecta o erro pelo checksum, descarta o pacote e também não envia ACK. Novamente, o transmissor retransmite após timeout.

## 10. Demonstração prática

Primeiro, geramos um arquivo de teste:

```bash
python make_test_file.py --output arquivo_grande.bin --mb 30
```

Depois, iniciamos o receptor:

```bash
python udp_receiver.py --host 0.0.0.0 --port 9000 --output-dir recebidos
```

Em outro terminal, iniciamos o transmissor sem erros simulados:

```bash
python udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000
```

Depois, fazemos uma segunda execução com perda e corrupção:

```bash
python udp_sender.py --file arquivo_grande.bin --host 127.0.0.1 --port 9000 --chunk-size 1000 --loss-rate 0.03 --corrupt-rate 0.02
```

Durante a execução, aparecem mensagens de perda simulada, corrupção simulada, timeout, retransmissão, ACKs recebidos e atualização do timeout dinâmico.

## 11. Validação do arquivo

Para verificar que o arquivo recebido é idêntico ao original, comparamos o SHA-256.

No macOS ou Linux:

```bash
shasum -a 256 arquivo_grande.bin
shasum -a 256 recebidos/arquivo_grande.bin
```

Se os hashes forem iguais, isso comprova que a transferência foi concluída corretamente.

## 12. Divisão sugerida da apresentação

Aluno 1:
- introdução;
- objetivo;
- explicação do UDP e do motivo de implementar confiabilidade;
- explicação do handshake.

Aluno 2:
- estrutura dos pacotes;
- cabeçalho;
- número de sequência;
- checksum;
- funcionamento do receptor.

Aluno 3:
- funcionamento do transmissor;
- ACKs;
- timeout;
- retransmissão;
- cálculo dinâmico do RTT;
- simulação de perda/corrupção;
- demonstração final.

Se o grupo tiver apenas dois alunos, o primeiro pode apresentar introdução, protocolo e receptor, enquanto o segundo apresenta transmissor, RTT, simulação e demonstração.

Se for individual, basta seguir a ordem completa do roteiro.

## 13. Fechamento

Com isso, mostramos que é possível construir sobre UDP uma camada simples de confiabilidade, com controle de erro, confirmação de recebimento, retransmissão e ajuste dinâmico de timeout. Mesmo simulando perda e corrupção, o arquivo final é reconstruído corretamente no receptor.
