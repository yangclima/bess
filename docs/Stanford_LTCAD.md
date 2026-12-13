# Dados processados: Stanford Long-Term Calendar Aging Dataset (LTCAD)

Dados de envelhecimento calendárico de células comerciais de oito modelos (LFP, NCA, NMC e LCO) armazenadas a temperatura e SoC constantes por até 13 anos, com diagnósticos periódicos de capacidade e resistência. Os arquivos JSON publicados pelos autores foram reorganizados em dois formatos: uma tabela com um registro por diagnóstico e um conjunto de matrizes com as curvas de descarga Q(V) a C/5.

**Fonte:** V. Lam et al., "A decade of insights: Delving into calendar aging trends and implications", *Joule* (2024). https://doi.org/10.1016/j.joule.2024.11.013. Código e tabela de células em https://github.com/viveklam/Joule-Decade-Calendar-Aging. Dados em https://osf.io/ju325/.

**Script de geração:** `load_stanford_ltcad.py` (funções `download_stanford_ltcad()`, `load_stanford_ltcad()` e `build_qv_curves()`).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `data/processed/stanford_ltcad.parquet` | Tabela principal, um registro por diagnóstico de cada célula |
| `data/processed/stanford_ltcad_qv.npz` | Curvas Q(V) da descarga a C/5 de todas as células |

Os arquivos de entrada ficam em `data/raw/stanford_ltcad`:

| Arquivo | Origem | Tamanho |
|---|---|---|
| `Joule_cell_id.csv` | GitHub (tabela de células: modelo, química, SoC, temperatura, lote) | 20 kB |
| `joule_declass_sum.zip` | OSF (um JSON de resumo por célula, `{cell_id}_sum.json`) | 2,3 MB |
| `joule_declass_raw.zip` | OSF (um JSON de dados brutos por célula, `{cell_id}_raw.json`) | 850 MB (4,1 GB descompactado) |

O script lê os JSON direto dos `.zip`. Se existir uma pasta extraída com o mesmo nome (`joule_declass_sum/` ou `joule_declass_raw/`), ela é usada no lugar do `.zip`.

Para regenerar tudo:

```bash
python load_stanford_ltcad.py
```

Esse comando baixa só a tabela de células e o resumo. Os dados brutos, necessários apenas para as curvas Q(V), precisam ser baixados uma vez de forma explícita:

```python
from load_stanford_ltcad import download_stanford_ltcad
download_stanford_ltcad(include_raw=True)
```

Com o `.zip` bruto presente, `python load_stanford_ltcad.py` também gera o `.npz` (cerca de 2,5 min).

## Células e ensaio

- As células ficam armazenadas em repouso, a temperatura e SoC fixos, e saem periodicamente para um diagnóstico.
- Temperaturas de armazenamento: 24, 45, 60 e 85 °C. SoC de armazenamento: 50% ou 100%. Nem todo modelo foi ensaiado em todas as combinações.
- Frequência dos diagnósticos: semanal a 45, 60 e 85 °C. A 24 °C varia por grupo, de mensal a bianual (coluna `recording_freq`).
- Cada diagnóstico tem três ciclos completos a C/5 (RPT lento) e três ciclos com descarga em taxa alta (RPT rápido), além de ciclos de preparação. A taxa alta depende do modelo (tabela abaixo). Os detalhes estão na seção de métodos do artigo.

| Modelo (`cell_type`) | Química | Formato | Células | Temperaturas (°C) | SoC (%) | Taxa do RPT rápido | Duração máx. |
|---|---|---|---|---|---|---|---|
| K2 Energy LFP18650E | LFP | 18650 | 40 | 24, 45, 60, 85 | 50, 100 | 3C | 7,8 anos |
| K2 Energy LFP18650P | LFP | 18650 | 40 | 24, 45, 60, 85 | 50, 100 | 3C | 7,8 anos |
| Panasonic NCR18650B | NCA | 18650 | 28 | 24, 45, 60, 85 | 50, 100 | 1C | 7,8 anos |
| Panasonic NCR18650GA | NCA | 18650 | 36 | 24, 60, 85 | 50, 100 | 1C | 5,9 anos |
| Sony-Murata US18650VTC6 | NMC | 18650 | 18 | 24, 60, 85 | 100 | 3C | 5,3 anos |
| Tenergy 302030 | LCO | pouch | 32 | 24, 60, 85 | 50, 100 | 1C | 9,1 anos |
| Ultralife 502030 | LCO | pouch | 20 | 24 | 50, 100 | 2C | 13,7 anos |
| Ultralife UBP001 | LCO | prismática | 18 | 24, 60, 85 | 100 | 1C | 1,0 ano |

