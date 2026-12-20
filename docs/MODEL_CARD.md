# Model Card — `credit-scoring-xgb` v1.0.0

Formato inspirado em *Model Cards for Model Reporting* (Mitchell et al., 2019). Projeto SENTRIX v1.x.

## 1. Identificação

| Campo | Valor |
|---|---|
| Nome / versão | `credit-scoring-xgb` 1.0.0 |
| Tipo | Classificação binária: probabilidade de inadimplência (PD) no mês seguinte |
| Algoritmo | XGBoost 3.2.0 — 300 árvores, profundidade 4, learning rate 0,05, subsample/colsample 0,8 |
| Threshold de decisão | **0,23, fixo como política de crédito versionada** (`config.DECISION_THRESHOLD`). PD ≥ 0,23 → recusa. O ótimo por F1 no holdout é recalculado a cada treino só como informação (hoje também 0,23), ver README › A8 |
| Treinado em | 2026-11-23, sobre 12.000 linhas (80% da referência), seed 42 |
| Linhagem | hash SHA-256 dos dados de referência `5e6943cc2ddabb82…` em `models/model_metadata.json` e no MLflow (`sentrix-training`) |
| Responsável | Vitor Diogo Fonseca da Silva (RM375157) — Tech Challenge Fase 4, PosTech MLE FIAP |

## 2. Uso pretendido

* **Uso:** apoio à decisão de concessão/manutenção de crédito rotativo, sempre com revisão humana disponível (LGPD art. 20).
* **Usuários:** time de risco de crédito e operação de MLOps (monitoramento).
* **Fora do escopo:** decisão 100% automática sem possibilidade de revisão; precificação de juros; cobrança; qualquer uso com populações fora de cartão de crédito rotativo; uso real sem revalidação com dados brasileiros.

## 3. Dados

| | |
|---|---|
| Fonte | *Default of Credit Card Clients* (UCI, Taiwan, 2005), OpenML 42477, 30.000 clientes |
| Referência | 15.000 linhas (treino 12.000 / holdout 3.000, estratificado). Taxa de default 22,3% |
| Produção | 14.965 linhas em 6 lotes mensais, com drift simulado (ver README › Etapa 2) |
| Features (21) | `limit_bal`, `education`, `age`, `pay_0..6` (status de pagamento), `bill_amt1..6` (faturas), `pay_amt1..6` (pagamentos) |
| **Excluídos de propósito** | `sex`, `marriage` (risco de discriminação) e identificadores diretos (pseudonimizados e descartados) |
| Pré-processamento | códigos não documentados de escolaridade/estado civil → "outros"; 35 duplicatas removidas; contrato Pandera R1–R10 aplicado antes do treino |

## 4. Desempenho (holdout da referência, n = 3.000)

| AUC | Accuracy | Precision | Recall | F1 | Aprovação | Default observado |
|---|---|---|---|---|---|---|
| **0,782** | 0,768 | 0,485 | 0,642 | 0,553 | 70,5% | 22,3% |

Importância das features (gain): `pay_0` 33%, `pay_2` 19%, `pay_3` 8%, `pay_5` 7% — **o histórico recente de atraso domina o modelo**.

### Desempenho por subgrupo (holdout)

| Subgrupo | n | AUC | Aprovação | Default real |
|---|---|---|---|---|
| Sexo masculino | 1.183 | 0,770 | 66,2% | 24,3% |
| Sexo feminino | 1.817 | 0,790 | 73,3% | 21,1% |
| Idade 21–29 | 980 | 0,796 | 71,2% | 21,5% |
| Idade 30–39 | 1.076 | 0,794 | 75,2% | 21,0% |
| Idade 40–49 | 669 | 0,741 | 67,1% | 24,7% |
| Idade 50+ | 275 | 0,796 | **57,5%** | 24,7% |

* **Sexo:** disparate impact 0,90 no holdout e 0,91–0,98 em produção, acima da regra dos 4/5. Monitorado por lote (alerta `SentrixFairnessDisparateImpact`).
* **Idade — risco identificado:** a aprovação de clientes com 50 anos ou mais é 57,5%, contra 75,2% na faixa 30–39, uma razão de **0,76, abaixo de 0,80**. Parte da diferença acompanha um default real maior (24,7% contra 21,0%), mas `age` é feature do modelo e pode atuar como proxy. Ver seção 6.

## 5. Monitoramento em produção

| Sinal | Limite | Onde |
|---|---|---|
| Contrato de dados (R1–R10) | qualquer violação bloqueia o lote | `src/contracts.py`, alerta `SentrixDataContractViolation` |
| PSI por feature | ≥ 0,10 warning · ≥ 0,20 critical | `SentrixFeatureDrift*` |
| % de features com PSI crítico | ≥ 30% | `SentrixDatasetDrift` |
| PSI do score | ≥ 0,10 / ≥ 0,20 | `SentrixPredictionDrift*` |
| AUC com labels atrasados | queda ≥ 0,05 | `SentrixConceptDrift` |
| Taxa de default observada | desvio ≥ 5 p.p. | `SentrixLabelDrift` |
| Disparate impact (sexo) | < 0,80 | `SentrixFairnessDisparateImpact` |

