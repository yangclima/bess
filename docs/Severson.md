# Dados processados: Severson et al. (2019)

Dados de ciclagem de células LFP/grafite submetidas a protocolos de carga rápida, extraídos dos arquivos `.mat` publicados por Severson et al. e reorganizados em dois formatos: uma tabela com um registro por ciclo e um conjunto de matrizes com as curvas de descarga Q(V).

**Fonte:** K. A. Severson et al., "Data-driven prediction of battery cycle life before capacity degradation", *Nature Energy* 4, 383–391 (2019). https://doi.org/10.1038/s41560-019-0356-8. Arquivos originais em https://data.matr.io/1/.

**Script de geração:** `load_severson.py` (função `load_severson()`).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `data/processed/severson.parquet` | Tabela principal, um registro por ciclo de cada célula |
| `data/processed/severson19_qv_b1.npz` | Curvas Q(V) do lote 1 |
| `data/processed/severson19_qv_b2.npz` | Curvas Q(V) do lote 2 |
| `data/processed/severson19_qv_b3.npz` | Curvas Q(V) do lote 3 |

Os arquivos de entrada ficam em `data/raw`:

| Lote (`b`) | Arquivo original |
|---|---|
| 1 | `2017-05-12_batchdata_updated_struct_errorcorrect.mat` |
| 2 | `2017-06-30_batchdata_updated_struct_errorcorrect.mat` |
| 3 | `2018-04-12_batchdata_updated_struct_errorcorrect.mat` |

Para regenerar tudo:

```bash
python load_severson.py
```

## Células e ensaio

- Células comerciais cilíndricas 18650 de LFP/grafite, capacidade nominal de 1,1 Ah.
- Janela de tensão de 2,0 V a 3,6 V.
- Ensaios em câmara térmica a 30 °C.
- Carga rápida em duas etapas de corrente constante até 80% de SoC (ver `policy`). Descarga a 4C. Os detalhes do restante do ciclo estão na seção de métodos do artigo.

### Diferenças entre lotes

Os lotes diferem nas pausas (repousos) dentro de cada ciclo, segundo o artigo:

| Lote | Pausas |
|---|---|
| 1 (2017-05-12) | 1 min após atingir 80% de SoC na carga; 1 s após a descarga |
| 2 (2017-06-30) | 5 min nos dois pontos |
| 3 (2018-04-12) | 5 s após 80% de SoC, após a medição de resistência interna, antes e depois da descarga |

Todas as células do lote 3 têm o sufixo `-newstructure` na política original. Esse sufixo foi removido da coluna `policy` e registrado na coluna `flag`, para que políticas de carga iguais tenham o mesmo nome em todos os lotes. O efeito das pausas continua presente nos dados: ao comparar células de lotes diferentes, use o lote ou a flag `newstructure` como variável.

## Processamento

Para cada célula:

1. O primeiro ciclo registrado é descartado, na tabela e nas curvas.
2. A capacidade de referência `q_ref` é a mediana da capacidade de descarga dos 10 primeiros ciclos restantes.
3. A capacidade relativa é `capacity_ah / q_ref`.
4. Ciclos com capacidade relativa acima de 1,02 recebem a flag `invalid_capacity`.
5. A política de carga é decomposta nas duas correntes e no SoC de troca.
6. O script verifica que o número de ciclos, capacidades, tempos e curvas Q(V) é o mesmo para cada célula, e interrompe com erro caso contrário.

Nenhum ciclo é removido além do primeiro. Os ciclos marcados continuam nos arquivos e devem ser filtrados pelo usuário.

## Tabela principal: `severson.parquet`

Chave: (`cell_id`, `cycle`).

