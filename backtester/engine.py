"""Solana DegenBot Backtester — 30-day simulation with copy-trading + momentum."""
import json, random, decimal, datetime
from decimal import Decimal, getcontext
from typing import List, Dict
import pandas as pd

getcontext().prec = 28  # high precision for capital

class BacktestEngine:
    def __init__(self, initial_capital: Decimal = Decimal('100.00')):
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.positions = {}  # token -> {entry_price, qty, size_usd, timestamp}
        self.trades = []  # list of trade dicts
        self.wallet_signals = {}  #wallet -> list of token buys
        self.scanner_signals = []  # list of candidate tokens

    def load_mock_data(self, days: int = 30):
        """Generate synthetic token price series for backtesting."""
        self.price_data = {}  # token -> DataFrame with columns: time, price, volume, liquidity
        start = datetime.datetime.utcnow() - datetime.timedelta(days=days)
        for i in range(50):  # 50 mock tokens
            token = f"TKN{i:03}"
            times = []
            prices = []
            volumes = []
            liquidity = []
            base_price = Decimal(random.uniform(0.0001, 0.01))
            for h in range(days * 24):
                t = start + datetime.timedelta(hours=h)
                times.append(t)
                # Random walk with occasional pumps
                change = Decimal(random.uniform(-0.05, 0.15))  # bias upward for some tokens
                if h % 168 == 0:  # weekly pump
                    change = Decimal(0.3)
                base_price *= (1 + change)
                prices.append(base_price)
                volumes.append(Decimal(random.uniform(1000, 100000)))
                liquidity.append(Decimal(random.uniform(5000, 50000)))
            df = pd.DataFrame({
                'time': times,
                'price': prices,
                'volume_usd': volumes,
                'liquidity_usd': liquidity
            })
            self.price_data[token] = df

    def get_price(self, token: str, timestamp: datetime.datetime) -> Decimal:
        """Return latest price at or before timestamp."""
        df = self.price_data.get(token)
        if df is None:
            return Decimal('0')
        mask = df['time'] <= timestamp
        if not mask.any():
            return Decimal('0')
        last = df[mask].iloc[-1]
        return Decimal(str(last['price']))

    def score_token(self, token: str, timestamp: datetime.datetime) -> Decimal:
        """Heuristic score: liquidity > $5k and volume spike."""
        df = self.price_data[token]
        mask = df['time'] <= timestamp
        if not mask.any():
            return Decimal('0')
        current = df[mask].iloc[-1]
        liquidity = current['liquidity_usd']
        # 1h volume: sum over last 6 records (6h if hourly data)
        recent = df[mask].tail(6)
        volume_1h = recent['volume_usd'].sum()
        # Simple score: (volume_1h / 10000) capped + liquidity factor
        score = min(Decimal('1.0'), volume_1h / Decimal('10000')) * Decimal('0.6') + (liquidity / Decimal('50000')) * Decimal('0.4')
        return score

    def simulate_scanner(self):
        """Every hour, scanner finds tokens with score > 0.6."""
        # We'll precompute signals at each hour
        self.scanner_signals = []  # list of (timestamp, token)
        for token, df in self.price_data.items():
            for idx, row in df.iterrows():
                ts = row['time']
                # Simple: if score > 0.6, signal
                if self.score_token(token, ts) > Decimal('0.6'):
                    self.scanner_signals.append((ts, token))

    def simulate_wallet_tracker(self, num_wallets: int = 5):
        """Mock wallet trades: each wallet buys random tokens randomly."""
        self.wallet_signals = {}
        wallets = [f"WALLET{i:02}" for i in range(num_wallets)]
        for wallet in wallets:
            signals = []
            # For each token, pick 1-3 random buy times
            for token in self.price_data:
                df = self.price_data[token]
                n_buys = random.randint(1, 3)
                for _ in range(n_buys):
                    idx = random.randint(0, len(df)-1)
                    ts = df.iloc[idx]['time']
                    signals.append((ts, token))
            signals.sort(key=lambda x: x[0])
            self.wallet_signals[wallet] = signals

    def run(self):
        """Main backtest loop: process events in chronological order."""
        # Collect all events: scanner signals, wallet signals
        events = []
        for ts, token in self.scanner_signals:
            events.append((ts, 'scanner', token))
        for wallet, sigs in self.wallet_signals.items():
            for ts, token in sigs:
                events.append((ts, 'wallet', wallet, token))
        events.sort(key=lambda x: x[0])

        # Process events
        for event in events:
            ts = event[0]
            typ = event[1]
            if typ == 'scanner':
                token = event[2]
                # Check if we already have position
                if token in self.positions:
                    continue
                # Count how many wallets bought this token in last 24h?
                # Simplified: if token appears in wallet signals within 24h before ts, copy
                wallet_copies = 0
                for wallet, sigs in self.wallet_signals.items():
                    for wts, wtoken in sigs:
                        if wtoken == token and 0 <= (ts - wts).total_seconds() <= 24*3600:
                            wallet_copies += 1
                            break  # count each wallet at most once
                if wallet_copies >= 3:
                    self.execute_buy(token, ts)
            else:  # wallet event (we don't act directly, used for copy count above)
                pass

        # After all events, liquidate all positions at last price
        final_ts = datetime.datetime.utcnow()
        for token in list(self.positions.keys()):
            self.execute_sell(token, final_ts, reason='backtest_end')

        # Compute statistics
        self.report()

    def execute_buy(self, token: str, timestamp: datetime.datetime):
        """Buy 1% of current capital (max 2% per token) at current price."""
        price = self.get_price(token, timestamp)
        if price <= 0:
            return
        size_usd = min(self.capital * Decimal('0.01'), self.capital * Decimal('0.02'))
        if size_usd < Decimal('1.00'):
            return  # skip tiny
        qty = size_usd / price
        self.capital -= size_usd
        self.positions[token] = {
            'entry_price': str(price),
            'qty': str(qty),
            'size_usd': str(size_usd),
            'timestamp': timestamp.isoformat()
        }
        self.trades.append({
            'timestamp': timestamp.isoformat(),
            'token': token,
            'side': 'buy',
            'price': str(price),
            'usd_size': str(size_usd),
            'capital_after': str(self.capital)
        })

    def execute_sell(self, token: str, timestamp: datetime.datetime, reason: str = 'threshold'):
        """Sell full position at current price."""
        pos = self.positions.get(token)
        if not pos:
            return
        price = self.get_price(token, timestamp)
        if price <= 0:
            return
        qty = Decimal(pos['qty'])
        exit_value = qty * price
        self.capital += exit_value
        entry_price = Decimal(pos['entry_price'])
        pnl_pct = (price - entry_price) / entry_price
        self.trades.append({
            'timestamp': timestamp.isoformat(),
            'token': token,
            'side': 'sell',
            'price': str(price),
            'usd_size': str(exit_value),
            'pnl_pct': str(pnl_pct),
            'reason': reason,
            'capital_after': str(self.capital)
        })
        del self.positions[token]

    def report(self):
        """Print backtest statistics."""
        total_trades = len([t for t in self.trades if t['side'] == 'sell'])
        wins = 0
        total_pnl = Decimal('0')
        max_drawdown = Decimal('0')
        peak = self.initial_capital
        three_x = five_x = ten_x = 0
        for t in self.trades:
            if t['side'] == 'sell':
                pnl = Decimal(t['usd_size']) - Decimal(self.positions.get(t['token'], {}).get('size_usd', '0'))
                total_pnl += pnl
                if pnl > 0:
                    wins += 1
                # Check multiples: if exit_value / entry_size >= 3,5,10
                entry_size = Decimal(self.positions[t['token']]['size_usd'])
                mult = Decimal(t['usd_size']) / entry_size if entry_size > 0 else Decimal('0')
                if mult >= Decimal('3'):
                    three_x += 1
                if mult >= Decimal('5'):
                    five_x += 1
                if mult >= Decimal('10'):
                    ten_x += 1
            # Update drawdown
            cap = Decimal(t['capital_after'])
            if cap > peak:
                peak = cap
            dd = (peak - cap) / peak
            if dd > max_drawdown:
                max_drawdown = dd

        win_rate = (wins / total_trades) if total_trades > 0 else Decimal('0')
        final_capital = self.capital
        total_return = (final_capital - self.initial_capital) / self.initial_capital

        print("\n=== BACKTEST RESULTS ===")
        print(f"Initial capital: ${self.initial_capital:.2f}")
        print(f"Final capital: ${final_capital:.2f}")
        print(f"Total return: {total_return*100:.2f}%")
        print(f"Total trades: {total_trades}")
        print(f"Win rate: {win_rate*100:.2f}%")
        print(f"Max drawdown: {max_drawdown*100:.2f}%")
        print(f"3x+ trades: {three_x}")
        print(f"5x+ trades: {five_x}")
        print(f"10x+ trades: {ten_x}")

        # Save trades to CSV/JSON for review
        pd.DataFrame(self.trades).to_csv('data/backtest_trades.csv', index=False)
        print("\nTrade log saved to data/backtest_trades.csv")

if __name__ == '__main__':
    engine = BacktestEngine(initial_capital=Decimal('100.00'))
    engine.load_mock_data(days=30)
    engine.simulate_scanner()
    engine.simulate_wallet_tracker(num_wallets=5)
    engine.run()