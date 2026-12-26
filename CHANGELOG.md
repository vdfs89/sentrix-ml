# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), versionamento [SemVer](https://semver.org/lang/pt-BR/).

Versões independentes:
- **Projeto SENTRIX** — tags git `vX.Y.Z` e `src/__init__.py::__version__`.
- **Modelo** `credit-scoring-xgb` — `models/model_metadata.json::version` (muda só quando o modelo é retreinado).

## [1.7.2] — 2026-12-25

### Corrigido
- README › Infraestrutura: o limite de alerta de memória é 2,5 vezes o pico medido, não cerca do dobro.

## [1.7.1] — 2026-12-25

### Alterado
- GIF do dashboard Grafana no README e no portal, agora com a seção **Infraestrutura do pipeline**.

## [1.7.0] — 2026-12-25

### Adicionado
- **Infraestrutura do pipeline:** duração, CPU, pico de memória e resultado de cada etapa nos logs, em `reports/operations.json` e no Prometheus (`src/resources.py`, dependência `psutil`).
- Seção **Infraestrutura do pipeline** no dashboard do Grafana, com 7 painéis.
- Alertas `SentrixPipelineFailed` (critical) e `SentrixPipelineMemoryHigh` (warning, acima de 1 GiB), com testes no `promtool`. Agora são 13 regras.
- Uma execução que falha também envia métricas, em um job próprio do Pushgateway, sem apagar as do modelo.
- Requisito NF-08 na SPEC e 5 testes (agora são 31).

### Corrigido
- README › Throughput: os ~12 ms são dos 6 lotes mensais juntos, não de um lote. A seção também deixa claro que os números são o teto do modelo, sem rede nem fila.

## [1.6.1] — 2026-12-24

### Removido
- Marcadores de link externo ainda sem conteúdo no README, na SPEC e no portal, e a variável de CI que os alimentava.
- `.gitignore` passa a cobrir arquivos de mídia locais.

## [1.6.0] — 2026-12-19

### Adicionado
- `src/benchmark.py` e alvo `make benchmark`: baseline de throughput de inferência **online × batch** (lotes de 8 a 14.965 linhas), com 1 thread e com todos os núcleos. Salva linhas/s, latência p50/p95/p99 e ms por 1k linhas em `reports/throughput_benchmark.json`, junto com o hardware e as versões.
- README › Etapa 3: seção **Throughput de inferência**. Batch é ~3.000× mais eficiente por linha que o online ingênuo; paralelismo só compensa a partir de ~2.048 linhas.
- Achado técnico **A9**: na inferência online, a conversão do DataFrame custa ~90% da chamada. Numpy com `Booster.inplace_predict` é ~10× mais rápido e dá as mesmas probabilidades.
- Requisito NF-07 na SPEC e 2 testes (agora são 26).

### Documentação
- `reproducibility.py` e `benchmark.py` na estrutura do repositório do README.

## [1.5.3] — 2026-12-19

### Corrigido
- README › Análise causal › Prescrição: a política conservadora temporária dizia para **subir** o threshold, o que aprovaria mais clientes. Como a regra é PD ≥ threshold → recusa, a política conservadora é **baixar** o threshold nos segmentos com utilização > 50%.

## [1.5.2] — 2026-12-19

### Corrigido
- **CI agendado frágil ao OpenML.** A execução mensal de 2026-12-02 falhou com `HTTP Error 404` ao baixar o dataset 42477. O dataset bruto agora fica em cache no CI (`actions/cache`) e, quando o cache está vazio, é baixado com até 4 tentativas e espera crescente (1, 2 e 3 minutos). O GitHub descarta caches sem uso há 7 dias, então a execução mensal costuma depender das novas tentativas.

## [1.5.1] — 2026-12-19