| Coluna | Tipo | Unidade | Descrição |
|---|---|---|---|
| `dataset` | texto | | Sempre `"severson"` |
| `cell_id` | texto | | Identificador `b{lote}c{índice}`, por exemplo `b1c3`. O índice é a posição da célula no arquivo `.mat` |
| `chemistry` | texto | | Sempre `"LFP"` |
| `cycle` | inteiro | | Número do ciclo, conforme o campo `cycle` do arquivo original |
| `time_h` | real | h | Tempo de ensaio no início do ciclo, somando a duração dos ciclos anteriores. Não inclui o tempo entre ciclos nem o primeiro ciclo descartado |
| `efc` | real | | Ciclos completos equivalentes: soma acumulada da capacidade descarregada dividida por 1,1 Ah, incluindo o ciclo atual |
| `policy` | texto | | Política de carga, por exemplo `5.6C(36%)-4.3C`, sem o sufixo `-newstructure` |
| `capacity_ah` | real | Ah | Capacidade total de descarga do ciclo (campo `QDischarge`) |
| `capacity_rel` | real | | `capacity_ah / q_ref` |
| `temp_avg_c` | real | °C | Temperatura média da célula no ciclo (campo `Tavg`) |
| `temp_max_c` | real | °C | Temperatura máxima no ciclo (campo `Tmax`) |
| `temp_min_c` | real | °C | Temperatura mínima no ciclo (campo `Tmin`) |
| `c_rate_chg` | real | C | Taxa média de carga de 0 a 80% de SoC, ponderada pelo tempo: `0.8 / (s/c1 + (0.8 − s)/c2)` |
| `c_rate_chg_1` | real | C | Corrente da primeira etapa de carga |
| `soc_switch` | real | % | SoC em que a carga passa da primeira para a segunda etapa |
| `c_rate_chg_2` | real | C | Corrente da segunda etapa, até 80% de SoC |
| `soc_min` | real | % | Valor fixo 0 |
| `soc_max` | real | % | Valor fixo 100 |
| `flag` | texto | | Rótulos separados por `;`. Vazio quando não há rótulo |

As colunas `c_rate_chg`, `c_rate_chg_1`, `soc_switch` e `c_rate_chg_2` ficam vazias (`NaN`) quando a política não segue o formato `c1C(s%)-c2C`.

### Valores de `flag`

| Valor | Significado |
|---|---|
| `newstructure` | A célula foi ensaiada com a estrutura de ciclo nova (pausas de 5 s; ver Diferenças entre lotes). Vale para todos os ciclos da célula |
| `invalid_capacity` | Capacidade relativa acima de 1,02, fisicamente implausível. Indica erro de registro |

Para descartar os ciclos inválidos:

```python
import pandas as pd

df = pd.read_parquet("data/processed/severson.parquet")
valid = df[~df["flag"].str.contains("invalid_capacity", na=False)]
```

## Curvas Q(V): `severson19_qv_b{lote}.npz`

Cada arquivo guarda as curvas de descarga de todas as células de um lote. Cada curva é a capacidade já descarregada em função da tensão, interpolada numa grade fixa (campo `Qdlin` do arquivo original).

| Chave | Forma | Conteúdo |
|---|---|---|
| `v_grid` | (1000,) | Grade de tensão, de 3,6 V a 2,0 V, em V |
| `<cell_id>` | (n_ciclos, 1000), float32 | Uma linha por ciclo. `Q[k, j]` é a capacidade descarregada, em Ah, no ciclo da linha `k` quando a tensão chega a `v_grid[j]` |
| `<cell_id>_cycle` | (n_ciclos,) | Número do ciclo de cada linha da matriz |

A linha `k` da matriz de uma célula corresponde ao registro da tabela principal com o mesmo `cell_id` e `cycle = <cell_id>_cycle[k]`. As curvas não têm flags: use a tabela principal para escolher os ciclos válidos.

Exemplo:

```python
import numpy as np
import matplotlib.pyplot as plt

data = np.load("data/processed/severson19_qv_b1.npz")
v = data["v_grid"]
Q = data["b1c3"]
cycles = data["b1c3_cycle"]

row = np.where(cycles == 100)[0][0]
plt.plot(Q[row], v)
plt.xlabel("Capacidade de descarga (Ah)")
plt.ylabel("Tensão (V)")
plt.show()

energy_wh = np.trapezoid(v, Q[row])
```

## Limitações conhecidas

- **Ciclos com queda isolada de capacidade.** Algumas células têm ciclos em que a capacidade cai 1% a 6% e volta ao normal no ciclo seguinte. Esses ciclos não recebem flag. Um filtro pela mediana móvel da capacidade relativa resolve.
- **Células que continuam em outro lote.** As células `b1c0` a `b1c4` continuaram sendo cicladas no lote seguinte. Nesta versão, os dados dos dois lotes ficam em `cell_id` diferentes e não são unidos. A vida útil dessas células, calculada só com o lote 1, sai subestimada.
- **Curvas a 4C.** As curvas Q(V) vêm de descargas a 4C, não de medições lentas de OCV. Servem para comparar ciclos entre si (como em ΔQ₁₀₀₋₁₀(V)), mas não para métodos que exigem pseudo-OCV, como o de Birkl et al. (2017).
- **Unidade de `t`.** O cálculo de `time_h` supõe que o campo `t` do arquivo original está em minutos.
- **Lote de baixa taxa não incluído.** O arquivo `2018-02-20` não faz parte desta versão.
