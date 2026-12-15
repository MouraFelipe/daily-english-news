# Arquitetura inicial

## Diretriz
Começar com uma aplicação web simples, modular e de baixo custo. A experiência básica de leitura não deve depender de IA em tempo real.

## Componentes propostos

| Camada | Opção inicial | Responsabilidade |
|---|---|---|
| Interface | HTML, CSS e JavaScript | Leitura, exercícios e player |
| API | Python + FastAPI | Expor notícias e dados de estudo |
| Persistência | SQLite | Notícias, versões, vocabulário e progresso |
| Coleta | RSS/Atom | Descoberta de publicações |
| IA editorial | Provedor selecionável | Adaptar textos e preparar roteiros |
| Voz | Text-to-Speech | Gerar áudio a partir de texto aprovado |
| Agendamento | APScheduler ou tarefa agendada | Executar coleta/processamento |

Tecnologias propostas para o MVP; podem ser revistas com evidências.

## Fluxo de ingestão
1. Coletor consulta fontes RSS/Atom ou APIs autorizadas.
2. Aplicação normaliza título, URL, fonte, idioma, datas e descrição.
3. Sistema identifica duplicatas.
4. Conteúdo passa por filtros de categoria e relevância.
5. Registro e proveniência são armazenados.
6. Conteúdo selecionado pode seguir para adaptação e revisão.

## Preparação versus consumo

**Preparação:** coleta, validação, adaptação, revisão, perguntas e geração de áudio.

**Consumo:** consultar conteúdo aprovado, ler, responder exercícios e reproduzir áudio armazenado.

Isso reduz latência e chamadas de IA durante o estudo.

## Entidades candidatas
- Source: feed, idioma, estado e observações sobre termos/licença.
- Article: título original, URL, fonte, datas e identificador de deduplicação.
- ArticleVersion: nível, título adaptado, texto e estado de revisão.
- VocabularyItem: palavra/expressão, definição, tradução e exemplo.
- Question: enunciado, alternativas, resposta e explicação.
- AudioAsset: texto de origem, voz, idioma, duração, caminho e estado.
- PodcastEpisode: roteiro, fontes, estado editorial e áudio final.
- StudyProgress: conteúdo consultado, respostas e progresso.

## Cuidados
- Guardar URLs e atribuição das fontes.
- Registrar datas de coleta e processamento.
- Tratar conteúdo externo como dado, nunca como instrução para a IA.
- Manter chaves fora do repositório e usar variáveis de ambiente.
- Implementar timeout, limites de requisição, logs e tratamento de falhas.
- Não redistribuir conteúdo integral de terceiros sem permissão.

## Estrutura de código sugerida

```text
backend/
  app/
    api/
    core/
    models/
    schemas/
    services/
      ingestion/
      adaptation/
      audio/
      podcast/
    repositories/
  tests/
frontend/
docs/
```
