
import yfinance as yf
import os

# Create a folder to store the data
output_dir = "eod_data"
os.makedirs(output_dir, exist_ok=True)

tickers = [
    "NVDA", "MSFT", "AAPL", "AMZN", "GOOGL", "GOOG", "META", "AVGO", "BRK.B", "TSLA",
    "JPM", "WMT", "LLY", "V", "ORCL", "JNJ", "UNH", "PG", "HD", "MA",
    "XOM", "MRK", "COST", "PEP", "ABBV", "BAC", "ADBE", "KO", "CVX", "CRM",
    "MCD", "ACN", "ABT", "TMO", "INTC", "DHR", "CSCO", "NFLX", "QCOM", "LIN",
    "AMAT", "NKE", "NEE", "TXN", "WFC", "UPS", "PM", "BMY", "MS", "RTX",
    "LOW", "AMGN", "IBM", "INTU", "SBUX", "CAT", "GE", "BA", "MDT", "NOW",
    "HON", "BLK", "SPGI", "ISRG", "GS", "UNP", "PLD", "DE", "T", "LRCX",
    "ADI", "CI", "ZTS", "SYK", "CB", "MMC", "BDX", "SCHW", "TJX", "ADP",
    "C", "MO", "DUK", "SO", "PANW", "CL", "PNC", "VRTX", "EQIX", "GILD",
    "APD", "EL", "REGN", "BKNG", "ADSK", "PGR", "FDX", "USB", "TGT", "AON", 
	"SPY", "^GSPC", "OEF" ]

start_date = "2005-01-01"
end_date = "2025-07-18"

for ticker in tickers:
    yf_ticker = ticker.replace(".", "-")
    print(f"Downloading {ticker}...")
    data = yf.download(yf_ticker, start=start_date, end=end_date, auto_adjust=True)
    if not data.empty:
        data.to_csv(os.path.join(output_dir, f"{ticker}.csv"))
    else:
        print(f"No data for {ticker}.")
