"""RLAdapter — converts trade outcomes into RLHF preference pairs for alignlab."""
import json, time, decimal
from decimal import Decimal
import redis
from datetime import datetime

class RLAdapter:
    def __init__(self):
        self.redis = redis.Redis()
        self.pubsub = self.redis.pubsub()
        self.pubsub.subscribe('hive.broadcast')
        self.trades = []  # could also read from data/treasury_log.jsonl
        self.prefs_out = '../data/prefs/trades.jsonl'

    def on_trade(self, data):
        if data.get('type') not in ('trade_executed', 'trade_signal'):
            return
        self.trades.append(data)
        # When we have both a signal and its outcome, create a preference pair
        # For now, we'll batch every 10 trades
        if len(self.trades) >= 10:
            self.generate_preferences()
            self.trades = []  # reset

    def generate_preferences(self):
        # Very simple: if sell with positive pnl -> good; negative -> bad
        pairs = []
        for t in self.trades:
            if t.get('type') == 'trade_executed' and t.get('side') == 'sell':
                pnl = Decimal(t.get('pnl_pct', '0'))
                label = 'good' if pnl > 0 else 'bad'
                chosen = f"pnl={pnl}"
                rejected = f"pnl={Decimal('0')}" if label=='good' else f"pnl={Decimal('1')}"
                pairs.append({
                    'prompt': f"token={t['token']} score=0.8",
                    'chosen': chosen,
                    'rejected': rejected,
                    'metadata': {'pnl': str(pnl), 'token': t['token']}
                })
        # Write to prefs file (append)
        with open(self.prefs_out, 'a') as f:
            for p in pairs:
                f.write(json.dumps(p) + '\n')
        print(f"[RLAdapter] Wrote {len(pairs)} preference pairs")

    def run(self):
        for msg in self.pubsub.listen():
            if msg['type'] == 'message':
                try:
                    data = json.loads(msg['data'])
                    self.on_trade(data)
                except:
                    continue

if __name__ == '__main__':
    agent = RLAdapter()
    agent.run()