São 232 células no total. Cada grupo de ensaio (coluna `test_id`) tem de 3 a 6 células na mesma condição, o que permite estimar a variabilidade entre células. Algumas combinações de modelo, temperatura e SoC reúnem mais de um grupo (até 17 células na Tenergy 302030 a 24 °C e 50%).

### Células de outro lote

A tabela de células lista mais 27 células (`K2 Energy LFP18650E_v2` e `K2 Energy LFP18650P_v2`) de um lote diferente das demais K2 Energy. Os autores não as usaram na análise e não publicaram resumo para elas. Elas existem só nos dados brutos e ficam fora dos dois arquivos processados.

## Processamento

Para cada célula com arquivo de resumo:

1. Os metadados (modelo, química, formato, lote, SoC, temperatura, frequência) vêm de `Joule_cell_id.csv`.
2. As métricas vêm do resumo calculado pelos autores (`Joule_sum_data_builder.py`), sem recálculo. São usadas as mesmas do artigo: a capacidade da 3ª descarga a C/5 (`RPT0.2C_2_D_capacity`) e a resistência entre o 3º RPT lento e o 3º RPT rápido (`Res_SS_2_D`).
3. A capacidade relativa é a capacidade dividida pela do primeiro diagnóstico, como no artigo.
4. Os diagnósticos recebem flags (ver abaixo). Nenhum é removido.

Os autores já descartaram, antes da publicação, diagnósticos incompletos (menos de 7 ciclos) e alguns diagnósticos com erro de registro. Esses casos aparecem na coluna `comment`.

## Tabela principal: `stanford_ltcad.parquet`

Chave: (`cell_id`, `diag_num`). 9495 registros.

| Coluna | Tipo | Unidade | Descrição |
|---|---|---|---|
| `dataset` | texto | | Sempre `"stanford_ltcad"` |
| `cell_id` | texto | | Identificador original, por exemplo `C00001` |
| `cell_type` | texto | | Modelo comercial da célula |
| `chemistry` | texto | | `LFP`, `NCA`, `NMC` ou `LCO` |
| `form_factor` | texto | | `18650`, `pouch` ou `prismatic` |
| `lot` | texto | | Lote de fabricação, por exemplo `L001` |
| `test_id` | texto | | Grupo de ensaio: células com o mesmo modelo, SoC e temperatura |
| `diag_num` | inteiro | | Número do diagnóstico. Pode ter lacunas onde os autores removeram diagnósticos |
| `date` | data | | Data do diagnóstico |
| `time_d` | real | dias | Tempo desde o primeiro diagnóstico da célula (campo `Calendar_DateTime(days)`) |
| `time_h` | real | h | `time_d × 24`, para compatibilidade com a tabela do Severson. É tempo de calendário, não tempo de ensaio |
| `capacity_ah` | real | Ah | Capacidade de descarga na 3ª descarga a C/5 (campo `RPT0.2C_2_D_capacity`) |
| `capacity_rel` | real | | `capacity_ah` dividida pela do primeiro diagnóstico |
| `capacity_highc_ah` | real | Ah | Capacidade de descarga no 3º RPT rápido (campo `RPT_HighC_2_D_capacity`) |
| `energy_wh` | real | Wh | Energia de descarga na 3ª descarga a C/5 (campo `RPT0.2C_2_D_energy`) |
| `res_ss_ohm_ah` | real | Ω·Ah | Resistência em regime permanente (campo `Res_SS_2_D`): diferença de tensão média entre a descarga lenta e a rápida dividida pela diferença de taxa C. Para ter Ω, divida pela capacidade nominal |
| `temp_storage_c` | real | °C | Temperatura de armazenamento (setpoint), não medida na célula |
| `soc_storage` | real | % | SoC de armazenamento |
| `recording_freq` | texto | | Frequência aproximada dos diagnósticos: `weekly`, `monthly`, `half yearly`, `bi-annual`, `yearly`, `two yearly` |
| `comment` | texto | | Observação dos autores sobre a célula, vazia quando não há |
| `flag` | texto | | Rótulos separados por `;`. Vazio quando não há rótulo |

### Valores de `flag`

| Valor | Significado |
|---|---|
| `few_diagnostics` | A célula tem menos de 4 diagnósticos. O artigo descarta essas células nas análises de tendência. Vale para todos os registros da célula (60 registros, 32 células) |
| `duplicate_diagnostic` | Diagnóstico com a mesma data do anterior e capacidade praticamente igual: provável registro duplicado (7 registros) |
| `invalid_capacity` | Capacidade relativa acima de 1,02, mesmo critério do Severson. Não ocorre nesta versão dos dados |

Para descartar os registros marcados:

```python
import pandas as pd

df = pd.read_parquet("data/processed/stanford_ltcad.parquet")
valid = df[df["flag"] == ""]
```

Exemplo: células LFP armazenadas a 50% de SoC, uma curva por temperatura.

