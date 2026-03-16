"""Decision & Executor Agent — manages capital, positions, and executes trades."""
import os, json, time, decimal
from decimal import Decimal, getcontext
from datetime import datetime
import redis

getcontext().prec = 28

class DecisionExecutor:
    def __init__(self):
        self.redis = redis.Redis()
        self.pubsub = self.redis.pubsub()
        self.pubsub.subscribe('hive.broadcast')
        self.settings = json.load(open('../config/settings.json'))
        self.capital = self.load_capital()
        self.positions = self.load_positions()
        # price cache (mock)
        self.price_cache = {}

    def load_capital(self):
        try:
            with open('../data/capital.json') as f:
                return Decimal(json.load(f)['capital'])
        except:
            return Decimal(str(self.settings.get('paper_capital', 100.0)))

    def save_capital(self):
        with open('../data/capital.json', 'w') as f:
            json.dump({'capital': str(self.capital), 'updated': datetime.utcnow().isoformat()}, f)

    def load_positions(self):
        try:
            with open('../data/positions.json') as f:
                raw = json.load(f)
                # convert to Decimal
                return {tok: {k: Decimal(v) if k in ('entry_price','qty','size_usd') else v for k,v in pos.items()} for tok, pos in raw.items()}
        except:
            return {}

    def save_positions(self):
        # Serialize Decimals to strings
        serializable = {}
        for tok, pos in self.positions.items():
            serializable[tok] = {k: str(v) if isinstance(v, Decimal) else v for k,v in pos.items()}
        with open('../data/positions.json', 'w') as f:
            json.dump(serializable, f, indent=2)

    def get_price(self, token: str) -> Decimal:
        # Mock: use price_data if available or random walk from last known
        # For backtesting, this will be replaced by historical price lookup
        if token in self.price_cache:
            # Slight random move
            last = self.price_cache[token]
            change = Decimal(random.uniform(-0.02, 0.04))
            new = last * (1 + change)
            self.price_cache[token] = new
            return new
        # Default fallback
        return Decimal('0.001')

    def on_signal(self, data):
        if data['type'] != 'trade_signal':
            return
        token = data['token']
        if token in self.positions:
            return  # already have position
        score = data['score']
        if score < self.settings['min_score_to_buy']:
            return
        size_usd = min(self.capital * Decimal(str(self.settings['capital_allocation_pct'])),
                       self.capital * Decimal(str(self.settings['max_position_pct'])))
        if size_usd < Decimal('1.00'):
            return
        price = self.get_price(token)
        if price <= 0:
            return
        qty = size_usd / price
        # record buy
        self.capital -= size_usd
        self.positions[token] = {
            'entry_price': price,
            'qty': qty,
            'size_usd': size_usd,
            'timestamp': datetime.utcnow().isoformat()
        }
        self.save_capital()
        self.save_positions()
        self.redis.publish('hive.broadcast', json.dumps({
            'type': 'trade_executed',
            'token': token,
            'side': 'buy',
            'price': str(price),
            'usd_size': str(size_usd),
            'capital_after': str(self.capital),
            'timestamp': datetime.utcnow().isoformat()
        }))

    def check_positions(self):
        now = datetime.utcnow()
        for token in list(self.positions.keys()):
            pos = self.positions[token]
            price = self.get_price(token)
            entry = pos['entry_price']
            pnl_pct = (price - entry) / entry
            tp_levels = self.settings['take_profit_tiers']
            sl = Decimal(str(self.settings['stop_loss']))
            # Simple: sell full if any TP hit or SL hit
            if pnl_pct >= tp_levels[-1] or pnl_pct <= sl:
                exit_value = pos['qty'] * price
                self.capital += exit_value
                self.redis.publish('hive.broadcast', json.dumps({
                    'type': 'trade_executed',
                    'token': token,
                    'side': 'sell',
                    'price': str(price),
                    'usd_size': str(exit_value),
                    'pnl_pct': str(pnl_pct),
                    'reason': 'tp' if pnl_pct >= tp_levels[-1] else 'sl',
                    'capital_after': str(self.capital),
                    'timestamp': now.isoformat()
                }))
                del self.positions[token]
                self.save_capital()
                self.save_positions()

    def run(self):
        while True:
            # Check messages briefly
            msg = self.pubsub.get_message(timeout=1)
            if msg and msg['type'] == 'message':
                try:
                    data = json.loads(msg['data'])
                    self.on_signal(data)
                except:
                    pass
            # Then check positions every 30 seconds
            time.sleep(30)
            self.check_positions()

if __name__ == '__main__':
    agent = DecisionExecutor()
    agent.run()