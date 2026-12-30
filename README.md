# Momentum backtest

If you buy the S&P 500 stocks that rose the most over the past year, do you beat simply buying all of them? I tested this in Python with daily prices from 2000 to 2026.

**In my test, no.** From 2016 to 2026 the strategy made 13.9% a year after trading costs. Holding every eligible stock in equal amounts made 14.9% a year, with smaller ups and downs.

## Live results

**[See the live results page](https://dominiquedes.github.io/momentum-backtest/)** for what $10, $100 and $100,000 would be worth now.

![Growth of the strategy and the benchmark since the live test started](https://raw.githubusercontent.com/dominiquedes/momentum-backtest/paper-results/chart.png)

This chart updates by itself after each trading day, whether the strategy is winning or losing.

### How the live test works

The backtest uses old prices. The live test runs the slow version (explained below) on new ones, with a fake $100,000 and no broker. It opened with the closing prices from December 24, 2026, and started with the stocks the strategy already owned at the end of the backtest.

1. **Get new prices.** Each weekday evening, GitHub Actions runs [`paper_trade.py`](paper_trade.py) on [a schedule](.github/workflows/paper_trade.yml). It tries again the next morning in case the closing prices were late. The script downloads closing prices and volumes from Yahoo Finance.
2. **Rank the stocks.** It ranks every eligible stock by momentum, with the same rules as the backtest.
3. **Update the picks.** It adds stocks that entered the top 10% and drops the ones that left the top 20%. These trades happen at the next trading day's closing price, so the test never uses a price before it exists.
4. **Update the account.** It adds the day's gain or loss and takes off a 0.10% cost for each trade.
5. **Save the results.** The account value, the stocks it owns and every trade go to the [`paper-results` branch](https://github.com/dominiquedes/momentum-backtest/tree/paper-results). The live page and the chart above read from there.

The benchmark runs next to it and buys every eligible stock in equal amounts. A few months is too short to show whether the strategy works, but it does show that the code runs properly on prices it has never seen.

### How I used AI

I built the backtest step by step with Claude, an AI assistant, as a coach. Claude aided me in the development of the code for the more complex and advanced concepts. I ran it, checked the numbers, fixed mistakes, and decided how to handle days without trades, which stocks could be bought and how often to trade.

Claude also set up the live test: `paper_trade.py`, the GitHub Actions schedule and the live results page. They run the strategy from my backtest in `momentum.ipynb`.

The [retest experiment](#the-retest-experiment) and the minute bot were my idea. I built the code with Claude, I made the decisions, and I double-check the code.

## Backtest results

These are the final test years, January 2016 to December 18, 2026, with a trading cost of 0.10%. I chose the "slow" version as my main result before running this test.

| Version | Return per year | Volatility | Sharpe ratio | Worst drop |
|---|---|---|---|---|
| Daily | 12.9% | 23.9% | 0.63 | -38.1% |
| Monthly | 14.6% | 23.9% | 0.69 | -37.3% |
| **Slow (my choice)** | **13.9%** | **22.2%** | **0.70** | **-37.2%** |
| Benchmark: all eligible stocks | 14.9% | 18.1% | 0.86 | -38.7% |

- **Daily** holds the top 10% of stocks and updates the list every trading day.
- **Monthly** updates the same list once a month.
- **Slow** checks every day. It buys a stock when it enters the top 10% and sells when it leaves the top 20%.

The slow version also trailed the benchmark in the years I used to choose my settings, February 2001 to 2015: 10.7% a year against 11.9%.

### Trading costs decide which version looks best

With free trading, daily had the highest return in the final test, at 16.7% a year. At a cost of 0.50% it lost 0.9% a year, while monthly still made 11.4%. From 2001 to 2015, daily bought and sold about 37 times the value of the portfolio each year. Monthly did about 7 times and slow about 12.

The results at all four costs are in [`final_results.csv`](final_results.csv).

### Using today's S&P 500 list makes returns look too good

My data only has the companies in the index today. Buying all 503 of them from the start gives 17.0% a year from 2000 to 2026, before costs. Counting each company only after it joined the index gives 13.3%. The 3.7 point gap comes from knowing in advance which companies would make the list. This is called survivorship bias.

### Where the return came from

![Bar chart of each sector's share of the return and of the money invested, 2001 to 2015](sector_breakdown.png)

From 2001 to 2015, consumer discretionary and technology stocks held 29% of the money in the slow version and produced 44% of its return, before costs.

## The retest experiment

A retest is when a price comes back to an earlier high or low and holds there. I wanted to know if waiting for one gives a better time to buy.

**Buying retests by themselves didn't work.** I tested hundreds of versions on hourly prices from February 2024 to January 7, 2026, then ran the final test once on January 8 to December 24, 2026.

| Final test, 0.10% cost | Return | Worst drop |
|---|---|---|
| Buy a retest of yesterday's high or low, sell the same day | -42% to -50% | -42% to -50% |
| Buy momentum stocks at a retest of the low, hold for 10 days | +3.7% | -12.6% |
| Slow momentum version, buy right away | +18.0% | -23.9% |
| Slow momentum version, wait up to 10 days for a retest | +19.3% | -24.2% |
| Hold every stock, no costs | +13.1% | -7.9% |

- **The 10-day version looked good at first.** It was the best of 288 versions on the 2024 and 2025 prices. In the final test it made 1.12% per trade before costs, and random momentum stocks bought at the same hours made 1.11%. It also failed on daily prices from 2001 to 2015.
- **Waiting for a retest added about 1 point** to the slow momentum version. That is small enough to be luck.

### The minute bot

[`minute_bot.py`](minute_bot.py) runs the slow version with fake money and checks for a retest every minute. It never sends real orders. From November 30 to December 24, 2026, it made 3.0%. Checking every hour made 2.7%, and buying right away made 3.5%. Four weeks is too short to show which is better.

A copy of it runs on Cloudflare every minute while the market is open, starting December 28, 2026. See how it's doing on the [minute bot's live page](https://minute-bot.dominiquedes.workers.dev). It uses the stock list the daily bot saves each evening, and its code is in [`minute_cloud/`](minute_cloud).

The live page also lists every action the bot takes, such as loading the stock list, following a dip, trading or skipping a check. Claude coded this feature, Dom brought it up, double checked and approved.

## How the strategy works

1. A stock is eligible if it has joined the S&P 500 and traded on each of the last 30 trading days.
2. Its momentum is the price 21 trading days ago divided by the price 252 trading days ago, minus 1. That covers about a year and skips the latest month.
3. After each close, I rank the eligible stocks by momentum.
4. Trades happen at the next day's close, so the first return comes the day after that. Without this gap, the backtest would use prices it couldn't have known.
5. Every stock gets an equal share of the money.

I picked the settings using data up to the end of 2015, then ran the 2016 to 2026 test.

## Files

| File | What it does |
|---|---|
| [`explore.ipynb`](explore.ipynb) | Cleans the prices, fixes two false price jumps (DHR and JCI) and measures survivorship bias |
| [`momentum.ipynb`](momentum.ipynb) | Ranks the stocks, runs the backtest, subtracts costs and runs the final test |
| [`test_momentum.ipynb`](test_momentum.ipynb) | Checks that changing future prices doesn't change today's momentum |
| [`data.ipynb`](data.ipynb) | A first draft of the setting that locks the test years |
| [`trading rules.md`](trading%20rules.md) | The trading rules and why I chose the slow version |
| [`decision_notes.md`](decision_notes.md) | My rule for days when a stock doesn't trade |
| [`paper_trade.py`](paper_trade.py) | Runs the slow version forward each day with fake money |
| [`retest.ipynb`](retest.ipynb) | Downloads hourly prices, finds the retests and tests selling the same day |
| [`retest_hold.ipynb`](retest_hold.ipynb) | Holds for 1 to 20 days, and uses retests to time the momentum picks |
| [`retest_2001.ipynb`](retest_2001.ipynb) | Tests the best version on daily prices from 2001 to 2015 |
| [`retest_currency.ipynb`](retest_currency.ipynb) | Tests the retest on Bitcoin, Ethereum and the euro in 2026 |
| [`retest_final.ipynb`](retest_final.ipynb) | The final retest test on 2026 prices |
| [`minute_bot.py`](minute_bot.py) | Checks for a retest every minute with fake money |
| [`minute_cloud/`](minute_cloud) | The version of the minute bot that runs on Cloudflare, and its live page |
| `retest_*.csv`, `minute_replay_results.csv` | Every result from the retest notebooks and the minute bot |
| [`docs/index.html`](docs/index.html) | The live results page |
| [`paper_start.json`](paper_start.json) | The stocks the slow version held in the backtest's last three days, so paper trading starts from there |
| `data/` | The company list and the cleaned prices and volumes |

## Run it

You need Python with pandas 3.1 or newer, because older versions can't open one of the saved data files.

```bash
git clone https://github.com/dominiquedes/momentum-backtest.git
cd momentum-backtest
pip install "pandas>=3.1" matplotlib notebook
jupyter notebook
```

Open `momentum.ipynb` and run all the cells. It uses the cleaned data in `data/`, so it works right away. `explore.ipynb` also needs the raw price file, `data/stocks.csv`, which is too large for this repo.

To run the test, run both cells in `test_momentum.ipynb`, then run `test_momentum_ignores_future_prices()` in a new cell. No error means it passed.

To run the minute bot, install yfinance and keep your computer on while the market is open. Press Ctrl+C to stop it.

```bash
pip install yfinance
python minute_bot.py --money 100
```

The hourly prices for the retest notebooks aren't in this repo. `retest.ipynb` downloads them, but Yahoo only keeps about 3 years, so a new download covers different dates and gives slightly different results.

## Limits

- Companies that left the S&P 500 are missing, so all of these returns are probably still too high.
- I saw prices from after 2015 while cleaning the data, so the final test wasn't completely blind.
- The live test uses the S&P 500 list from December 18, 2026, so later changes to the index aren't included.
- The trading costs leave out the small daily trades needed to keep every stock at an equal share.