```python
import matplotlib.pyplot as plt

sel = valid[(valid["cell_type"] == "K2 Energy LFP18650E") & (valid["soc_storage"] == 50)]
for (temp, cell_id), g in sel.groupby(["temp_storage_c", "cell_id"]):
    plt.plot(g["time_d"] / 365, g["capacity_rel"] * 100, color=f"C{[24, 45, 60, 85].index(temp)}", alpha=0.6)
plt.xlabel("Tempo de calendário (anos)")
plt.ylabel("Capacidade relativa (%)")
plt.show()
```

## Curvas Q(V): `stanford_ltcad_qv.npz`

Um único arquivo com as curvas de descarga de todas as células. Cada curva é a capacidade já descarregada em função da tensão na 3ª descarga a C/5 do diagnóstico, a mesma descarga que dá `capacity_ah`, interpolada numa grade de tensão.

Como as químicas têm janelas de tensão diferentes, **cada célula tem sua própria grade**. Ela vai da menor tensão inicial de descarga à maior tensão final entre todos os diagnósticos da célula, com 500 pontos. Assim todas as curvas da célula cobrem a grade inteira, sem extrapolação.

| Chave | Forma | Conteúdo |
|---|---|---|
| `<cell_id>` | (n_diagnósticos, 500), float32 | Uma linha por diagnóstico. `Q[k, j]` é a capacidade descarregada, em Ah, no diagnóstico da linha `k` quando a tensão chega a `<cell_id>_v_grid[j]` |
| `<cell_id>_v_grid` | (500,), float32 | Grade de tensão da célula, decrescente, em V |
| `<cell_id>_diag_num` | (n_diagnósticos,), int | Número do diagnóstico de cada linha da matriz |

A linha `k` da matriz de uma célula corresponde ao registro da tabela principal com o mesmo `cell_id` e `diag_num = <cell_id>_diag_num[k]`. O último ponto de cada curva coincide com `capacity_ah` desse registro. As curvas não têm flags: use a tabela principal para escolher os diagnósticos válidos.

Exemplo:

```python
import numpy as np
import matplotlib.pyplot as plt

data = np.load("data/processed/stanford_ltcad_qv.npz")
cell_id = "C00101"
v = data[f"{cell_id}_v_grid"]
Q = data[cell_id]
diags = data[f"{cell_id}_diag_num"]

for k in [0, len(diags) - 1]:
    plt.plot(Q[k], v, label=f"diagnóstico {diags[k]}")
plt.xlabel("Capacidade de descarga (Ah)")
plt.ylabel("Tensão (V)")
plt.legend()
plt.show()

energy_wh = np.trapezoid(v, Q[0])
```

Para gerar as curvas de uma seleção de células, sem passar pelos dados brutos de todas:

```python
from load_stanford_ltcad import build_qv_curves
build_qv_curves(cell_ids=["C00081", "C00082"])
```

## Limitações conhecidas

- **Temperatura de armazenamento, não da célula.** `temp_storage_c` é o setpoint da câmara durante o repouso. Não há medição de temperatura na célula. Os diagnósticos têm condições próprias, descritas no artigo.
- **Normalização pelo primeiro diagnóstico.** `capacity_rel` usa um único ponto como referência, como no artigo, e não a mediana de vários ciclos como no Severson. Ruído no primeiro diagnóstico desloca a curva inteira.
- **Tempo com resolução de um dia.** `time_d` vem das datas dos diagnósticos, não do tempo do ensaio.
- **Lacunas.** Diagnósticos removidos pelos autores deixam lacunas em `diag_num` e no tempo. Algumas células trocadas ou com dados suspeitos aparecem só em `comment` (por exemplo, "Week 10 data deleted, potentially swapped..."). Leia esse campo antes de usar uma célula isolada.
- **Células de 85 °C.** Algumas degradam ou falham em poucas semanas e ficam com 1 a 3 diagnósticos (flag `few_diagnostics`).
- **Resistência em Ω·Ah.** `res_ss_ohm_ah` é normalizada pela capacidade e tem `NaN` em dois diagnósticos (C00186 e C00240, diagnóstico 3) cujo RPT rápido ficou incompleto.
- **Curvas Q(V) de baixa resolução.** Os dados brutos têm da ordem de 100 a 200 pontos por ciclo, e as curvas são interpoladas desses pontos. Servem para análise incremental de capacidade com suavização, mas não para derivadas finas sem filtragem. A descarga a C/5 fica mais perto do equilíbrio que a de 4C do Severson, mas ainda não é uma pseudo-OCV.
- **Tensão monotônica forçada.** Antes da interpolação, a tensão de cada descarga passa por um mínimo acumulado, para eliminar oscilações de medição. Isso achata pequenos platôs de ruído.
- **Lote v2 fora.** As 27 células `*_v2` (ver Células de outro lote) não estão nos arquivos processados.
