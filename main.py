import asyncio
import logging
import random
import csv
import os
from datetime import datetime
import colorama
from colorama import Fore, Style

from config import settings
from core.scout import JupiterScout
from core.execution import TransactionExecutor
from models.schemas import ArbitrageOpportunity

# Initialize colorama
colorama.init()

# Configure Logging
logging.basicConfig(
    level=settings.LOG_LEVEL,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("Solabot")

class VirtualWallet:
    def __init__(self, initial_balance=1000.0):
        self.balance = initial_balance

    def update_balance(self, profit_usd):
        self.balance += profit_usd
        return self.balance

async def main():
    mode_str = "SHADOW MODE (Forward Testing)" if settings.SHADOW_MODE else "LIVE EXECUTION MODE"
    logger.info(f"{Fore.CYAN}Starting Solabot - {mode_str}...{Style.RESET_ALL}")
    logger.info(f"RPC URL: {settings.SOLANA_RPC_URL}")
    logger.info(f"Wallet: ...{str(settings.PRIVATE_KEY.get_secret_value())[-4:]}")

    # Constants
    SOL_MINT = "So11111111111111111111111111111111111111112"
    USDC_MINT = settings.TARGET_TOKENS.get("USDC", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v")
    
    # Trading Config
    TRADE_AMOUNT_USD = 100.0 # Amount to trade in USD for simulation
    USDC_DECIMALS = 6
    AMOUNT_IN_USDC = int(TRADE_AMOUNT_USD * (10 ** USDC_DECIMALS))
    
    # Virtual Wallet
    wallet = VirtualWallet(initial_balance=1000.0)
    
    # CSV Setup
    csv_file = "backtest_results.csv"
    if settings.SHADOW_MODE and not os.path.exists(csv_file):
        with open(csv_file, mode='w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["Timestamp", "Token", "Input_USDC", "Output_USDC", "Gross_Profit_USD", "Net_Profit_USD", "Cumulative_Balance"])

    async with JupiterScout() as scout, TransactionExecutor() as executor:
        logger.info(f"{Fore.GREEN}Bot initialized and running.{Style.RESET_ALL}")
        
        try:
            while True:
                # Iterate through TARGET_TOKENS
                for token_symbol, token_mint in settings.TARGET_TOKENS.items():
                    try:
                        if token_symbol == "USDC":
                            continue # Skip USDC-USDC pair
                            
                        logger.info(f"Scanning {token_symbol}...")

                        # 1. Quote A: USDC -> Token
                        quote_a = await scout.get_quote(USDC_MINT, token_mint, AMOUNT_IN_USDC)
                        if not quote_a:
                            logger.warning(f"Failed to get USDC -> {token_symbol} quote")
                            continue
                        
                        amount_token = int(quote_a.outAmount)

                        # 2. Quote B: Token -> USDC
                        quote_b = await scout.get_quote(token_mint, USDC_MINT, amount_token)
                        if not quote_b:
                            logger.warning(f"Failed to get {token_symbol} -> USDC quote")
                            continue

                        amount_out_usdc = int(quote_b.outAmount)
                        
                        # Calculate Profit
                        gross_profit_atomic = amount_out_usdc - AMOUNT_IN_USDC
                        gross_profit_usd = gross_profit_atomic / (10 ** USDC_DECIMALS)
                        
                        logger.info(
                            f"Quote: {TRADE_AMOUNT_USD} USDC -> {amount_token} {token_symbol} -> {amount_out_usdc / 10**6:.6f} USDC | "
                            f"Gross Profit: ${gross_profit_usd:.6f}"
                        )

                        # 3. Decision Logic
                        if settings.SHADOW_MODE:
                            # Calculate Net Profit (Gross - Tip)
                            # Assume Tip = 50000 lamports. Need SOL price.
                            sol_quote = await scout.get_quote(SOL_MINT, USDC_MINT, 1_000_000_000)
                            sol_price = float(sol_quote.outAmount) / 10**6 if sol_quote else 0
                            
                            tip_lamports = 50000
                            tip_cost_usd = (tip_lamports / 10**9) * sol_price if sol_price > 0 else 0.01 # Fallback $0.01
                            
                            net_profit_usd = gross_profit_usd - tip_cost_usd
                            new_balance = wallet.update_balance(net_profit_usd)
                            
                            # Log to CSV
                            with open(csv_file, mode='a', newline='') as f:
                                writer = csv.writer(f)
                                writer.writerow([
                                    datetime.now(), 
                                    token_symbol, 
                                    TRADE_AMOUNT_USD, 
                                    amount_out_usdc / 10**6, 
                                    gross_profit_usd, 
                                    net_profit_usd, 
                                    new_balance
                                ])
                            
                            if net_profit_usd > 0:
                                logger.info(f"{Fore.GREEN}👻 SHADOW TRADE: Would have won ${net_profit_usd:.4f}. New Virtual Balance: ${new_balance:.2f}{Style.RESET_ALL}")
                            else:
                                logger.info(f"{Fore.YELLOW}👻 SHADOW TRADE: Loss/Neutral. Net: ${net_profit_usd:.4f}. Balance: ${new_balance:.2f}{Style.RESET_ALL}")

                        else:
                            # LIVE MODE
                            # Check profitability against configured tip
                            sol_quote = await scout.get_quote(SOL_MINT, USDC_MINT, 1_000_000_000)
                            sol_price = float(sol_quote.outAmount) / 10**6 if sol_quote else 0
                            tip_cost_usd = (settings.JITO_TIP_LAMPORTS / 10**9) * sol_price if sol_price > 0 else 0.0002 # approx
                            
                            if gross_profit_usd > tip_cost_usd:
                                 logger.info(f"{Fore.GREEN}🔥 OPPORTUNITY! Profit ${gross_profit_usd:.4f} > Tip ${tip_cost_usd:.4f}{Style.RESET_ALL}")
                                 logger.info("Executing strategy...")
                                 # Execute the first leg (USDC -> Token)
                                 await executor.execute_strategy(quote_a)
                                 
                                 logger.info("Waiting 10s for verification...")
                                 await asyncio.sleep(10)
                            else:
                                 logger.info(f"{Fore.RED}❌ Profit too low. Skipping.{Style.RESET_ALL}")

                    finally:
                        # Small delay between tokens to avoid Rate Limits
                        sleep_time = random.uniform(3.0, 6.0)
                        logger.info(f"💤 Sleeping {sleep_time:.2f}s before next token...")
                        await asyncio.sleep(sleep_time)

                # Removed batch sleep to prevent bursts
                # Loop continues immediately to next batch (but we sleep between tokens now)

        except KeyboardInterrupt:
            logger.info(f"{Fore.RED}Bot stopped by user.{Style.RESET_ALL}")
        except Exception as e:
            logger.critical(f"Unexpected error: {e}", exc_info=True)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
