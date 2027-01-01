# Paper trading results

Last updated with closing prices from **December 31, 2026**. This is fake money.

The [live page](https://dominiquedes.github.io/momentum-backtest/) shows the same results for $10, $100 and $100,000.

After 4 trading days, the strategy is **1.21 points ahead of** the benchmark.

| | Value | Return | Worst drop | Trading costs |
|---|---|---|---|---|
| **Momentum strategy** | $99,108 | -0.89% | -1.22% | $106 |
| All eligible stocks | $97,899 | -2.10% | -2.10% | $100 |

![Growth of the strategy and the benchmark over time](chart.png)

## Next trades

These happen at the next trading day's closing price.

- Buy: ANET, MPWR
- Sell: nothing

## Stocks it owns now (71)

Each one gets an equal share of the money.

| Symbol | Company |
|---|---|
| AMD | Advanced Micro Devices |
| AMGN | Amgen |
| APA | APA Corporation |
| BAX | Baxter International |
| BBY | Best Buy |
| BDX | Becton Dickinson |
| BE | Bloom Energy |
| BEN | Franklin Resources |
| BIIB | Biogen |
| CBOE | Cboe Global Markets |
| CF | CF Industries |
| CNC | Centene Corporation |
| COP | ConocoPhillips |
| CPAY | Corpay |
| CRL | Charles River Laboratories |
| CRWD | CrowdStrike |
| CSX | CSX Corporation |
| CVX | Chevron Corporation |
| DE | Deere & Company |
| DELL | Dell Technologies |
| DGX | Quest Diagnostics |
| DVA | DaVita |
| EOG | EOG Resources |
| FDX | FedEx |
| FTNT | Fortinet |
| GILD | Gilead Sciences |
| GNRC | Generac |
| GRMN | Garmin |
| GWW | W. W. Grainger |
| HAS | Hasbro |
| HPE | Hewlett Packard Enterprise |
| HST | Host Hotels & Resorts |
| HUM | Humana |
| ILMN | Illumina, Inc. |
| INTC | Intel |
| KEYS | Keysight Technologies |
| KO | Coca-Cola Company (The) |
| LH | Labcorp |
| LITE | Lumentum |
| LYB | LyondellBasell |
| MAR | Marriott International |
| MPC | Marathon Petroleum |
| MRK | Merck & Co. |
| MRNA | Moderna |
| MRVL | Marvell Technology |
| MSI | Motorola Solutions |
| MU | Micron Technology |
| NTAP | NetApp |
| NUE | Nucor |
| OKTA | Okta, Inc. |
| OXY | Occidental Petroleum |
| P | Everpure |
| PANW | Palo Alto Networks |
| PSX | Phillips 66 |
| PWR | Quanta Services |
| Q | Qnity Electronics |
| RVTY | Revvity |
| SJM | J.M. Smucker Company (The) |
| SN | SharkNinja |
| SNDK | Sandisk |
| STX | Seagate Technology |
| SWK | Stanley Black & Decker |
| TGT | Target Corporation |
| TRGP | Targa Resources |
| TRV | Travelers Companies (The) |
| TXN | Texas Instruments |
| VLO | Valero Energy |
| VTRS | Viatris |
| WDC | Western Digital |
| WST | West Pharmaceutical Services |
| XOM | ExxonMobil |

## Good to know

- A few months is too short to show whether a strategy works. This checks that it runs properly on new prices.
- The list of companies is from December 18, 2026, so later changes to the S&P 500 aren't included.
- Every trade costs 0.10%. The small daily trades that keep the shares equal are left out.
- Every past day is in [history.csv](history.csv) and every trade is in [trades.csv](trades.csv).
