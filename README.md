# Solana DegenBot

**Paper‑trading AI for Solana memecoins — with intelligence, risk management, and RLHF evolution.** Part of the AI Security Hive.

---

## 🎯 Vision

Build a degen‑friendly, self‑learning trading bot that:
- Copies profitable wallets (insider‑style)
- Scans new launches with smart filters
- Manages risk (1% per trade, tiered TP/SL)
- Logs everything for RLHF → adapts over time
- Never uses real money until backtested + approved

This repo contains the **full stack**: backtester, agents, and configuration.

---

## 🏗️ Architecture

```
Coordinator (Xander)
   │
   ├── ScannerAgent (hunter/solana_scanner.py) – DexScreener + Birdeye
   ├── WalletTrackerAgent – monitors 30 profitable wallets
   ├── IntelligenceAgent – scores tokens, emits trade_signal
   ├── Decision/Executor – manages capital, positions, TP/SL
   └── RLAdapter – converts outcomes into alignlab preferences
```

All agents communicate via Redis `hive.broadcast` (or direct channels). State persisted to JSON files (`capital.json`, `positions.json`, `memory/trades_*.jsonl`).

---

## 📦 Components

| Agent | File | Purpose |
|-------|------|---------|
| Backtester | `backtester/engine.py` | 30‑day simulation with mock data; outputs stats (win rate, P&L, max drawdown, 3x/5x/10x counts) |
| Scanner | `agents/hunter/solana_scanner.py` | Real DexScreener + Birdeye calls (mock fallback) |
| WalletTracker | `agents/wallet-tracker/agent.py` | Polls profitable wallets, emits `wallet_trade` events |
| Intelligence | `agents/intelligence/agent.py` | Aggregates scanner + wallet signals, scores, emits `trade_signal` |
| Decision/Executor | `agents/decision/agent.py` | Executes buys/sells, tracks positions, TP/SL |
| RLAdapter | `agents/rl-adapter/agent.py` | Generates RLHF preference pairs for `AdaptiveRLHF-Trainer` |

---

## 🚀 Quick Start

### Backtest First (No API keys)

```bash
cd backtester
pip install -r requirements.txt
python engine.py
```

Outputs:
- `data/backtest_trades.csv` – every simulated trade
- Console stats: total return, win rate, max drawdown, 3x/5x/10x counts

### Running Agents (Paper Mode)

1. Copy `.env.example` to `.env` and fill (optional: Birdeye API key, etc.)
2. Start Redis: `redis-server`
3. Run agents (each in separate terminal or as systemd services):

```bash
# Hunter (scanner)
python -m agents.hunter.solana_scanner

# WalletTracker
python -m agents.wallet-tracker.agent

# Intelligence
python -m agents.intelligence.agent

# Decision/Executor
python -m agents.decision.agent

# RLAdapter
python -m agents.rl-adapter.agent
```

All agents log to `data/` and publish events on the hive bus.

---

## ⚙️ Configuration

Edit `config/settings.json` to adjust risk parameters:

```json
{
  "capital_allocation_pct": 0.01,
  "max_position_pct": 0.02,
  "take_profit_tiers": [0.5, 1.0, 3.0],
  "stop_loss": -0.3,
  "min_score_to_buy": 0.6,
  "wallet_copy_threshold": 3,
  "scan_interval_seconds": 10,
  "wallet_poll_interval_seconds": 30,
  "backtest_days": 30,
  "paper_capital": 100.0
}
```

---

## 🧠 Safety Rules (Locked)

- Max 1% capital per trade
- Paper‑only until backtest shows consistent profit + explicit approval
- Use `web3-security-scout` to auto‑skip rugs (mint authority not revoked, liquidity not locked)
- Never store real private keys; paper wallet only
- Rate‑limit API calls; cache prices in Redis
- Use `Decimal` for all financial math

---

## 📊 Monitoring

- Trade log: `data/treasury_log.jsonl`
- Capital & positions: `data/capital.json`, `data/positions.json`
- RLHF preferences: `data/prefs/trades.jsonl`
- Hive messages: Redis `hive.broadcast`

You can build a Streamlit dashboard (add to HiveSec‑Hub) to view live P&L and trade history.

---

## 🧪 Backtest Results Interpretation

- **Win rate:** aim > 55%
- **Max drawdown:** < 20%
- **3x/5x/10x trades:** count of multi‑baggers; >= 5 such trades in 30d is promising
- **Total return:** 2–5% daily compounded is realistic in good market; >10% daily is exceptional

If backtest fails, tweak thresholds, add more wallets, or improve scoring before any paper live.

---

## 🔮 Roadmap

- Week 1: Backtest + capital persistence + Decimal fix (done)
- Week 2: WalletTracker + Intelligence scoring
- Week 3: Decision/Executor upgrade (TP/SL) + RLAdapter
- Week 4: Live paper run + Streamlit dashboard + 200 trades

---

## 📄 License

MIT

---

## 🙏 Credits

Built by [GBOYEE](https://github.com/GBOYEE) as part of the AI Security Hive. Uses `web3-security-scout` and `alignlab` ecosystem.

---

*Remember: This is paper trading only. Memecoins are extremely risky. Never risk real capital without extensive testing and legal compliance in your jurisdiction.*