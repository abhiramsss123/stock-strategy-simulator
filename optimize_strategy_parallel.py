import os
import pandas as pd
import random
import time
from datetime import datetime, timedelta
from itertools import product
from multiprocessing import Pool, cpu_count

# === Config ===
EOD_FOLDER = "eod_data"
BENCHMARK_FILE = "^GSPC.csv"
INITIAL_CAPITAL = 10000
TRANSACTION_FEE = 2.0

# Strategy parameters
B_values = [ 10 ]
R_values = [ 0.025, 0.05]
SL_values = [ None ,0.05, 0.10 ]
REPEATS = 20
HORIZONS_YEARS = [1 ]
NUM_RANDOM_START_DATES = 25

# === Global progress trackers ===
progress_counter = 0
progress_cost = 0
total_cost = 0
start_time_global = None
TOTAL_JOBS = 0
partial_results = []

# === Loaders ===
def load_data(folder):
    stock_data = {}
    file_path = "combined_stocks.csv"
    df = pd.read_csv(file_path, usecols=["Date", "Close", "High", "Low", "Open", "Ticker"])
    df["Date"] = pd.to_datetime(df["Date"], format="%Y-%m-%d", errors="coerce")
    df.dropna(subset=["Date"], inplace=True)

    for ticker, group in df.groupby("Ticker"):
        group = group.copy()
        group.set_index("Date", inplace=True)
        group.sort_index(inplace=True)
        stock_data[ticker] = group

    return stock_data

#    for file in os.listdir(folder):
#        if file.endswith(".csv") and not file.startswith("^GSPC"):
#            ticker = file[:-4]
#            df = pd.read_csv(os.path.join(folder, file), usecols=[0, 1, 2, 3, 4])
#            df.columns = ["Date", "Close", "High", "Low", "Open"]
#            df["Date"] = pd.to_datetime(df["Date"], format="%Y-%m-%d" , errors="coerce")
#            df.dropna(subset=["Date"], inplace=True)
#            df.set_index("Date", inplace=True)
#            df.sort_index(inplace=True)
#            stock_data[ticker] = df
#    return stock_data

def load_benchmark(folder, filename):
    df = pd.read_csv(os.path.join(folder, filename), usecols=[0, 1, 2, 3, 4])
    df.columns = ["Date", "Close", "High", "Low", "Open"]
    df["Date"] = pd.to_datetime(df["Date"], format="%Y-%m-%d" ,errors="coerce")
    df.dropna(subset=["Date"], inplace=True)
    df.set_index("Date", inplace=True)
    df.sort_index(inplace=True)
    return df

# === Simulation Logic ===
def simulate_strategy(start_date, end_date, A, B, R, SL, stock_data, benchmark):
    ref_ticker = next(iter(stock_data))
    all_dates = stock_data[ref_ticker].loc[start_date:end_date].index
    if len(all_dates) == 0:
        return None, None

    capital = A
    portfolio = {}
    buy_date = all_dates[0]
    available = list(stock_data.keys())
    random.shuffle(available)

    while len(portfolio) < B and available:
        ticker = available.pop()
        if buy_date not in stock_data[ticker].index:
            continue
        high = float(stock_data[ticker].loc[buy_date, "High"])
        invest = capital / (B - len(portfolio))
        shares = int(invest / high)
        if shares == 0:
            continue
        portfolio[ticker] = {"buy_price": high, "shares": shares}
        capital -= shares * high + TRANSACTION_FEE

    value_history = []
    benchmark_history = []

    for current_date in all_dates:
        daily_value = 0
        for ticker in list(portfolio):
            if current_date in stock_data[ticker].index:
                close = float(stock_data[ticker].loc[current_date, "Close"])
                daily_value += close * portfolio[ticker]["shares"]

        value_history.append(capital + daily_value)

        if benchmark is not None and current_date in benchmark.index:
            benchmark_history.append(float(benchmark.loc[current_date, "Close"]))

    if not value_history or not benchmark_history:
        return None, None

    strategy_return = ((value_history[-1] - A) / A) * 100
    benchmark_return = ((benchmark_history[-1] - benchmark_history[0]) / benchmark_history[0]) * 100
    return strategy_return, benchmark_return

