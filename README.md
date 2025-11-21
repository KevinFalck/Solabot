# ⚡ Solabot: High-Frequency Solana MEV Arbitrage Engine

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python)
![Solana](https://img.shields.io/badge/Solana-Mainnet-green?style=for-the-badge&logo=solana)
![Jito](https://img.shields.io/badge/MEV-Jito%20Bundles-purple?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)

**Solabot** is a high-performance, asynchronous arbitrage bot designed for the Solana blockchain. It leverages **Jito Bundles** to execute atomic, risk-free trades by bypassing the public mempool and protecting against sandwich attacks.

> **⚠️ Disclaimer**: This software is for educational and research purposes only. MEV strategies are highly competitive and carry financial risks. Use at your own risk.

---

## 🚀 Key Features

- **👻 Shadow Mode (Forward Testing)**: Simulate strategies with real-time market data without spending real funds. Tracks hypothetical profit/loss and Jito tip costs.
- **⚡ Jito Bundle Execution**: Transactions are bundled with a tip and sent directly to Jito validators. If the trade fails, the bundle reverts, ensuring **zero execution risk** (you only pay for successful arbitrage).
- **🛡️ Private Mempool Routing**: Bypasses public RPC nodes to avoid front-running and sandwich attacks.
- **🔍 Multi-Token Scanning**: concurrently scans multiple high-volume pairs (USDC, BONK, RAY, JUP) for arbitrage opportunities.
- **🧠 Smart Profit Calculation**: Automatically accounts for gas fees, Jito tips, and token decimals to ensure net profitability.

---

## 🛠️ Architecture

The bot is built with a modular architecture using `asyncio` for non-blocking operations:

1.  **`JupiterScout`**: Queries the Jupiter Aggregator v6 API to find the best swap routes and price discrepancies.
2.  **`TransactionExecutor`**: Handles transaction building, signing, and bundling. It communicates directly with the Jito Block Engine.
3.  **`VirtualWallet`**: Tracks simulated balances and performance metrics during Shadow Mode.
4.  **`Config`**: Centralized configuration using `pydantic` for robust environment variable management.

---

## 📦 Installation

### Prerequisites
- Python 3.10+
- A Solana Wallet (Private Key)
- Solana RPC Node (Helius, QuickNode, or similar recommended for speed)

### Setup

1.  **Clone the repository**
    ```bash
    git clone https://github.com/yourusername/solabot.git
    cd solabot
    ```

2.  **Create a Virtual Environment**
    ```bash
    python -m venv .venv
    # Windows
    .venv\Scripts\activate
    # Mac/Linux
    source .venv/bin/activate
    ```

3.  **Install Dependencies**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Configuration**
    Create a `.env` file in the root directory:
    ```ini
    # Solana RPC URL (HTTPS)
    SOLANA_RPC_URL=https://mainnet.helius-rpc.com/?api-key=YOUR_KEY
    
    # Wallet Private Key (Base58)
    PRIVATE_KEY=your_base58_private_key_here
    
    # Logging
    LOG_LEVEL=INFO
    ```

---

## 🎮 Usage

### 1. Shadow Mode (Recommended for Testing)
By default, the bot runs in **Shadow Mode**. It scans the market and logs *potential* trades to `backtest_results.csv` without executing them on-chain.

To enable/disable, check `config.py`:
```python
SHADOW_MODE: bool = True # Set to False for LIVE TRADING
```

Run the bot:
```bash
python main.py
```

### 2. Live Execution
**⚠️ WARNING: Real funds will be used.**

1.  Ensure your wallet has sufficient **SOL** for transaction fees and Jito tips.
2.  Ensure you have **USDC** (or your target base asset) in your wallet.
3.  Set `SHADOW_MODE = False` in `config.py`.
4.  Run the bot.

---

## 📊 Configuration (`config.py`)

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `SHADOW_MODE` | Enable simulation mode | `True` |
| `MIN_PROFIT_SOL` | Minimum profit threshold to trigger a trade | `0.001 SOL` |
| `JITO_TIP_LAMPORTS` | Tip paid to validators for bundle inclusion | `1000` |
| `TARGET_TOKENS` | Dictionary of tokens to scan | `USDC`, `BONK`, `RAY`, `JUP` |

---

## 🤝 Contributing

Contributions are welcome! Please open an issue or submit a pull request for any improvements or bug fixes.

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
