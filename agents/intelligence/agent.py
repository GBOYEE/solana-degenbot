"""Intelligence Agent — aggregates scanner & wallet signals, scores, emits trade_signal."""
import json, time
import redis
from datetime import datetime, timedelta

class Intelligence:
    def __init__(self):
        self.redis = redis.Redis()
        self.pubsub = self.redis.pubsub()
        self.pubsub.subscribe('hive.broadcast')
        self.copy_threshold = 3
        self.min_score = 0.6
        self.recent_wallet_buys = {}  # token -> {count, last_time}

    def on_message(self, data):
        typ = data.get('type')
        if typ == 'wallet_trade' and data.get('side') == 'buy':
            token = data['token']
            self.recent_wallet_buys.setdefault(token, {'count': 0, 'wallets': set()})
            self.recent_wallet_buys[token]['count'] += 1
            self.recent_wallet_buys[token]['wallets'].add(data['wallet'])
        elif typ == 'scanner_candidate':
            token = data['token']
            score = data.get('score', 0)
            if score >= self.min_score and self.recent_wallet_buys.get(token, {}).get('count', 0) >= self.copy_threshold:
                # Emit trade signal
                self.redis.publish('hive.broadcast', json.dumps({
                    'type': 'trade_signal',
                    'token': token,
                    'symbol': data.get('symbol', ''),
                    'score': score,
                    'timestamp': datetime.utcnow().isoformat()
                }))

    def run(self):
        for msg in self.pubsub.listen():
            if msg['type'] == 'message':
                try:
                    data = json.loads(msg['data'])
                    self.on_message(data)
                except json.JSONDecodeError:
                    continue

if __name__ == '__main__':
    agent = Intelligence()
    agent.run()