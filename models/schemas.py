from typing import List, Optional
from pydantic import BaseModel, Field, validator
from decimal import Decimal

# --- Configuration Models ---

class TokenConfig(BaseModel):
    """Configuration for a token used in arbitrage."""
    symbol: str
    mint_address: str
    decimals: int

# --- Jupiter API Models ---

class SwapInfo(BaseModel):
    """Information about a specific swap within a route."""
    ammKey: str
    label: str
    inputMint: str
    outputMint: str
    inAmount: str
    outAmount: str
    feeAmount: str
    feeMint: str

class RoutePlan(BaseModel):
    """Represents a step in the route plan from Jupiter."""
    swapInfo: SwapInfo
    percent: int

class JupiterQuote(BaseModel):
    """
    Response model for Jupiter Quote API (v6).
    """
    inputMint: str
    inAmount: str
    outputMint: str
    outAmount: str
    otherAmountThreshold: str
    swapMode: str
    slippageBps: int
    platformFee: Optional[str] = None
    priceImpactPct: str
    routePlan: List[RoutePlan]
    contextSlot: Optional[int] = None
    timeTaken: Optional[float] = None

# --- Internal Arbitrage Models ---

class ArbitrageOpportunity(BaseModel):
    """
    Represents a detected arbitrage opportunity.
    """
    id: str = Field(..., description="Unique identifier for the opportunity")
    input_token: str = Field(..., description="Mint address of the input token")
    output_token: str = Field(..., description="Mint address of the output token (should be same as input for arb)")
    amount_in: int = Field(..., description="Input amount in raw units")
    expected_amount_out: int = Field(..., description="Expected output amount in raw units from Jupiter")
    gross_profit: int = Field(..., description="Gross profit in raw units")
    routes: List[RoutePlan] = Field(..., description="The route plan to execute")
    
    @property
    def profit_pct(self) -> float:
        if self.amount_in == 0:
            return 0.0
        return ((self.expected_amount_out - self.amount_in) / self.amount_in) * 100

class ExecutionRequest(BaseModel):
    """
    Request to execute a trade via Jito Bundle.
    """
    opportunity: ArbitrageOpportunity
    priority_fee_micro_lamports: int
    jito_tip_lamports: int
