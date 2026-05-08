# 📝 CHANGELOG - Implementação do Kanban de Reengajamento

## Resumo das Mudanças

Implementação completa de um 3º Kanban para gerenciar reengajamento de clientes por inatividade. Sistema automático que categoriza clientes em 4 estágios e permite disparos de campanhas segmentadas.

---

## 🔧 Mudanças no Backend

### 1. **`whatsbot/db/repositories/contact_repo.py`**
   - ✅ Adicionada função `categorize_inactivity_stage(last_message_ts: float) -> str`
     - Calcula dias desde última mensagem
     - Retorna estágio: `reengajamento_este_mes`, `reengajamento_dois_meses`, `reengajamento_tres_meses`, ou `reengajamento_seis_meses`
   
   - ✅ Adicionada função `sync_reengajamento_tags() -> dict`
     - Sincroniza tags de reengajamento para todos os clientes
     - Busca clientes com tag `xxxx_cliente` fora do scope `reengajamento`
     - Atualiza automaticamente baseado na última mensagem
     - Retorna estatísticas de atualização

### 2. **`whatsbot/server/background.py`**
   - ✅ Adicionada corrotina `reengajamento_sync_loop(deps)`
     - Background task que roda a cada 6 horas
     - Sincroniza tags de reengajamento automaticamente
     - Notifica frontend via WebSocket quando completa
     - Loga estatísticas detalhadas

### 3. **`whatsbot/server/app.py`**
   - ✅ Importada `reengajamento_sync_loop` em `from server.background`
   - ✅ Adicionada tarefa na lifespan do FastAPI
     - `asyncio.create_task(reengajamento_sync_loop(deps))`

### 4. **`whatsbot/server/routes/contacts.py`**
   - ✅ Atualizado endpoint `POST /api/contacts/{phone}/set-scope`
     - Agora aceita `scope = "reengajamento"` (além de "clube" e "reset")
     - Lógica especial: não altera tags de estágio ao mover para reengajamento
   
   - ✅ Novo endpoint `POST /api/reengajamento/sync-now`
     - Force sincronização manual (para testes)
     - Retorna estatísticas completas
     - Notifica frontend via WebSocket

---

## 🎨 Mudanças no Frontend

### 1. **`whatsbot/web/static/js/components/KanbanBoard.js`**
   - ✅ Adicionado novo scope em `PIPELINE_SCOPES`:
     ```javascript
     { key: 'reengajamento', label: 'Reengajamento', accent: '#9333EA' }
     ```
   
   - ✅ Adicionado `REENGAJAMENTO_STAGES`:
     ```javascript
     const REENGAJAMENTO_STAGES = [
       { key: 'este_mes', label: 'Este Mês', color: '#10B981' },
       { key: 'dois_meses', label: '2 Meses', color: '#F59E0B' },
       { key: 'tres_meses', label: '3 Meses', color: '#EF4444' },
       { key: 'seis_meses', label: '6+ Meses', color: '#8B5CF6' },
     ]
     ```
   
   - ✅ Atualizado `PIPELINE_TAG_SET` para incluir tags de reengajamento
   
   - ✅ Adicionadas funções auxiliares:
     - `calculateInactivityDays(lastMessageTs)` — calcula dias de inatividade
     - `getReengajamentoStage(lastMessageTs)` — retorna estágio pela inatividade
   
   - ✅ Atualizado `getContactScope()` para reconhecer "reengajamento"
   
   - ✅ Atualizado `currentStages` useMemo:
     - Se `currentScope === 'reengajamento'` usa `REENGAJAMENTO_STAGES`
     - Senão usa `PIPELINE_BASE_STAGES` (lógica normal)
   
   - ✅ Refeito `contactsByStage` useMemo com lógica especial:
     - Para reengajamento: filtra clientes com tag `xxxx_cliente`
     - Exclui contatos explicitamente em reengajamento
     - Calcula estágio pela inatividade
     - Para clube/reset: lógica existente (sem mudanças)
   
   - ✅ Atualizado `summaryStats`:
     - Estatísticas diferentes para reengajamento vs outros scopes

### 2. **`whatsbot/web/static/js/components/contacts/ContactInfoPanel.js`**
   - ✅ Atualizado filtro de tags (linha ~109)
     - Agora exclui `reengajamento_*` das tags disponíveis (junto com clube_* e reset_*)
   
   - ✅ Adicionada opção no seletor de escopo:
     ```javascript
     <option value="reengajamento">Reengajamento</option>
     ```

