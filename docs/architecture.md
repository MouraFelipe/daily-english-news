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
5. **Adaptação.** Para cada nível são quatro pedidos pequenos à IA: o texto com a tradução, a comparação com a notícia original, o material de estudo e a conferência do gabarito.
6. **Conferência.** Ver a seção abaixo. O que não passa é pedido de novo, dizendo o que estava errado. Depois de três tentativas, entra a próxima notícia da fila.
7. **Publicação.** Grava `site/editions/AAAA-MM-DD.json`, atualiza o índice e publica o site.

## O que a conferência garante
- O texto tem o tamanho e o comprimento médio de frase do nível.
- Toda frase tem tradução, de tamanho parecido, e cada idioma está no seu lugar.
- Nenhum número do texto está fora da notícia original.
- A IA compara o texto com a notícia, e a frase que a notícia não sustenta é cortada.
- As palavras do vocabulário aparecem no texto exatamente como foram escritas.
- Cada pergunta tem três alternativas diferentes, e a IA, lendo só o texto, chega à mesma resposta do gabarito.

O que ela **não** garante: que toda frase esteja fiel ao original ou que a tradução seja a melhor possível. Por isso cada notícia traz o link do original e o aviso de que foi adaptada por IA.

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
| O agendamento das 4h23 falha | O das 7h23 tenta de novo |
| O leitor está sem internet | O aplicativo abre a última edição guardada |

## Cuidados
- Todo texto que vem de fora é tratado como dado: não vira instrução para a IA nem HTML no site.
- O programa não usa chaves nem segredos.
- O llama.cpp e o modelo têm versão fixa e são conferidos por SHA-256 a cada uso.
- Só entram fontes cuja licença permite adaptar o texto.
