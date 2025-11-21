import asyncio
import logging
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.instruction import Instruction, AccountMeta
from solders.transaction import VersionedTransaction
from solders.message import Message
from solders.hash import Hash
from solders.system_program import ID as SYS_PROGRAM_ID
import base64
import aiohttp
from config import settings

# CONFIGURATION
# L'adresse officielle du programme Token Solana
TOKEN_PROGRAM_ID = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
# L'adresse du Mint USDC
USDC_MINT = Pubkey.from_string("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v")

# Setup Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Cleaner")

async def close_account():
    logger.info("🧹 Starting Cleanup Operation...")
    
    wallet = Keypair.from_base58_string(settings.PRIVATE_KEY.get_secret_value())
    rpc_url = settings.SOLANA_RPC_URL
    
    # 1. Dériver l'adresse ATA (Associated Token Account) pour l'USDC
    # C'est l'adresse où sont stockés tes USDC
    SPL_ASSOCIATED_TOKEN_ACCOUNT_PROGRAM_ID = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")
    
    ata_address = Pubkey.find_program_address(
        [bytes(wallet.pubkey()), bytes(TOKEN_PROGRAM_ID), bytes(USDC_MINT)],
        SPL_ASSOCIATED_TOKEN_ACCOUNT_PROGRAM_ID
    )[0]
    
    logger.info(f"Target Account (USDC ATA): {ata_address}")

    # 2. Construire l'instruction 'CloseAccount'
    # Cela dit à Solana : "Ferme ce compte et renvoie la caution (Rent) au propriétaire"
    # Format binaire de l'instruction CloseAccount (9) pour spl-token
    # Layout: [9]
    
    accounts = [
        AccountMeta(pubkey=ata_address, is_signer=False, is_writable=True), # Le compte à fermer
        AccountMeta(pubkey=wallet.pubkey(), is_signer=False, is_writable=True), # Destination des fonds (Toi)
        AccountMeta(pubkey=wallet.pubkey(), is_signer=True, is_writable=False), # Propriétaire (Toi)
    ]
    
    # Instruction ID 9 = CloseAccount
    close_ix = Instruction(
        program_id=TOKEN_PROGRAM_ID,
        accounts=accounts,
        data=bytes([9]) 
    )

    # 3. Récupérer le Blockhash récent
    async with aiohttp.ClientSession() as session:
        # Get Blockhash
        payload = {"jsonrpc": "2.0", "id": 1, "method": "getLatestBlockhash", "params": [{"commitment": "finalized"}]}
        async with session.post(rpc_url, json=payload) as resp:
            data = await resp.json()
            blockhash = data['result']['value']['blockhash']

        # 4. Construire et Signer la Transaction
        msg = Message.new_with_blockhash(
            [close_ix],
            wallet.pubkey(),
            Hash.from_string(blockhash)
        )
        
        tx = VersionedTransaction(msg, [wallet])
        encoded_tx = base64.b64encode(bytes(tx)).decode('utf-8')

        # 5. Envoyer
        logger.info("Sending Close Transaction...")
        send_payload = {
            "jsonrpc": "2.0", 
            "id": 1, 
            "method": "sendTransaction", 
            "params": [encoded_tx, {"encoding": "base64"}]
        }
        
        async with session.post(rpc_url, json=send_payload) as resp:
            result = await resp.json()
            logger.info(f"RESULT: {result}")
            if 'error' in result:
                logger.error("Échec. Vérifie que le solde du compte USDC est bien à 0 (Vide-le via Phantom d'abord).")
            else:
                logger.info("✅ SUCCÈS ! Tu as récupéré ~0.002 SOL.")

if __name__ == "__main__":
    asyncio.run(close_account())