**Comportamento observado no cenário simulado:** a AUC caiu para 0,700 em 2025-11 e 0,683 em 2025-12. A análise causal atribui cerca de 78% dessa perda ao **concept drift** (README › Análise causal).

## 6. Limitações e riscos conhecidos

1. **População e época:** Taiwan, 2005. Não representa o mercado brasileiro atual. Exige revalidação antes de qualquer uso real.
2. **Viés de seleção do rótulo:** só se observa default de quem foi aprovado no passado (*reject inference* não tratado).
3. **Idade como proxy:** razão de aprovação 0,76 para 50+ no holdout. **Ação recomendada para a v1.1 do modelo:** (a) incluir o disparate impact por faixa etária no monitoramento, (b) treinar uma variante sem `age` e comparar AUC e fairness no MLflow, (c) documentar a justificativa de negócio se `age` for mantida.
4. **Sensibilidade a ciclo econômico:** o modelo depende de atraso recente (`pay_*`) e não tem variável de comprometimento de renda. Por isso não antecipa um choque inflacionário que atinja bons pagadores (concept drift).
5. **Threshold único** para todos os segmentos. Não há calibração por segmento.
6. **Drift simulado:** os cenários de produção são sintéticos e servem para demonstrar a camada de sustentação, não para medir o desempenho real do modelo no mercado.

## 7. Considerações éticas e LGPD

* Base legal: art. 7º, X (proteção do crédito) e V (procedimentos preliminares a contrato). Não se usa consentimento.
* Direito à revisão (art. 20): versão do modelo, threshold e importâncias de features registradas. Contestação vai para revisão humana.
* Minimização (art. 6º, III): 21 features, sem atributos protegidos. Um schema estrito impede a entrada de PII.
* Detalhes de retenção, segurança e RIPD: README › Etapa 4.

## 8. Política de retreino

* **Gatilho:** `SentrixConceptDrift` **ou** `SentrixDatasetDrift` por 2 lotes consecutivos.
* **Processo:** retreinar com janela recente rotulada. Registrar o modelo challenger no MLflow e comparar AUC, calibração e fairness (sexo **e** idade) com o champion no mesmo holdout recente. A promoção exige aprovação humana e incremento de versão (patch para retreino com os mesmos dados e features, minor para novas features, major para mudança de algoritmo ou de contrato).
* **Operação automática:** desenho na seção 9.

## 9. Operação do retreino reativo (desenho)

> **Status:** desenho de arquitetura, ainda **não implementado**. Hoje o SENTRIX detecta e alerta (seção 5), e o cron mensal do CI roda o monitoramento. Esta seção descreve como a política da seção 8 seria executada automaticamente, sem perder o controle humano.

### 9.1 Por que reativo, e não só agendado

| Estratégia | Quando dispara | Problema para este modelo |
|---|---|---|
| Agendada (cron) | todo mês, com ou sem degradação | retreina à toa nos meses estáveis (jul–set) e espera o próximo ciclo quando o choque chega |
| Por evento | quando chega um lote novo | resolve a ingestão, não a decisão de retreinar |
| **Reativa (monitoring-driven)** | quando o monitoramento comprova degradação | **escolhida:** retreina só quando há evidência, e a evidência fica registrada |

O cenário simulado mostra o motivo: a AUC ficou estável até setembro e caiu para 0,700 em novembro e 0,683 em dezembro. Um cron trimestral teria retreinado em setembro sem necessidade e só voltaria a retreinar em dezembro.

### 9.2 Orquestração no Airflow

Duas DAGs, separadas para que o retreino tenha histórico, permissões e aprovação próprios.

**`sentrix_monitoring`** é agendada mensalmente **e** disparada pela chegada do lote (sensor no arquivo do lote ou *dataset/asset* do Airflow), para que um lote atrasado não se perca:

```text
wait_for_batch ─▶ validate_contract ─┬─▶ quarantine_batch              (violação: para aqui, sem retreino)
                                     └─▶ detect_drift ─▶ evaluate_performance ─▶ push_metrics ─▶ decide_retrain
                                                                                                  ├─▶ skip
                                                                                                  └─▶ trigger_retrain
```

**`sentrix_retrain`** não tem agendamento e só roda quando é disparada:

```text
build_training_window ─▶ validate_contract ─▶ train_challenger ─▶ evaluate_gates ─┬─▶ reject (registra o motivo)
                                                                                  └─▶ wait_human_approval ─▶ promote ─▶ notify
```

| Tarefa | Reaproveita | O que faz |
|---|---|---|
| `validate_contract` | `src/validation.py`, `src/contracts.py` | aplica R1–R10; lote inválido vai para a quarentena |
| `detect_drift` | `src/drift_detection.py` | PSI e KS por feature, PSI do score, relatório Evidently |
| `evaluate_performance` | `src/drift_detection.py`, `src/fairness.py` | AUC e default observado quando os labels chegam; disparate impact |
| `push_metrics` | `src/monitoring.py` | métricas para o Pushgateway e o Prometheus |
| `train_challenger` | `src/train.py` | treina e registra uma nova versão no MLflow Model Registry com o alias `challenger` |
| `promote` | MLflow Model Registry | move o alias `champion` para a nova versão |

