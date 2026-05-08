# ⚡ Guia Rápido - Kanban de Reengajamento

## Como Começar (5 minutos)

### 1. Abra o Kanban de Reengajamento
```
Painel > Kanban > [Seletor de Scope] > Reengajamento
```

### 2. Sincronizar (automático a cada 6h)
A sincronização roda automaticamente. Para **forçar agora**:
```bash
# Terminal
curl -X POST http://localhost:5000/api/reengajamento/sync-now

# Ou pelo frontend (quando implementado)
Botão "Sincronizar Agora"
```

### 3. Criar Campanha
```
Kanban > Reengajamento > "+ Nova Campanha"

Preencha:
├─ Nome: "Black Friday - Reengajamento"
├─ Kanban: Reengajamento
├─ Estágio: (escolha um abaixo)
│  ├─ Este Mês (0-30 dias)
│  ├─ 2 Meses (30-60 dias)
│  ├─ 3 Meses (60-90 dias)
│  └─ 6+ Meses (90+ dias)
├─ Agente: (opcional)
├─ Mensagem: "Oi {nome}, voltamos com tudo!"
├─ Inicio: Amanhã 10:00
├─ Tamanho lote: 10
├─ Pausa: 60 segundos
└─ Max batches: 1

Clique: Agendar
```

### 4. Pronto!
✅ Campanha vai disparar na hora agendada

---

## 4 Estágios Explicados

| Estágio | Dias | O que significa | Estratégia |
|---------|------|-----------------|-----------|
| 📗 Este Mês | 0-30 | Comprou/interagiu recentemente | Ofereça complementos |
| 🟨 2 Meses | 30-60 | Começou a desaparecer | Lembre com promoção |
| 🟥 3 Meses | 60-90 | Abandonado há tempo | "Sentimos sua falta" |
| 🟪 6+ Meses | 90+ | **URGENTE** | Oferta especial |

---

## Comandos Úteis

### Forçar Sincronização
```bash
curl -X POST http://localhost:5000/api/reengajamento/sync-now
```

### Ver Logs
```bash
tail -f logs/whatsbot.log | grep "Reengajamento"
```

### Verificar Clientes por Estágio
1. Kanban > Reengajamento
2. Veja as colunas com número de clientes

---

## Dicas & Truques

✅ **Personalize por estágio**
- 2 Meses: "Temos novidades para você..."
- 6+ Meses: "Estivemos pensando em você"

✅ **Distribua ao longo do tempo**
- Não dispare para 10k contatos tudo ao mesmo tempo
- Use `max_batches: 3` com pausa de 90s entre

✅ **Use agentes específicos**
- Pode designar um agente para "cuidar" de reengajamentos
- Agente responde automaticamente às respostas

✅ **Monitore resultados**
- Veja em "Execuções" quantas mensagens foram enviadas
- Verifique taxa de resposta vs taxa de falha

❌ **NUNCA**
- Edite tags `reengajamento_*` manualmente
- Force um cliente para "reengajamento" scope (deixe para o sistema)
- Ignore os logs de erro

---

## FAQs

**P: Preciso fazer algo?**
R: Não! Tudo é automático. Você só cria campanhas quando quiser.

**P: Quanto tempo demora a sincronização?**
R: ~1 segundo por 1000 contatos. A cada 6 horas.

**P: Posso disparar para 2 estágios ao mesmo tempo?**
R: Crie 2 campanhas separadas.

**P: E se um cliente responder?**
R: `last_message_ts` atualiza → próxima sincronização o move para "Este Mês"

**P: Posso editar estágios manualmente?**
R: Não recomendado. A cada 6h o sistema recalcula automaticamente.

**P: Onde vejo os resultados?**
R: Painel > Execuções (muestra envios, falhas, etc.)

---

## Exemplo Real

### Cenário: Black Friday - Reengajamento

```
Passo 1: Verificar quantos há por estágio
├─ Este Mês: 200 clientes
├─ 2 Meses: 150 clientes
├─ 3 Meses: 80 clientes
└─ 6+ Meses: 40 clientes

Passo 2: Estratégia
├─ 6+ Meses: Oferta -50% (HOJE)
├─ 3 Meses: Oferta -30% (amanhã)
├─ 2 Meses: "Você vai adorar" (depois de amanhã)
└─ Este Mês: Skip (já estão ativos)

Passo 3: Criar 3 campanhas
├─ Campanha 1: "BF - Urgente 6+ Meses"
│  └─ Estágio: 6+ Meses, Horário: hoje 18:00
├─ Campanha 2: "BF - Resgate 3 Meses"
│  └─ Estágio: 3 Meses, Horário: amanhã 18:00
└─ Campanha 3: "BF - Aproveite 2 Meses"
   └─ Estágio: 2 Meses, Horário: amanhã+1 18:00

Passo 4: Monitorar
└─ Execuções > ver resultados em tempo real

✅ Pronto! 470 clientes alcançados com estratégia segmentada.
```

---

## Arquivo de Referência

Para detalhes completos:
- 📖 **`REENGAJAMENTO.md`** - Documentação técnica completa
- 📋 **`CHANGELOG_REENGAJAMENTO.md`** - Mudanças de implementação

---

**Pronto para começar? Vá para Kanban > Reengajamento! 🚀**
