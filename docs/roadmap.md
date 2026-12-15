# Roadmap

Cada etapa deve produzir algo utilizável e testável antes de ampliar o escopo.

## Fase 0 — Planejamento
- [x] Registrar objetivo e proposta de valor.
- [x] Definir arquitetura inicial.
- [x] Registrar etapas de evolução.
- [ ] Escolher fontes e verificar termos de uso.
- [ ] Definir critérios de aceitação do MVP.

## Fase 1 — MVP de leitura
- [ ] Criar backend FastAPI.
- [ ] Configurar SQLite.
- [ ] Implementar cadastro de fontes RSS.
- [ ] Coletar metadados.
- [ ] Implementar deduplicação.
- [ ] Criar listagem e detalhe de notícia.
- [ ] Exibir fonte, data e link original.
- [ ] Criar testes de coleta e normalização.

**Critério de saída:** coletar e exibir notícias de fontes configuradas, com origem rastreável e sem duplicações óbvias.

## Fase 2 — Conteúdo para estudo
- [ ] Definir critérios de adaptação A1, A2 e B1.
- [ ] Salvar versões adaptadas separadamente.
- [ ] Criar vocabulário contextualizado.
- [ ] Gerar perguntas de compreensão.
- [ ] Permitir tradução opcional.
- [ ] Criar revisão/aprovação editorial.
- [ ] Validar qualidade linguística.

## Fase 3 — Leitor de áudio
- [ ] Selecionar mecanismo Text-to-Speech.
- [ ] Gerar áudio de texto aprovado.
- [ ] Armazenar arquivo e metadados.
- [ ] Implementar player e velocidade.
- [ ] Verificar pronúncia, naturalidade e custo.

**Critério de saída:** áudio reproduzível várias vezes sem nova geração.

## Fase 4 — Redação com IA
- [ ] Definir formato de roteiro.
- [ ] Selecionar notícias por relevância e diversidade.
- [ ] Gerar abertura e transições.
- [ ] Produzir contexto com referências.
- [ ] Separar fatos, contexto e comentários.
- [ ] Validar afirmações e datas nas fontes.
- [ ] Permitir revisão humana.

## Fase 5 — Podcast
- [ ] Gerar áudio do roteiro.
- [ ] Criar catálogo de episódios.
- [ ] Implementar player e histórico.
- [ ] Avaliar dois apresentadores.
- [ ] Adicionar revisão de pronúncia e qualidade sonora.

## Fora do MVP inicial
- Aplicativos nativos.
- Personalização avançada.
- Podcast com múltiplas vozes.
- Recomendação avançada.
- Publicação automática em plataformas externas.