### 3. **`whatsbot/web/static/js/components/contacts/ContactList.js`**
   - ✅ Adicionada opção no seletor de escopo por contato:
     ```javascript
     <option value="reengajamento">Reengajamento</option>
     ```

---

## 📊 Estrutura de Dados

### Tags Criadas Automaticamente

A primeira vez que o Kanban carregar, as seguintes tags são criadas:

```
reengajamento_este_mes      (cor: verde #10B981)
reengajamento_dois_meses    (cor: âmbar #F59E0B)
reengajamento_tres_meses    (cor: vermelho #EF4444)
reengajamento_seis_meses    (cor: roxo #8B5CF6)
```

Essas tags são **gerenciadas automaticamente** pelo backend. Não editar manualmente.

### Tabelas do Banco (Sem mudanças)

- Usa as mesmas tabelas existentes
- `contacts.product_scope` suporta novo valor: "reengajamento"
- `contact_tags` usa as tags acima

---

## 🔄 Fluxo de Sincronização

1. **Startup**: Background task `reengajamento_sync_loop` inicia
2. **A cada 6 horas**: Sincronização automática
3. **Sincronização**:
   - Busca todos contatos fora do scope reengajamento
   - Verifica se tem tag `xxxx_cliente`
   - Calcula dias desde `last_message_ts`
   - Remove tags antigas de reengajamento
   - Adiciona tag do novo estágio
4. **WebSocket**: Notifica frontend com estatísticas
5. **Logs**: Registra estatísticas detalhadas

### Forçar Sincronização (Teste)

```bash
curl -X POST http://localhost:5000/api/reengajamento/sync-now
```

---

## ⚙️ Compatibilidade

- ✅ Sistema de disparos existente funciona normalmente
- ✅ Campanhas em Clube/Reset não são afetadas
- ✅ Sem breaking changes
- ✅ Tags de reengajamento isoladas do resto
- ✅ Banco de dados sem migration necessária

---

## 🧪 Testando a Implementação

### Teste 1: Visualizar Kanban
1. Acesse o Painel
2. Clique em "Kanban"
3. No seletor de scope, escolha "Reengajamento"
✅ Deve aparecer vazio (se não tiver clientes)

### Teste 2: Sincronizar Manualmente
```bash
curl -X POST http://localhost:5000/api/reengajamento/sync-now
```
✅ Deve retornar `{"ok": true, "data": {...}}`

### Teste 3: Criar Campanha
1. Kanban > Reengajamento
2. "+ Nova Campanha"
3. Escolha `stage_tag` = `reengajamento_seis_meses`
4. Configure e agende
✅ Deve aparecer na lista de campanhas

### Teste 4: Verificar Logs
```bash
tail -f whatsbot/logs/whatsbot.log | grep "\[Reengajamento\]"
```
✅ Deve ver logs quando sincronização roda

---

## 📝 Documentação

- 📄 **`REENGAJAMENTO.md`**: Guia do usuário completo
- 📄 **`CHANGELOG_REENGAJAMENTO.md`**: Este arquivo (mudanças técnicas)

---

## 🚀 Próximos Passos (Opcional)

- [ ] Adicionar botão de sincronização manual no Painel
- [ ] Gráfico de distribuição de clientes por estágio
- [ ] Sugestões automáticas de mensagens por estágio
- [ ] Histórico de sincronizações anteriores
- [ ] Customizar intervalo de sincronização via settings

---

## 🐛 Troubleshooting Implementação

### Erro: "reengajamento_sync_loop not found"
**Solução**: Verifique se `reengajamento_sync_loop` foi importado em `server/app.py`

### Erro: "Campo 'scope' inválido"
**Solução**: Scope deve ser exatamente "reengajamento" (minúsculas)

### Nenhum cliente no Reengajamento
**Solução**: Aguarde 6h ou force manual: `POST /api/reengajamento/sync-now`

### Tags aparecendo em frequência errada
**Solução**: Verifique `last_message_ts` no banco para o contato

---

**Status de Implementação**: ✅ COMPLETO  
**Data**: 2026-05-08  
**Versão**: 1.0
