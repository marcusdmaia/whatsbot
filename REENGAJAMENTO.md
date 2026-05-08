# 🔄 Kanban de Reengajamento - Documentação

## Visão Geral

O **Kanban de Reengajamento** é uma ferramenta para gerenciar e estratégia de volta de clientes inativos. Ele categoriza automaticamente clientes em 4 estágios baseados na inatividade:

- **Este Mês** (0-30 dias): Clientes ativos com compras recentes
- **2 Meses** (30-60 dias): Clientes começando a ficar inativos
- **3 Meses** (60-90 dias): Clientes com inatividade moderada
- **6+ Meses** (90+ dias): Clientes criticos que precisam urgentemente de reengajamento

## Como Funciona

### Sincronização Automática

A cada **6 horas**, o sistema sincroniza automaticamente as tags de reengajamento:
- Busca todos os contatos que são **clientes** (têm tag `xxx_cliente`)
- Calcula quantos dias desde a última mensagem
- Categoriza em um dos 4 estágios acima
- Atualiza as tags automaticamente

### Acessar o Kanban

1. Abra o **Painel WhatsBot**
2. Clique em **Kanban**
3. No seletor de escopo (canto superior), escolha **"Reengajamento"**
4. Você verá os 4 estágios com os clientes categorizados

### Criar Campanha de Reengajamento

1. No Kanban, clique em **"+ Nova Campanha"**
2. Preencha os dados:
   - **Nome**: Ex: "Black Friday - Reengajamento 6+ Meses"
   - **Kanban**: Selecione **"Reengajamento"**
   - **Estágio**: Escolha qual estágio você quer disparar:
     - `reengajamento_este_mes` → Clientes deste mês
     - `reengajamento_dois_meses` → Clientes 2 meses
     - `reengajamento_tres_meses` → Clientes 3 meses
     - `reengajamento_seis_meses` → Clientes 6+ meses
   - **Agente**: (opcional) Escolha um agente para coordenar a resposta
   - **Mensagem**: Escreva a mensagem de reengajamento
     - Dica: Use `{nome}` para personalizar, ex: "Oi {nome}, sentimos sua falta!"
   - **Agendar para**: Data e hora do disparo
   - **Tamanho do lote**: Quantos contatos por vez (recomendado: 5-10)
   - **Pausa entre lotes**: Segundos de espera entre envios (recomendado: 60-90s)

3. Clique **"Agendar"**

### Tag de Estágio

O sistema usa as seguintes tags internas (automáticas):
```
reengajamento_este_mes    → Este Mês
reengajamento_dois_meses  → 2 Meses
reengajamento_tres_meses  → 3 Meses
reengajamento_seis_meses  → 6+ Meses
```

**Não edite manualmente!** O sistema atualiza a cada 6 horas.

## Fluxo Completo

```
Cliente faz compra
     ↓
Estado: "cliente" (em Clube ou Reset)
     ↓
Sincronização a cada 6h
     ↓
Categorizado por inatividade
↙  ↓  ↓  ↘
Este Mês  2 Meses  3 Meses  6+ Meses
     ↓
Você cria Campanha selecionando um estágio
     ↓
Disparo automático na data/hora agendada
     ↓
Mensagens enviadas em lotes com pausa
     ↓
ClienteResponde → Última mensagem atualiza
     ↓
Próxima sincronização reclassifica → "Este Mês"
```

## Testando Manualmente

### Sincronizar agora (sem esperar 6h)

**Endpoint:**
```
POST /api/reengajamento/sync-now
```

Você pode testar clicando no botão (se implementado no frontend) ou via terminal:
```bash
curl -X POST http://localhost:5000/api/reengajamento/sync-now
```

Resposta esperada:
```json
{
  "ok": true,
  "data": {
    "message": "Sincronização concluída",
    "stats": {
      "checked": 150,
      "updated": 45,
      "skipped": 105,
      "stages": {
        "reengajamento_este_mes": 20,
        "reengajamento_dois_meses": 10,
        "reengajamento_tres_meses": 8,
        "reengajamento_seis_meses": 7
      }
    }
  }
}
```

## Boas Práticas

### ✅ Faça

- **Segmente por urgência**: Crie campanhas diferentes para cada estágio
- **Personalize mensagens**: Cada estágio merit a uma abordagem diferente
  - 2 Meses: "Estamos com novidades..."
  - 6+ Meses: "Sentimos sua falta! Veja o que mudou..."
- **Distribua ao longo do tempo**: Não dispare para 6+ Meses tudo em uma hora
- **Teste com um agente**: Deixe um agente específico responder reengajamentos

### ❌ Evite

- Disparar manualmente para tags de reengajamento (o sistema gerencia)
- Mudar o scope de um cliente para "reengajamento" manualmente
- Deletar as tags `reengajamento_*` (são regeneradas na próxima sincronização)
- Ignorar os logs — veja o painel de Execuções para erros

## Logs e Monitoramento

Verifique o painel de **Execuções** para ver:
- Quantas campanhas rodaram
- Quantas mensagens foram enviadas
- Quantas falharam
- Qual foi o erro (se houver)

Logs também aparecem em:
```
logs/ (arquivos diários)
```

Procure por `[Reengajamento]` no log para rastrear sincronizações.

## Troubleshooting

### Nenhum cliente aparece em Reengajamento?

1. Verifique se tem clientes com tag `xxxx_cliente` em Clube ou Reset
2. Pode levar até 6h para a primeira sincronização automática
3. Clique em "Sincronizar agora" (se disponível) para forçar atualização imediata

### Clientes aparecem em estágio errado?

1. Verifique se `last_message_ts` está preenchido no banco
2. Pode ser que o cliente nunca recebeu mensagem → sem timestamp
3. Rode sincronização manual para atualizar

### Campanha não disparou?

1. Verifique se a campanha está com status `scheduled` (não `running` nem `completed`)
2. Confirme que a data/hora passou
3. Verifique os logs em Execuções
4. Se o agent está correto (se usou um específico)

### Disparos falhando?

- Veja o painel de Execuções para log de erro
- Comuns: número inválido, WhatsApp off, mensagem muito longa
- Pausa entre lotes: aumente se receber muitos erros de rate limit

## API Endpoints

### Sincronizar Reengajamento (Manual)
```
POST /api/reengajamento/sync-now
```

Força sincronização imediata de todas as tags de reengajamento.

### Dar Scope Reengajamento
```
POST /api/contacts/{phone}/set-scope
Body: { "scope": "reengajamento" }
```

Altera o escopo do contato para "reengajamento" (raramente precisa fazer manualmente).

### Criar Campanha
```
POST /api/stage-campaigns
```

Cria uma nova campanha. Configure `stage_tag` com um dos valores de reengajamento.

## Impacto no Sistema Existente

✅ **SEM MUDANÇAS** — o sistema existente continua funcionando normalmente:
- Campanhas em Clube e Reset não são afetadas
- Sistema de agentes não muda
- Webhooks funcionam igual
- Não há perda de dados

Reengajamento é **aditivo** — adiciona uma nova dimensão de gerenciamento.

---

**Versão**: 1.0  
**Última atualização**: 2026-05-08  
**Status**: ✅ Produção
