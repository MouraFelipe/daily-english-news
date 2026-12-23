# Decisões do projeto

Este documento registra decisões e propostas. Itens podem ser revistos quando houver evidência.

## DEC-001 — Aplicação web primeiro
**Estado:** adotada no MVP.  
Começar com uma aplicação web responsiva para reduzir esforço e atender computador e celular.

## DEC-002 — Separar preparação e reprodução
**Estado:** adotada no MVP, exceto o áudio (ver DEC-009).  
Coleta, adaptação por IA e geração de áudio ocorrem antes do consumo. O leitor reproduz conteúdo armazenado para reduzir custo e latência.

## DEC-003 — RSS/Atom como primeira estratégia
**Estado:** adotada no MVP.  
Começar por feeds RSS/Atom e adicionar APIs quando necessário.

## DEC-004 — Níveis iniciais A1, A2 e B1
**Estado:** hipótese de produto.  
Usar esses níveis como ponto de partida e refiná-los com testes.

## DEC-005 — Áudio pronto não exige IA na reprodução
**Estado:** adiada; o MVP usa a voz do aparelho (ver DEC-009).  
Armazenar áudio gerado e reproduzi-lo com player convencional.

## DEC-006 — Rastreabilidade editorial
**Estado:** princípio do projeto.  
Notícias e episódios mantêm referências, datas e distinção entre fatos e comentários para permitir conferência e correção.

## DEC-007 — Sem servidor: GitHub Actions + GitHub Pages
**Estado:** adotada no MVP.  
Substitui o FastAPI com SQLite da primeira proposta, que exigiria uma máquina sempre ligada. As edições são arquivos JSON no próprio repositório, o que também guarda o histórico.

## DEC-008 — IA aberta dentro do GitHub Actions, sem chave
**Estado:** adotada no MVP.  
O projeto não deve depender de chave de API nem do computador ligado. O GitHub Models, que dispensaria chave, foi encerrado em 2026. As máquinas do GitHub são grátis para repositório público e aguentam um modelo compacto. Em troca, a edição demora mais para ficar pronta e o texto é menos natural que o de um modelo grande; por isso existe a conferência automática. Outro servidor compatível pode ser usado com as variáveis `AI_URL`, `AI_MODEL` e `AI_KEY`.

Comparação feita em 22/12/2026, com notícias reais, na máquina ARM do GitHub (4 núcleos, 16 GB):

| Modelo | Resultado |
|---|---|
| **Gemma 4 12B** | Escolhido: bons textos e folga de memória |
| Gemma 4 26B | Textos parecidos, mas encosta no limite da memória |
| Gemma 4 E4B | O mais rápido, com textos pobres e erros de tradução |
| Qwen 3.5 9B | Gabaritos errados e frases sem sentido |

## DEC-009 — Voz do aparelho no MVP
**Estado:** adotada no MVP.  
O navegador lê o texto com a voz em inglês do sistema: não custa nada, não ocupa espaço e acompanha a frase na tela. A qualidade depende do aparelho. Áudio gravado fica para a fase 3.

## DEC-010 — Só fontes que permitem adaptar
**Estado:** adotada no MVP.  
Reescrever uma notícia cria uma obra derivada, então não basta a fonte permitir a reprodução. Ficaram de fora, por exemplo, The Conversation e ProPublica (proíbem adaptação) e a Agência Brasil (o site informa "todos os direitos reservados").

## DEC-011 — O projeto se chama English News
**Estado:** adotada em 22/12/2026.  
Antes era Daily English News.