### Documentação
- Model Card § 9: desenho da operação do **retreino reativo** (monitoring-driven) no Airflow. Cobre as DAGs `sentrix_monitoring` e `sentrix_retrain`, a regra de disparo (2 lotes CRITICAL consecutivos, contrato violado nunca dispara, análise causal escolhe entre recalibrar e retreinar), os quality gates do challenger (AUC, calibração, aprovação com threshold fixo, fairness por sexo e idade, fatias, linhagem), a aprovação humana, a promoção e o rollback por alias no MLflow. Ainda não implementado; no cenário simulado o gatilho dispararia no lote de 2025-12.

## [1.5.0] — 2026-11-25

### Adicionado
- Seção **Interface** no README, com o GIF do dashboard Grafana (`docs/assets/grafana_demo.gif`) e o link para o portal. O GIF também aparece no portal.
- `src/reproducibility.py`: checagem de reprodutibilidade no CI contra a evidência versionada. Dados e PSI precisam bater exatamente; as métricas do modelo, dentro de uma tolerância. O resultado vai para o artefato `reproducibility.txt`.
- Achado técnico **A8**: o XGBoost não é bit a bit reprodutível entre plataformas.

### Corrigido
- **O threshold de decisão deixou de ser reotimizado a cada treino.** No build Linux, o ótimo de F1 saltava de 0,23 para 0,26, e a aprovação variava até 6,9 p.p. Agora o threshold é a política versionada `config.DECISION_THRESHOLD = 0.23`, e o ótimo de F1 só é registrado (`f1_optimal_threshold`).
- O portal do Pages publica a evidência versionada, com os mesmos números do README, em vez de números regenerados no runner.

## [1.4.0] — 2026-11-25

### Adicionado
- Portal do projeto no **GitHub Pages** (`src/portal.py`, alvos `make site` e `make serve`): KPIs, gráfico de AUC por mês, linha do tempo dos lotes com links para os relatórios Evidently, achados técnicos e links para o dashboard, o Model Card e a SPEC. Publicado em https://vdfs89.github.io/sentrix-ml/.
- **CD**: job `deploy-pages`, que publica o portal a cada build da `main`; workflow `release.yml`, que cria uma GitHub Release em cada tag `vX.Y.Z` com as notas do CHANGELOG e as evidências em `.zip`.
- Execução **mensal agendada** (cron) e manual (`workflow_dispatch`) do pipeline.
- Testes do portal (agora são 20 no total).

## [1.3.0] — 2026-11-25

### Adicionado
- `Makefile` (Linux, macOS, WSL e CI) e `make.ps1` (Windows) com os mesmos alvos: `install`, `lint`, `format`, `test`, `pipeline`, `monitor`, `findings`, `promtool`, `up`, `down`, `logs`, `push`, `dashboard`, `check`, `ci` e `clean`.
- `pyproject.toml` com a configuração do Ruff (regras E, W, F, I, B, UP, SIM e N) e do pytest. `requirements-dev.txt` com o Ruff 0.17.6.
- Job **lint** no CI. Agora o CI roda pelos alvos do `make`, e `test-and-monitor` só começa depois de `lint` e `alert-rules`.

### Alterado
- Código formatado com `ruff format`, e o lint foi corrigido: `zip(..., strict=True)` e `datetime.UTC`. Os resultados do pipeline são idênticos aos da versão anterior (verificado campo a campo).

## [1.2.1] — 2026-11-25

### Corrigido
- Pushgateway perdia as métricas a cada reinício do Docker (armazenamento só em memória). Agora persiste em volume (`--persistence.file=/pushgateway/metrics`), no diretório do usuário `nobody`. Ver README › Achados técnicos A7.

## [1.2.0] — 2026-11-25

### Adicionado
- `python -m src.technical_findings`: evidência reproduzível dos achados técnicos (`reports/technical_findings.json`).
- Seção **Achados técnicos (errata)** no README:
  - o PSI do Evidently usa bins de largura igual (Sturges), e não quantis como diz a docstring, e subestima `pay_amt1` (0,03 contra 0,47);
  - falso positivo do KS sob hipótese nula: 36,5% dos lotes, contra 0% do PSI;
  - precisão e recall de PSI e KS contra o gabarito da simulação;
  - tempo até o primeiro alerta de cada tipo.
