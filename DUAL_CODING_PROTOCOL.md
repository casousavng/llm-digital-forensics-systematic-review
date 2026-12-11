# Dual Independent Coding Protocol (pré-submissão a revista)

O manuscrito atual foi triado e codificado por um único autor. Antes de submissão a revista indexada, um segundo coder (Miguel Magalhães) deve aplicar este protocolo.

## 1. Amostra

1. Extrair amostra estratificada de **30%** das decisões de elegibilidade Stage-2 (`data/screening_log_1179.csv`, registos com `stage2` preenchido), com seed fixo (ex.: `20261211`).
2. Extrair amostra estratificada de **30%** da matriz ortogonal (`data/orthogonal_coding_matrix_160.csv`), estratificada por `Forensic_Direction` e `Subdomain`.
3. O segundo coder **não** consulta as decisões do primeiro autor.

## 2. Tarefas do segundo coder

1. Para cada registo de elegibilidade: decidir Include / Exclude + motivo EC/IC.
2. Para cada estudo da matriz: codificar `Forensic_Direction`, `Study_Type`, `Subdomain`, `Deployment_Locality` (se Axis A empírico) e `Agentic_Scope`.
3. Registar decisões em `data/dual_coding_miguel.csv` com colunas:
   `record_id_or_bibkey,task,code_miguel,note`.

## 3. Adjudicação e κ

1. Comparar com a matriz/log do autor.
2. Calcular Cohen's κ (ou Gwet's AC1 se prevalência extrema) por eixo.
3. Discordâncias: discussão conjunta; terceira opção = adjudicação documentada.
4. Reportar κ no manuscrito (Methodology + Threats to Validity) e arquivar o CSV no GitHub.

## 4. Critério de passagem

κ ≥ 0.70 em elegibilidade e em cada eixo ortogonal, ou discordâncias residualmente documentadas se κ < 0.70 após adjudicação.