# === Random date generator ===
def get_random_start_dates(index, n, min_years=1):
    valid_dates = []
    min_date = index.min()
    max_date = index.max() - timedelta(days=365 * min_years)
    current = min_date
    while current <= max_date:
        valid_dates.append(current)
        current += timedelta(days=30)
    return random.sample(valid_dates, n)

# === Simulation worker ===
def simulate_one_config(args):
    B, R, SL, horizon, start_date, repeat, stock_data, benchmark = args
    end_date = start_date + timedelta(days=365 * horizon)
    s_ret, b_ret = simulate_strategy(start_date, end_date, INITIAL_CAPITAL, B, R, SL, stock_data, benchmark)
    return {
        "B": B,
        "R": R,
        "SL": "None" if SL is None else SL,
        "HorizonY": horizon,
        "Start Date": start_date.strftime("%d-%m-%Y"),
        "Repeat": repeat,
        "Strategy Return %": s_ret,
        "Benchmark Return %": b_ret,
        "Overperformance %": s_ret - b_ret if s_ret is not None and b_ret is not None else None
    }

# === Main runner ===
def run_parallel_simulation():
    global TOTAL_JOBS, total_cost, start_time_global, progress_counter, progress_cost, partial_results

    stock_data = load_data(EOD_FOLDER)
    benchmark = load_benchmark(EOD_FOLDER, BENCHMARK_FILE)
    ref_index = next(iter(stock_data.values())).index
    start_dates = get_random_start_dates(ref_index, NUM_RANDOM_START_DATES)

    # All jobs
    all_jobs = [
        (B, R, SL, horizon, start_date, repeat, stock_data, benchmark)
        for B, R, SL in product(B_values, R_values, SL_values)
        for start_date in start_dates
        for horizon in HORIZONS_YEARS
        for repeat in range(REPEATS)
    ]

    # Load existing results for resume
    completed_keys = set()
    if os.path.exists("strategy_test_results.csv"):
        print("🔁 Resuming from existing results...")
        prev_df = pd.read_csv("strategy_test_results.csv")
        for _, row in prev_df.iterrows():
            key = (
                int(row["B"]),
                float(row["R"]),
                None if row["SL"] == "None" else float(row["SL"]),
                int(row["HorizonY"]),
                row["Start Date"],
                int(row["Repeat"])
            )
            completed_keys.add(key)
        partial_results.extend(prev_df.to_dict("records"))

    remaining_jobs = []
    for job in all_jobs:
        key = (
            job[0], job[1], job[2], job[3],
            job[4].strftime("%Y-%m-%d"), job[5]
        )
        if key not in completed_keys:
            remaining_jobs.append(job)

    TOTAL_JOBS = len(remaining_jobs)
    total_cost = sum(job[3] for job in remaining_jobs)

    if TOTAL_JOBS == 0:
        print("✅ All simulations already complete.")
        return

    print(f"🚀 Running {TOTAL_JOBS} simulations on {cpu_count()} cores...")
    print(f"🔁 Horizon-weighted workload: {total_cost} ")

    start_time_global = time.time()

    with Pool(cpu_count()) as pool:
        for i, r in enumerate(pool.imap_unordered(simulate_one_config, remaining_jobs), 1):
            partial_results.append(r)
            progress_counter += 1
            progress_cost += r["HorizonY"]

            if progress_counter % 100 == 0 or progress_counter == TOTAL_JOBS:
                elapsed = time.time() - start_time_global
                avg_time = elapsed / progress_cost
                eta = avg_time * (total_cost - progress_cost)
                print(f"[{progress_counter}/{TOTAL_JOBS}] Elapsed: {elapsed:.1f}s | Remaining: {eta:.1f}s")

            if progress_counter % 500 == 0 or progress_counter == TOTAL_JOBS:
                df_append = pd.DataFrame([r])
                file_exists = os.path.exists("strategy_test_results.csv")
                df_append.to_csv("strategy_test_results.csv", mode='a', header=not file_exists, index=False)
 
    pd.DataFrame(partial_results).to_csv("strategy_test_results.csv", index=False)
    print("✅ Final results saved to strategy_test_results.csv")

# === Main entry ===
if __name__ == "__main__":
    run_parallel_simulation()
