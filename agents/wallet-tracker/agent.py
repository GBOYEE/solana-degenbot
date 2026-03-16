"""WalletTracker Agent — monitors profitable wallets and emits insider_signal events."""
import os, json, time, random
from datetime import datetime, timedelta
import redis

WALLETS = [
    "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",  # placeholder; replace with real
    # Add up to 30 later
]

class WalletTracker:
    def __init__(self):
        self.redis = redis.Redis()
        self.pubsub = self.redis.pubsub()
        self.pubsub.subscribe('hive.broadcast')  # for potential sync
        self.last_seen = {}

    def check_wallet(self, wallet: str):
        # Mock: randomly emit a buy for a random token
        if random.random() < 0.1:  # 10% chance to "buy"
            token = f"TKN{random.randint(0, 99):03}"
            symbol = f"T{random.randint(100,999)}"
            return {
                'wallet': wallet,
                'token': token,
                'symbol': symbol,
                'side': 'buy',
                'amount_usd': Decimal(random.uniform(10, 500)),
                'timestamp': datetime.utcnow().isoformat()
            }
        return None

    def run(self):
        while True:
            for wallet in WALLETS:
                event = self.check_wallet(wallet)
                if event:
                    self.redis.publish('hive.broadcast', json.dumps({
                        'type': 'wallet_trade',
                        **event
                    }))
            time.sleep(int(os.getenv('WALLET_POLL_INTERVAL', '30')))

if __name__ == '__main__':
    agent = WalletTracker()
    agent.run()