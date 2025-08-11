import os
import tkinter as tk
from tkinter import messagebox
from datetime import datetime
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import random

# === Folder where EOD CSVs are stored ===
EOD_FOLDER = "eod_data"

# === Load data for all tickers ===
def load_data(folder):
    stock_data = {}
    for file in os.listdir(folder):
        if file.endswith(".csv"):
            ticker = file[:-4]  # filename without .csv
            df = pd.read_csv(os.path.join(folder, file), usecols=[0, 1, 2, 3, 4], header=0)
            df.columns = ["Date", "Close", "High", "Low", "Open"]
            # Parse as YYYY-MM-DD format
            df["Date"] = pd.to_datetime(df["Date"], format="%Y-%m-%d", errors="coerce")
            df.dropna(subset=["Date"], inplace=True)
            df = df[["Date", "Open", "High", "Low", "Close"]]
            df.set_index("Date", inplace=True)
            df.sort_index(inplace=True)
            stock_data[ticker] = df
    return stock_data

stock_data = load_data(EOD_FOLDER)
all_tickers = sorted(stock_data.keys())

# === GUI Application ===
class StrategyApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Stock Rotation Strategy Simulator")
        self.geometry("1300x600")
        self.trade_log = []            # Holds all trade entries
        self.ticker_labels = {}        # Maps tickers to label widgets
        self.create_widgets()          # Set up GUI

    def create_widgets(self):
        # === Left panel: Input controls ===
        left_frame = tk.Frame(self, width=300, padx=10, pady=10)
        left_frame.pack(side="left", fill="y")

        tk.Label(left_frame, text="Start Date (YYYY-MM-DD):").pack(anchor="w")
        self.start_date_var = tk.StringVar(value="2005-01-03")
        tk.Entry(left_frame, textvariable=self.start_date_var).pack(fill="x")

        tk.Label(left_frame, text="Initial Capital ):").pack(anchor="w")
        self.capital_var = tk.StringVar(value="10000")
        tk.Entry(left_frame, textvariable=self.capital_var).pack(fill="x")

        tk.Label(left_frame, text="Number of Stocks :").pack(anchor="w")
        self.b_var = tk.StringVar(value="5")
        tk.Entry(left_frame, textvariable=self.b_var).pack(fill="x")

        tk.Label(left_frame, text="Target Return % :").pack(anchor="w")
        self.r_var = tk.StringVar(value="15")
        tk.Entry(left_frame, textvariable=self.r_var).pack(fill="x")

        # Stop loss checkbox and entry
        self.stop_loss_enabled = tk.BooleanVar()
        tk.Checkbutton(left_frame, text="Enable Stop Loss", variable=self.stop_loss_enabled, command=self.toggle_stop_loss).pack(anchor="w")

        tk.Label(left_frame, text="Stop Loss %:").pack(anchor="w")
        self.sl_var = tk.StringVar(value="10")
        self.sl_entry = tk.Entry(left_frame, textvariable=self.sl_var)
        self.sl_entry.pack(fill="x")
        self.sl_entry.config(state="disabled")  # Disabled by default

        # Buttons to start and export
        tk.Button(left_frame, text="Run Simulation", command=self.run_simulation).pack(pady=10)
        tk.Button(left_frame, text="Export Trade Log", command=self.export_log).pack(pady=5)

        # === Right frame: Plot + Ticker List ===
        self.right_frame = tk.Frame(self)
        self.right_frame.pack(side="right", fill="both", expand=True)

        self.ticker_list_frame = tk.Frame(self.right_frame)
        self.ticker_list_frame.pack(side="right", fill="y", padx=5)

        self.plot_frame = tk.Frame(self.right_frame)
        self.plot_frame.pack(side="left", fill="both", expand=True)

        self.create_ticker_list()

    def create_ticker_list(self):
        """Create ticker label grid in 4 columns"""
        scrollbar = tk.Scrollbar(self.ticker_list_frame)
        scrollbar.pack(side="right", fill="y")

        canvas = tk.Canvas(self.ticker_list_frame, yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=canvas.yview)

        self.list_inner_frame = tk.Frame(canvas)
        canvas.create_window((0, 0), window=self.list_inner_frame, anchor="nw")

        num_cols = 4
        tickers_per_col = len(all_tickers) // num_cols 

        for i, ticker in enumerate(all_tickers):
            row = i % tickers_per_col
            col = i // tickers_per_col
            lbl = tk.Label(self.list_inner_frame, text=ticker, width=12,
                           anchor="center", justify="center", relief="ridge", padx=2, pady=1)
            lbl.grid(row=row, column=col, padx=2, pady=1)
            self.ticker_labels[ticker] = lbl

        self.list_inner_frame.update_idletasks()
        canvas.config(scrollregion=canvas.bbox("all"))

    def toggle_stop_loss(self):
        """Enable/disable SL field"""
        self.sl_entry.config(state="normal" if self.stop_loss_enabled.get() else "disabled")

    def run_simulation(self):
        """Read user inputs and trigger simulation"""
        try:
            start_date = datetime.strptime(self.start_date_var.get(), "%Y-%m-%d")
            capital = float(self.capital_var.get())
            B = int(self.b_var.get())
            R = float(self.r_var.get()) / 100
            SL = float(self.sl_var.get()) / 100 if self.stop_loss_enabled.get() else None
        except Exception as e:
            messagebox.showerror("Input Error", f"Invalid input: {e}")
            return

        self.simulate_strategy(start_date, capital, B, R, SL)

    def update_ticker_status(self, portfolio, sold_tickers):
        """Highlight tickers that are held or sold"""
        for ticker in all_tickers:
            lbl = self.ticker_labels[ticker]
            if ticker in portfolio:
                lbl.config(bg="#d1ffd1", fg="black")  # Active - green
            elif ticker in sold_tickers:
                lbl.config(bg=self.list_inner_frame["bg"], fg="grey")  # Sold - grey
            else:
                lbl.config(bg=self.list_inner_frame["bg"], fg="black")  # Not involved
        self.update_idletasks()

    def simulate_strategy(self, start_date, A, B, R, SL):
        trasaction_fee = 2.0  # $2 fee per trade

        self.trade_log.clear()
        portfolio = {}
        sold_tickers = set()
        capital = A
        value_history = []
        sell_dates_target = []
        sell_dates_stop = []

        # Load benchmark data
        def load_benchmark_csv(filename):
            path = os.path.join(EOD_FOLDER, filename)
            if not os.path.exists(path):
                return None

            # Read first 5 columns: Date, Close, High, Low, Open
            df = pd.read_csv(path, usecols=[0, 1, 2, 3, 4], header=0)
            df.columns = ["Date", "Close", "High", "Low", "Open"]

            # Convert 'Date' column to datetime and use it as index
            df["Date"] = pd.to_datetime(df["Date"], format="%Y-%m-%d", errors="coerce")
            df.dropna(subset=["Date"], inplace=True)
            df.set_index("Date", inplace=True)
            df.sort_index(inplace=True)
            return df
 
        benchmarks = {
            "S&P": load_benchmark_csv("^GSPC.csv") 
            # "S&P ETF": load_benchmark_csv("SPY.csv"),
            # "S&P 100 ETF": load_benchmark_csv("OEF.csv")
        }
        benchmark_histories = {key: [] for key in benchmarks}

        # Get trading dates
        reference_ticker = next(iter(stock_data))
        all_dates = stock_data[reference_ticker].index
        start_idx = all_dates.searchsorted(start_date)
        if start_idx >= len(all_dates):
            messagebox.showerror("Date Error", f"No data available after {start_date.strftime('%Y-%m-%d')}")
            return

        # === INITIAL BUY ===
        buy_date = all_dates[start_idx]
        available = list(stock_data.keys())
        random.shuffle(available)

        while len(portfolio) < B and available:
            ticker = available.pop()
            if buy_date not in stock_data[ticker].index:
                continue
            high = float(stock_data[ticker].loc[buy_date, "High"])
            invest = capital / (B - len(portfolio))
            shares = int(invest / high)
            used = shares * high
            if shares == 0:
                continue
            portfolio[ticker] = {"buy_date": buy_date, "buy_price": high, "shares": shares}
            capital -= used + trasaction_fee  # Apply buy fee

        # === SIMULATION LOOP ===
        for i in range(start_idx, len(all_dates)):
            current_date = all_dates[i]
            daily_value = 0

            # Calculate portfolio value
            for ticker in portfolio:
                if current_date in stock_data[ticker].index:
                    close = float(stock_data[ticker].loc[current_date, "Close"])
                    daily_value += portfolio[ticker]["shares"] * close

            # Sell logic
            for ticker in list(portfolio):
                if current_date not in stock_data[ticker].index:
                    continue
                row = stock_data[ticker].loc[current_date]
                low = float(row["Low"])
                shares = portfolio[ticker]["shares"]
                buy_price = portfolio[ticker]["buy_price"]
                buy_dt = portfolio[ticker]["buy_date"]
                target_price = buy_price * (1 + R)
                stop_price = buy_price * (1 - SL) if SL else None

                if low >= target_price:
                    capital += (shares * low) - trasaction_fee  # Apply sell fee
                    sell_dates_target.append(current_date)
                    self.trade_log.append({
                        "Ticker": ticker,
                        "Buy Date": buy_dt.strftime("%Y-%m-%d"),
                        "Buy Price": round(buy_price, 2),
                        "Sell Date": current_date.strftime("%Y-%m-%d"),
                        "Sell Price": round(low, 2),
                        "Exit Type": "Target",
                        "Return %": round(((low - buy_price) / buy_price) * 100, 2)
                    })
                    sold_tickers.add(ticker)
                    del portfolio[ticker]

                elif stop_price and low <= stop_price:
                    capital += (shares * low) - trasaction_fee  # Apply sell fee
                    sell_dates_stop.append(current_date)
                    self.trade_log.append({
                        "Ticker": ticker,
                        "Buy Date": buy_dt.strftime("%Y-%m-%d"),
                        "Buy Price": round(buy_price, 2),
                        "Sell Date": current_date.strftime("%Y-%m-%d"),
                        "Sell Price": round(low, 2),
                        "Exit Type": "Stop Loss",
                        "Return %": round(((low - buy_price) / buy_price) * 100, 2)
                    })
                    sold_tickers.add(ticker)
                    del portfolio[ticker]

            # Rebuy logic
            if capital > 0 and len(portfolio) < B and i + 1 < len(all_dates):
                next_date = all_dates[i + 1]
                available = list(set(stock_data.keys()) - set(portfolio))
                random.shuffle(available)

                while len(portfolio) < B and available:
                    ticker = available.pop()
                    if next_date not in stock_data[ticker].index:
                        continue
                    high = float(stock_data[ticker].loc[next_date, "High"])
                    invest = capital / (B - len(portfolio))
                    shares = int(invest / high)
                    used = shares * high
                    if shares == 0:
                        continue
                    portfolio[ticker] = {"buy_date": next_date, "buy_price": high, "shares": shares}
                    capital -= used + trasaction_fee  # Apply buy fee

            # Update benchmarks and portfolio status
            self.update_ticker_status(portfolio, sold_tickers)
            value_history.append((current_date, capital + daily_value))

            for name, bdata in benchmarks.items():
                if bdata is not None and current_date in bdata.index:
                    close = float(bdata.loc[current_date, "Close"])
                    benchmark_histories[name].append((current_date, close))

        # === FINAL PLOT ===
        if not value_history:
            messagebox.showwarning("No Trades", "No trades were made.")
            return

        for widget in self.plot_frame.winfo_children():
            widget.destroy()

        dates, values = zip(*value_history)
        final_value = values[-1]
        total_return_pct = ((final_value - A) / A) * 100

        fig, ax = plt.subplots(figsize=(10, 6))
        ax.plot(dates, values, label="Strategy", color="blue")

        for name, bvals in benchmark_histories.items():
            if not bvals:
                continue
            b_dates, b_raw = zip(*bvals)
            base = b_raw[0]
            normalized = [(d, (v / base) * A) for d, v in bvals]
            b_x, b_y = zip(*normalized)
            ax.plot(b_x, b_y, linestyle="--", label=f"{name}")

        ax.scatter(sell_dates_target, [v for d, v in value_history if d in sell_dates_target], color="green", label="Target")
        ax.scatter(sell_dates_stop, [v for d, v in value_history if d in sell_dates_stop], color="red", label="Stop Loss")

        ax.set_title(f"Final Value: ${final_value:,.2f} | Return: {total_return_pct:.2f}%")
        ax.set_xlabel("Date")
        ax.set_ylabel("Portfolio Value ($)")
        ax.legend()
        ax.grid(True)

        canvas = FigureCanvasTkAgg(fig, master=self.plot_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    def export_log(self):
        """Export trade log to CSV"""
        if not self.trade_log:
            messagebox.showwarning("No Data", "No trade log available.")
            return
        df = pd.DataFrame(self.trade_log)
        df.to_csv("trade_log.csv", index=False)
        messagebox.showinfo("Export Successful", "Trade log saved as 'trade_log.csv'")
   
# === Run App ===
if __name__ == "__main__":
    app = StrategyApp()
    app.mainloop()
