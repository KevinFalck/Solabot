import aiohttp
import base64
import logging
import json
import socket
import ssl
from typing import Optional, Union

import solders.transaction
import solders.keypair
import solders.pubkey
from solders.transaction import VersionedTransaction
from solana.rpc.async_api import AsyncClient
from solana.rpc.types import TxOpts
import random
import solders.system_program
import solders.instruction
from solders.pubkey import Pubkey
from solders.hash import Hash
from solders.message import Message
from solders.system_program import transfer, TransferParams

from config import settings
from models.schemas import JupiterQuote, ArbitrageOpportunity
from core.scout import HardcodedResolver

# Configure logging
logger = logging.getLogger(__name__)

class TransactionExecutor:
    """
    Executor class responsible for building and sending transactions.
    """
    JUPITER_SWAP_API_URL = "https://quote-api.jup.ag/v6/swap"
    JUPITER_HOST = "quote-api.jup.ag"
    TARGET_IP = "104.18.43.59"

    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self.rpc_client: Optional[AsyncClient] = None
        self.payer_keypair: Optional[solders.keypair.Keypair] = None

    async def __aenter__(self):
        # 1. Setup Custom Resolver (Same as Scout)
        resolver = HardcodedResolver({
            self.JUPITER_HOST: self.TARGET_IP
        })

        # 2. Setup SSL Context (Blindée)
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

        # 3. Create Connector
        connector = aiohttp.TCPConnector(
            resolver=resolver,
            ssl=ssl_context,
            family=socket.AF_INET
        )

        self.session = aiohttp.ClientSession(connector=connector)
        self.rpc_client = AsyncClient(settings.SOLANA_RPC_URL)
        
        # Load Private Key
        try:
            self.payer_keypair = solders.keypair.Keypair.from_base58_string(
                settings.PRIVATE_KEY.get_secret_value()
            )
        except Exception as e:
            logger.critical(f"Failed to load private key: {e}")
            raise

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
        if self.rpc_client:
            await self.rpc_client.close()

    async def get_swap_transaction(self, quote: JupiterQuote, user_public_key: str) -> Optional[VersionedTransaction]:
        """
        Get the serialized swap transaction from Jupiter.
        """
        if not self.session:
            raise RuntimeError("Session not initialized.")

        payload = {
            "quoteResponse": quote.model_dump(mode='json', exclude_none=True),
            "userPublicKey": user_public_key,
            "wrapAndUnwrapSol": True,
        }

        try:
            # Use standard URL, resolver handles routing
            async with self.session.post(self.JUPITER_SWAP_API_URL, json=payload) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Jupiter Swap API Error ({response.status}): {error_text}")
                    return None
                
                data = await response.json()
                swap_transaction_b64 = data.get("swapTransaction")
                
                if not swap_transaction_b64:
                    logger.error("No swapTransaction in response")
                    return None
                
                tx_bytes = base64.b64decode(swap_transaction_b64)
                versioned_tx = VersionedTransaction.from_bytes(tx_bytes)
                
                return versioned_tx

        except Exception as e:
            logger.error(f"Failed to get swap transaction: {e}")
            return None

    async def execute_strategy(self, quote: JupiterQuote) -> bool:
        """
        Executes the strategy by swapping based on the provided quote.
        """
        if not self.payer_keypair:
            logger.error("No payer keypair loaded.")
            return False

        user_pubkey = str(self.payer_keypair.pubkey())
        
        logger.info(f"Getting swap transaction for quote...")
        
        # 1. Get Transaction
        versioned_tx = await self.get_swap_transaction(quote, user_pubkey)
        if not versioned_tx:
            logger.error("Failed to build swap transaction.")
            return False

        # 2. Create Jito Tip Tx
        logger.info("Creating Jito Tip...")
        # Extract blockhash from swap transaction
        recent_blockhash = versioned_tx.message.recent_blockhash
        tip_tx = self.create_tip_transaction(recent_blockhash)
        if not tip_tx:
             logger.error("Failed to create Jito tip.")
             return False
            
        # 3. Sign and Send via Jito Bundle
        logger.info("Signing and sending bundle...")
        # Bundle: [Swap Tx, Tip Tx]
        bundle_id = await self.send_jito_bundle([versioned_tx, tip_tx])
        
        if bundle_id:
            logger.info(f"Strategy executed successfully! Bundle ID: {bundle_id}")
            return True
        else:
            logger.error("Strategy execution failed.")
            return False

    def create_tip_transaction(self, recent_blockhash: Hash) -> Optional[VersionedTransaction]:
        """
        Creates a tip transaction to be bundled with the swap transaction.
        """
        try:
            # Ensure we have a valid Hash object, not a string
            # recent_blockhash passed from VersionedTransaction.message.recent_blockhash is already a Hash object usually.
            # But to be safe and follow the snippet:
            blockhash_obj = Hash.from_string(str(recent_blockhash))
            
            tip_account_str = random.choice(settings.JITO_TIP_ACCOUNTS)
            tip_account = Pubkey.from_string(tip_account_str)
            tip_amount = settings.JITO_TIP_LAMPORTS

            ix = transfer(
                TransferParams(
                    from_pubkey=self.payer_keypair.pubkey(),
                    to_pubkey=tip_account,
                    lamports=tip_amount
                )
            )
            
            msg = Message.new_with_blockhash(
                [ix],
                self.payer_keypair.pubkey(),
                blockhash_obj
            )
            
            tx = VersionedTransaction(msg, [self.payer_keypair])
            return tx
            
        except Exception as e:
            logger.error(f"Failed to create tip transaction: {e}")
            return None
            
        except Exception as e:
            logger.error(f"Failed to create tip transaction: {e}")
            return None

    async def send_jito_bundle(self, transactions: list[Union[VersionedTransaction, solders.transaction.Transaction]]) -> Optional[str]:
        """
        Sends a bundle of transactions to the Jito Block Engine using Direct IP.
        """
        # 1. Encode Transactions
        encoded_txs = []
        try:
            # We need the blockhash from the first transaction (Swap Tx) for the Tip Tx if it's legacy and unsigned
            recent_blockhash = None
            if isinstance(transactions[0], VersionedTransaction):
                recent_blockhash = transactions[0].message.recent_blockhash
            
            for tx in transactions:
                if isinstance(tx, VersionedTransaction):
                    # It's the swap tx, already compiled but needs signing
                    # Note: If it's already signed (e.g. by Jupiter? No, we sign it), we might double sign?
                    # Jupiter returns unsigned tx. We sign it here.
                    message = tx.message
                    signed_tx = VersionedTransaction(message, [self.payer_keypair])
                    encoded_txs.append(base64.b64encode(bytes(signed_tx)).decode('utf-8'))
                
                elif isinstance(tx, solders.transaction.Transaction):
                    # It's the tip tx (Legacy)
                    if not tx.signatures: # If not signed
                         if not recent_blockhash:
                              logger.error("No blockhash found for tip transaction")
                              return None
                         tx.sign([self.payer_keypair], recent_blockhash)
                    encoded_txs.append(base64.b64encode(bytes(tx)).decode('utf-8'))

        except Exception as e:
            logger.error(f"Failed to encode transactions: {e}")
            return None

        # 2. Send to Jito (Direct IP Fix)
        # We bypass DNS by targeting the IP directly
        jito_direct_ip = "141.98.216.96" # Jito NY
        jito_real_host = "ny.mainnet.block-engine.jito.wtf"
        
        url = f"https://{jito_direct_ip}/api/v1/bundles"
        
        headers = {
            "Content-Type": "application/json",
            "Host": jito_real_host
        }

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "sendBundle",
            "params": [encoded_txs]
        }

        # Create a dedicated connector for this request to ensure settings are applied
        connector = aiohttp.TCPConnector(family=socket.AF_INET, ssl=False, force_close=True)

        logger.info(f"🚀 Sending Jito Bundle to {jito_real_host} (IP: {jito_direct_ip})...")
        
        try:
            async with aiohttp.ClientSession(connector=connector) as session:
                async with session.post(url, json=payload, headers=headers) as response:
                    # Check status code first
                    if response.status != 200:
                        logger.error(f"Jito HTTP Error ({response.status}): {await response.text()}")
                        return None

                    result = await response.json()
                    
                    if 'result' in result:
                        bundle_id = result['result']
                        logger.info(f"✅ Jito Bundle Sent! ID: {bundle_id}")
                        logger.info("⏳ Check Solscan. (If no TX appears, the bundle was dropped = No Cost)")
                        return bundle_id
                    else:
                        logger.error(f"❌ Jito RPC Error: {result}")
                        return None
                        
        except Exception as e:
            logger.error(f"Jito Connection Failed: {e}")
            return None

    async def sign_and_send_transaction(self, versioned_tx: VersionedTransaction) -> Optional[str]:
        """
        Sign and send a transaction via RPC (Fallback).
        """
        if not self.payer_keypair:
            return None
            
        message = versioned_tx.message
        signed_tx = VersionedTransaction(message, [self.payer_keypair])
        
        try:
            logger.info("Sending transaction via RPC...")
            resp = await self.rpc_client.send_transaction(
                signed_tx,
                opts=TxOpts(skip_preflight=True)
            )
            
            print(f"RPC RESPONSE: {resp}")
            logger.info(f"RPC RESPONSE OBJECT: {resp}")

            if hasattr(resp, 'value'):
                sig = str(resp.value)
            else:
                sig = str(resp)

            logger.info(f"Transaction sent! Signature: {sig}")
            return sig
            
        except Exception as e:
            logger.error(f"Failed to send transaction: {e}")
            print(f"RPC ERROR: {e}")
            return None

