"""Run with python3 backtest.py. Uses only the standard library.

vfinx-daily.csv contains Yahoo Finance VFINX daily closing NAV and adjusted
close. Source: https://query1.finance.yahoo.com/v8/finance/chart/VFINX?period1=0&period2=1735689600&interval=1d
Pre-1995 rows initialize the running high and Wilder RSI. Contributions start
in January 1995. Uninvested cash earns zero. Taxes and trading fees are zero.
"""

import csv
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
CONTRIBUTION = 500
RSI_PERIOD = 14


@dataclass(frozen=True)
class Price:
    day: date
    nav: float
    adjusted: float


def read_prices():
    with (DIRECTORY / "vfinx-daily.csv").open(newline="") as file:
        return [
            Price(date.fromisoformat(row["date"]), float(row["nav"]), float(row["adjusted_close"]))
            for row in csv.DictReader(file)
        ]


def signal_dates(prices):
    """Use the previous close's signal to qualify the next trading day."""
    dips, oversold = set(), set()
    high = prices[0].nav
    gain = loss = 0.0
    for i in range(1, len(prices) - 1):
        nav = prices[i].nav
        high = max(high, nav)
        if round(nav * 100) * 100 <= round(high * 100) * 95:
            dips.add(prices[i + 1].day)

        change = nav - prices[i - 1].nav
        up, down = max(change, 0), max(-change, 0)
        if i <= RSI_PERIOD:
            gain += up / RSI_PERIOD
            loss += down / RSI_PERIOD
        else:
            gain = ((RSI_PERIOD - 1) * gain + up) / RSI_PERIOD
            loss = ((RSI_PERIOD - 1) * loss + down) / RSI_PERIOD
        if i >= RSI_PERIOD and gain + loss > 0 and 100 * gain / (gain + loss) < 30:
            oversold.add(prices[i + 1].day)
    return dips, oversold


def simulate(months, eligible, final_adjusted):
    cash = 0
    purchases = []
    for month in months:
        cash += CONTRIBUTION
        for price in month:
            if price.day in eligible:
                # The adjusted-close ratio includes reinvested distributions.
                value = cash * final_adjusted / price.adjusted
                purchases.append((price.day, cash, price.nav, value))
                cash = 0
                break
    balance = cash + sum(value for _, _, _, value in purchases)
    return balance, cash, purchases


def main():
    prices = read_prices()
    period = [p for p in prices if 1995 <= p.day.year <= 2024]
    months = [list(group) for _, group in groupby(period, key=lambda p: (p.day.year, p.day.month))]
    if len(months) != 360 or period[-1].day != date(2024, 12, 31):
        raise ValueError("Expected all 360 months through December 31, 2024.")

    dips, oversold = signal_dates(prices)
    strategies = {
        "Alice": {m[0].day for m in months},
        "Felix": {min(m, key=lambda p: p.nav).day for m in months},
        "Oliver": {max(m, key=lambda p: p.nav).day for m in months},
        "Daniel": dips,
        "Ryan": oversold,
    }
    results = {
        name: simulate(months, eligible, period[-1].adjusted)
        for name, eligible in strategies.items()
    }
    ledger = DIRECTORY / "vfinx-1995-2024-purchases.csv"
    with ledger.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["Investor", "Date", "Amount invested ($)", "Closing NAV ($)",
                         "Value on 2024-12-31 with distributions ($)"])
        for name, (_, _, purchases) in results.items():
            for day, amount, nav, value in purchases:
                writer.writerow([name, day, amount, nav, round(value, 4)])

    print(f"VFINX | 1995–2024 | ${CONTRIBUTION:,}/month | ${len(months) * CONTRIBUTION:,} contributed per investor")
    print(f"{'Investor':<10}{'Ending balance':>16}{'vs. Alice':>15}{'Purchases':>12}{'Ending cash':>14}")
    for name in sorted(results, key=lambda n: results[n][0], reverse=True):
        balance, cash, purchases = results[name]
        difference = balance - results["Alice"][0]
        delta = f"{'+' if difference > 0 else '-'}${abs(difference):,.0f}" if difference else "$0"
        print(f"{name:<10}{f'${balance:,.0f}':>16}{delta:>15}{len(purchases):>12}{f'${cash:,}':>14}")


if __name__ == "__main__":
    main()