- Teste de integração: a detecção sinaliza só as features alteradas intencionalmente.
- `docs/MODEL_CARD.md` com desempenho por subgrupo, limitações e política de retreino.
- `docs/SPEC.md` com rastreabilidade requisito → implementação → evidência → teste.

### Identificado
- Risco de viés etário: no holdout, a razão de aprovação 50+ / 30–39 é 0,76 (< 0,80). Está documentado no Model Card e no README, com ações planejadas.

## [1.1.0] — 2026-11-23

### Adicionado
- Stack de observabilidade como código (`docker-compose.yml`): Pushgateway v1.9.0 → Prometheus v2.55.1 → Grafana 11.3.0.
- Envio de métricas do pipeline ao Pushgateway (`SENTRIX_PUSHGATEWAY`) e `python -m src.push_metrics`.
- Novas métricas Prometheus: `credit_prediction_psi`, `credit_disparate_impact`, `credit_approval_rate`, `credit_observed_default_rate`, `credit_contract_violations{rule}`, `credit_model_baseline{metric}`, `credit_pipeline_last_success_timestamp_seconds`.
- 11 regras de alerta no Prometheus (`monitoring/prometheus/alerts.yml`), equivalentes às regras do relatório Python (36 alertas nas duas camadas).
- Testes unitários das regras com `promtool test rules` (`alerts_test.yml`), incluindo casos negativos e o `for: 1m`.
- Dashboard Grafana provisionado e gerado por código (`monitoring/grafana/generate_dashboard.py`).
- Job de CI que valida e testa as regras de alerta com `promtool`.
- Teste garantindo que toda métrica usada nas regras é exportada.

### Alterado
- `requirements.txt` com versões exatas testadas.
- Portas da stack no host: Grafana 3100 e Prometheus 9190 (configuráveis via `SENTRIX_*_PORT`), para rodar ao lado de outras stacks.

## [1.0.0] — 2026-11-23

### Adicionado
- Ingestão do UCI Credit Default (OpenML 42477) com pseudonimização HMAC-SHA256 e segregação de atributos protegidos.
- Contrato de dados Pandera (R1–R10) com gate de ingestão e quarentena.
- Modelo baseline XGBoost (AUC 0,782 no holdout), rastreado no MLflow.
- Simulação de 6 meses de produção com data drift e concept drift.
- Detecção com PSI, KS e relatórios Evidently AI.
- Logs JSON estruturados, MLflow por lote, `metrics.prom` e dashboard HTML.
- Auditoria de fairness (disparate impact) e análise causal com intervenções do(·).
- README com governança e LGPD e CI no GitHub Actions.
- Identidade SENTRIX e capa.

[1.7.2]: https://github.com/vdfs89/sentrix-ml/compare/v1.7.1...v1.7.2
[1.7.1]: https://github.com/vdfs89/sentrix-ml/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/vdfs89/sentrix-ml/compare/v1.6.1...v1.7.0
[1.6.1]: https://github.com/vdfs89/sentrix-ml/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/vdfs89/sentrix-ml/compare/v1.5.3...v1.6.0
[1.5.3]: https://github.com/vdfs89/sentrix-ml/compare/v1.5.2...v1.5.3
[1.5.2]: https://github.com/vdfs89/sentrix-ml/compare/v1.5.1...v1.5.2
[1.5.1]: https://github.com/vdfs89/sentrix-ml/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/vdfs89/sentrix-ml/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/vdfs89/sentrix-ml/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/vdfs89/sentrix-ml/compare/v1.2.1...v1.3.0
[1.2.1]: https://github.com/vdfs89/sentrix-ml/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/vdfs89/sentrix-ml/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/vdfs89/sentrix-ml/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/vdfs89/sentrix-ml/releases/tag/v1.0.0