**Por que Airflow e não cron:** cada tarefa tem retry com backoff e é idempotente por mês de referência (reprocessar 2025-11 sobrescreve o mesmo resultado). O backfill recupera meses perdidos, a interface mostra onde a execução parou, e o disparo de uma DAG pela outra fica registrado, com o motivo.

### 9.3 Regra de disparo (`decide_retrain`)

A tarefa aplica a seção 8 sobre os alertas do lote e o histórico guardado no MLflow:

1. **Contrato violado nunca dispara retreino.** Dado ruim não é dado novo: o lote `2025-09_upstream_bug` vai para a quarentena e fica fora da janela de treino.
2. `concept_drift_performance` **ou** `dataset_drift` CRITICAL em **2 lotes consecutivos** dispara `sentrix_retrain` (`TriggerDagRunOperator`). Um lote isolado gera alerta, mas não retreino.
3. **A análise causal escolhe a resposta.** Deslocamento por data drift com AUC preservada pede **recalibração** (ajustar as probabilidades sem trocar o modelo). Perda de AUC por concept drift pede **retreino**.

**No cenário simulado:** `concept_drift_performance` fica CRITICAL em 2025-11 (queda de AUC de 0,082) e em 2025-12 (queda de 0,099), então o gatilho dispararia no lote de **2025-12**. `dataset_drift` aparece só em dezembro e, sozinho, não dispararia. Como a análise causal atribui cerca de 78% da perda de AUC ao concept drift, a resposta é retreinar.

**Latência dos labels:** o default só é observado no mês seguinte. A tarefa `evaluate_performance` espera os labels antes de calcular a AUC, então a avaliação de desempenho de um lote roda com um mês de atraso. Nesse intervalo, o PSI do score, que não depende de label, funciona como alerta antecipado.

**Alternativa considerada:** um webhook do Alertmanager chamando a API REST do Airflow para criar uma execução de `sentrix_retrain`. Ficou como segunda opção porque a regra dos 2 lotes consecutivos e a leitura da análise causal são mais fáceis de auditar dentro da DAG do que numa regra de roteamento de alertas.

### 9.4 Quality gates (`evaluate_gates`)

Cumpre o papel do Evaluator do TFX: o challenger só segue para aprovação se passar em **todos** os critérios, medidos no **mesmo holdout recente** do champion.

| Critério | Regra | Por quê |
|---|---|---|
| Discriminação | AUC do challenger ≥ AUC do champion + 0,01 | precisa ser melhor, não só diferente |
| Calibração | Brier score ≤ o do champion | o threshold é política fixa (0,23), então a probabilidade precisa continuar calibrada |
| Política de crédito | variação da aprovação ≤ 5 p.p. com o threshold fixo de 0,23 | impede que a política de concessão mude sozinha (achado A8) |
| Fairness por sexo | disparate impact ≥ 0,80 | regra dos 4/5 |
| Fairness por idade | razão de aprovação 50+ / 30–39 ≥ 0,80 ou, enquanto a ação da seção 6 não for concluída, não pior que a do champion (0,76) | risco de proxy já identificado |
| Fatias | nenhuma queda de AUC ≥ 0,05 em relação ao champion por mês, sexo, faixa etária ou novo perfil (21–29 anos, limite baixo) | uma média boa pode esconder um segmento pior |
| Linhagem | contrato R1–R10 aprovado e hash dos dados de treino registrado | reprodutibilidade e auditoria |

Um challenger reprovado fica registrado no MLflow com o motivo, e o champion continua em produção.

### 9.5 Aprovação humana e promoção

* `wait_human_approval` é um sensor que espera a aprovação registrada como tag na versão do modelo no MLflow (quem aprovou e quando). Sem aprovação no prazo, a execução expira e o champion continua.
* Quem aprova é o time de risco de crédito, com o relatório dos gates anexado à execução. Isso sustenta o direito de revisão (LGPD art. 20) e a governança do modelo.
* A promoção move o alias `champion` para a nova versão. O **rollback** move o alias de volta para a versão anterior, sem retreinar.
* A versão do modelo segue a seção 8, e o Model Card é atualizado na mesma entrega.

### 9.6 Observabilidade do próprio retreino

| Sinal | Onde |
|---|---|
| execuções de `sentrix_retrain`: disparadas, aprovadas, rejeitadas, expiradas | métricas do Airflow e Pushgateway |
| motivo de cada disparo (alertas e meses) | configuração da execução no Airflow e tags no MLflow |
| resultado de cada gate | métricas da execução no MLflow (`sentrix-training`) |
| versão em produção | alias `champion` no MLflow; as métricas de referência do novo champion substituem as do gauge `credit_model_baseline` no Grafana |
