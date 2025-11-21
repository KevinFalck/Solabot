import aiohttp
from aiohttp.abc import AbstractResolver
import logging
import json
import socket
import ssl
from typing import Optional, List, Dict
from decimal import Decimal

from config import settings
from models.schemas import JupiterQuote, ArbitrageOpportunity, RoutePlan

# Configure logging
logger = logging.getLogger(__name__)

class HardcodedResolver(AbstractResolver):
    """
    Custom resolver to bypass system DNS and force specific IPs
    while preserving correct SNI (Server Name Indication).
    """
    def __init__(self, ip_map: Dict[str, str]):
        self.ip_map = ip_map

    async def resolve(self, host: str, port: int = 0, family: int = socket.AF_INET) -> List[Dict]:
        if host in self.ip_map:
            return [{
                'hostname': host,
                'host': self.ip_map[host],
                'port': port,
                'family': family,
                'proto': 0,
                'flags': 0
            }]
        # For this bot, we only expect to resolve the mapped hosts.
        # If we needed others, we'd need a fallback, but let's keep it strict for now.
        raise OSError(f"Host {host} not in hardcoded map")

    async def close(self):
        pass

class JupiterScout:
    """
    Scout class responsible for finding arbitrage opportunities using Jupiter API.
    """
    JUPITER_QUOTE_API_URL = "https://quote-api.jup.ag/v6/quote"
    JUPITER_HOST = "quote-api.jup.ag"
    
    # Cloudflare IP for jup.ag / quote-api.jup.ag
    TARGET_IP = "104.18.43.59" 

    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        # 1. Setup Custom Resolver
        # This tricks aiohttp into thinking it resolved the domain via DNS,
        # but actually gives it our hardcoded IP.
        # Crucially, aiohttp still uses the hostname for SSL SNI.
        resolver = HardcodedResolver({
            self.JUPITER_HOST: self.TARGET_IP
        })

        # 2. Setup SSL Context (Blindée: No verification)
        # We disable verification to avoid local cert issues, 
        # but we KEEP the SSL layer active for HTTPS.
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

        # 3. Create Connector
        connector = aiohttp.TCPConnector(
            resolver=resolver,
            ssl=ssl_context,
            family=socket.AF_INET # Force IPv4
        )
        
        self.session = aiohttp.ClientSession(connector=connector)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def get_quote(
        self, 
        input_mint: str, 
        output_mint: str, 
        amount: int, 
        slippage_bps: int = 50
    ) -> Optional[JupiterQuote]:
        """
        Fetch a quote from Jupiter API v6.
        """
        if not self.session:
            raise RuntimeError("Session not initialized. Use 'async with JupiterScout() ...'")

        params = {
            "inputMint": input_mint,
            "outputMint": output_mint,
            "amount": str(amount),
            "slippageBps": str(slippage_bps),
            "onlyDirectRoutes": "false",
            "asLegacyTransaction": "false",
        }

        try:
            # We use the standard URL. The custom resolver handles the routing.
            async with self.session.get(self.JUPITER_QUOTE_API_URL, params=params) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Jupiter API Error ({response.status}): {error_text}")
                    return None
                
                data = await response.json()
                return JupiterQuote(**data)
        except Exception as e:
            logger.error(f"Failed to fetch quote: {e}")
            return None

    async def find_arbitrage_opportunity(
        self, 
        token_a_mint: str, 
        token_b_mint: str, 
        amount_in: int
    ) -> Optional[ArbitrageOpportunity]:
        """
        Simple 2-hop arbitrage check: Token A -> Token B -> Token A.
        """
        # Step 1: Quote A -> B
        quote_a_to_b = await self.get_quote(token_a_mint, token_b_mint, amount_in)
        if not quote_a_to_b:
            return None
            
        amount_b = int(quote_a_to_b.outAmount)
        
        # Step 2: Quote B -> A
        quote_b_to_a = await self.get_quote(token_b_mint, token_a_mint, amount_b)
        if not quote_b_to_a:
            return None
            
        amount_out = int(quote_b_to_a.outAmount)
        
        # Check Profitability
        gross_profit = amount_out - amount_in
        
        if gross_profit > 0:
            combined_routes = quote_a_to_b.routePlan + quote_b_to_a.routePlan
            
            opp = ArbitrageOpportunity(
                id=f"{token_a_mint}-{token_b_mint}-{amount_in}",
                input_token=token_a_mint,
                output_token=token_a_mint,
                amount_in=amount_in,
                expected_amount_out=amount_out,
                gross_profit=gross_profit,
                routes=combined_routes
            )
            return opp
            
        return None
