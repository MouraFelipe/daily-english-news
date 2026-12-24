# Arquitetura

## Diretriz
Aplicação web simples, sem servidor e sem custo. Todo o trabalho pesado acontece antes da leitura: quem abre o site só recebe arquivos prontos.

A primeira proposta previa FastAPI, SQLite e um agendador, o que exigiria uma máquina sempre ligada. Ela foi trocada por GitHub Actions + GitHub Pages (ver DEC-007).

## Componentes

| Camada | O que é usado | Onde fica |
|---|---|---|
| Interface | HTML, CSS e JavaScript puros, instalável no celular (PWA) | `site/` |
| Dados | Um arquivo JSON por edição e um índice | `site/editions/` |
| Coleta | RSS/Atom com `feedparser` | `pipeline/ingestion.py` |
| Adaptação | Modelo de IA aberto, servido pelo llama.cpp na máquina do GitHub Actions | `pipeline/adaptation.py`, `pipeline/prompts.py` e `.github/scripts/ligar-ia.sh` |
| Conferência | Regras em Python | `pipeline/checks.py` |
| Áudio | Voz do próprio aparelho (Web Speech API) | `site/player.js` |
| Agendamento | GitHub Actions | `.github/workflows/edicao.yml` |
| Hospedagem | GitHub Pages | `.github/workflows/publicar.yml` |

## Caminho de uma notícia
1. **Coleta.** Lê os feeds, tenta de novo quando um site demora e segue sem a fonte que estiver fora do ar.
2. **Limpeza.** Tira legendas, rodapés e links de "veja mais".
3. **Filtro.** Descarta notícia repetida, já publicada, antiga, curta demais, de terceiros ou com assunto pesado. As regras ficam em `sources.json`.
4. **Escolha.** Alterna as fontes: a que apareceu há mais tempo vem primeiro.
5. **Fatos.** A IA lê as primeiras 800 palavras da notícia e escolhe os fatos principais. Para cada um, copia o trecho da notícia e, ao lado dele, escreve a mesma informação no B1, no A2 e no A1. Escrever com o trecho à vista deixa pouco espaço para inventar.
6. **Conferência das frases.** Cada frase é comparada sozinha com a notícia. A que tem erro é escrita de novo, com o motivo, e conferida outra vez. Se não tiver conserto, sai só daquele nível.
7. **Tradução.** É um pedido separado, feito só com frases aprovadas. O A2 e o A1 são traduzidos com o B1 à vista, para a IA entender o assunto.
8. **Estudo.** Vocabulário e perguntas. Depois a IA responde às próprias perguntas lendo só o texto, e pergunta em que ela erra o gabarito sai.
9. **Publicação.** Grava `site/editions/AAAA-MM-DD.json`, atualiza o índice e publica o site.

Cada resposta passa pela conferência da seção abaixo. O que não passa é pedido de novo, dizendo o que estava errado. Depois de três tentativas, entra a próxima notícia da fila.

## Horário
A edição de um dia começa a ser feita às 20h17 da véspera, com novas chances às 22h47, 1h17, 3h47 e 6h17. Se ela já saiu, a execução termina em segundos. A data vem do próprio robô: das 20h em diante, vale o dia seguinte. O site esconde a edição de amanhã até o dia chegar no aparelho do leitor, mas já a guarda para abrir sem internet.

## O que a conferência garante
- O texto tem o tamanho e o comprimento médio de frase do nível.
- Toda frase tem tradução, de tamanho parecido, e cada idioma está no seu lugar.
- Toda frase foi comparada com a notícia original, e o primeiro fato, que é a notícia principal, está nos três níveis.
- Nenhum número está fora da notícia original, e não há data solta, como "last week".
- As palavras do vocabulário aparecem no texto exatamente como foram escritas.
- Cada pergunta tem três alternativas diferentes, e a IA, lendo só o texto, chega à mesma resposta do gabarito. Ela também pode responder que a pergunta não faz sentido.

O que ela **não** garante: que toda frase esteja fiel ao original ou que a tradução seja a melhor possível. Quem confere também é uma IA, e ela deixa passar parte dos erros. Por isso cada notícia traz o link do original e o aviso de que foi adaptada por IA.

## Formato de uma edição

```text
date
articles[]
  id, category, adapted_by
  source: name, title, url, author, published, license, license_url
  levels: A1, A2, B1
    title, title_pt
    paragraphs[][]: en, pt
    vocabulary[]: word, pt, example
    questions[]: question, options[3], answer, explanation_pt
```

## Quando algo dá errado

| Problema | O que acontece |
|---|---|
| Uma fonte fora do ar | A edição sai com as outras |
| Uma notícia não passa na conferência | Entra a próxima da fila |
| A IA para ou demora demais | A edição sai com o que ficou pronto |
| Nada ficou pronto | O site continua com a última edição e o GitHub avisa por e-mail |
| O GitHub atrasa ou pula um horário | Um dos outros quatro da noite faz a edição |
| O leitor está sem internet | O aplicativo abre a última edição guardada |

## Cuidados
- Todo texto que vem de fora é tratado como dado: não vira instrução para a IA nem HTML no site.
- O programa não usa chaves nem segredos.
- O llama.cpp e o modelo têm versão fixa e são conferidos por SHA-256 a cada uso.
- Só entram fontes cuja licença permite adaptar o texto.
