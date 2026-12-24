# English News

Notícias reais em inglês, reescritas nos níveis A1, A2 e B1, com áudio, tradução, vocabulário e perguntas. Uma edição nova por dia, inspirada no News in Levels.

**Abrir:** https://mourafelipe.github.io/english-news/

No celular, abra o link no Chrome e toque em **Adicionar à tela inicial**: ele vira um aplicativo e abre a última edição até sem internet.

## O que dá para fazer

- Escolher o nível e trocar a qualquer momento, na mesma notícia.
- Tocar em uma frase para ver a tradução, ou em uma palavra marcada para ver o significado.
- Ouvir a notícia com a voz em inglês do aparelho, em três velocidades, acompanhando a frase lida.
- Responder a três perguntas por texto, com correção e explicação em português.
- Ler as edições anteriores.

## Como funciona

Não há servidor, banco de dados, chave de API nem custo. Tudo roda no GitHub:

1. **Coleta:** toda noite, a partir das 20h17, o GitHub Actions lê os feeds de `sources.json` e escolhe três notícias de fontes diferentes para a edição do dia seguinte.
2. **Adaptação:** o Gemma 4 26B, um modelo de IA aberto que roda na própria máquina do GitHub, copia da notícia os trechos com os fatos principais e conta cada fato nos três níveis. Depois faz a tradução, o vocabulário e as perguntas.
3. **Conferência:** cada frase é comparada com a notícia original. A que inventa ou muda algo é escrita de novo ou cortada. O programa também recusa texto fora do tamanho do nível, número que não está na notícia, data solta ("na semana passada"), tradução trocada e pergunta com gabarito duvidoso.
4. **Publicação:** a edição é gravada em `site/editions/`, vai para o GitHub Pages e aparece no site quando o dia dela chega.

A edição leva cerca de 1 hora e meia para ficar pronta. O GitHub pode atrasar ou pular um horário, então há mais quatro tentativas até as 6h17. Se nenhuma der certo, o site continua com a última edição e o GitHub avisa por e-mail.

## Fontes

Só entram fontes que permitem adaptar o texto com crédito. Cada notícia mostra o autor, a licença e o link do original.

| Fonte | Assunto | Licença |
|---|---|---|
| [Global Voices](https://globalvoices.org) | Mundo e sociedade | CC BY 3.0 |
| [Futurity](https://www.futurity.org) | Ciência e saúde | CC BY 4.0 |
| [NASA](https://www.nasa.gov) | Espaço | Domínio público |
| [Our World in Data](https://ourworldindata.org) | Dados sobre o mundo | CC BY 4.0 |
| [Library of Congress](https://blogs.loc.gov/loc) | História e cultura | Uso livre com crédito |

## Uso no dia a dia

| Quero | Como |
|---|---|
| Gerar a edição agora | Aba **Actions** → **Edição do dia** → **Run workflow** |
| Refazer a edição | O mesmo, marcando **Refazer** |
| Publicar de novo o site | **Actions** → **Publicar o site** → **Run workflow** |
| Mudar as fontes, o filtro ou a quantidade de notícias | Editar `sources.json` |
| Trocar o modelo de IA | Editar `.github/scripts/ligar-ia.sh` |

Até as 20h, "gerar" e "refazer" valem para a edição de hoje. Depois das 20h, valem para a de amanhã.

## Rodar no computador

Precisa do Python 3.13 e, para os testes do site, do Google Chrome.

```bash
pip install -r requirements-dev.txt
python -m pytest                        # testes do programa e do site
python -m pipeline --check              # lê as fontes, sem usar IA e sem gravar nada
python -m http.server 8000 -d site      # abre o site em http://localhost:8000
```

Gerar uma edição no computador é opcional e precisa de uma IA ligada. Com o [Ollama](https://ollama.com), por exemplo:

```bash
ollama pull gemma4:12b
AI_URL=http://localhost:11434/v1/chat/completions AI_MODEL=gemma4:12b python -m pipeline
```

## Onde está cada coisa

```text
pipeline/ingestion.py    lê os feeds, limpa o texto e filtra as notícias
pipeline/prompts.py      o que é pedido à IA em cada nível
pipeline/adaptation.py   conversa com a IA e refaz o que não passou
pipeline/checks.py       a conferência de cada texto
pipeline/edition.py      monta e grava a edição do dia
site/                    o aplicativo e as edições publicadas
tests/                   testes do programa e do site
.github/workflows/       edição do dia, publicação e testes
```

## Documentação

- [Visão do produto](docs/project-overview.md)
- [Arquitetura](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Decisões](docs/decisions.md)
- [Banco de ideias](docs/ideas.md)
