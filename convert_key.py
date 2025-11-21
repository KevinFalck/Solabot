import base58

# Colle ton tableau entier ici entre les crochets
# Exemple : raw_key = [7, ... reste des chiffres ...]
raw_key = []


# Conversion
try:
    # On transforme la liste d'entiers en bytes, puis on encode en Base58
    byte_array = bytes(raw_key)
    base58_string = base58.b58encode(byte_array).decode('utf-8')
    
    print("\n--- TA CLÉ PRIVÉE EN BASE58 ---")
    print(base58_string)
    print("-------------------------------")
    print("Copie cette chaîne dans ton fichier .env pour la variable PRIVATE_KEY")
except Exception as e:
    print(f"Erreur : {e}")
    print("Vérifie que tu as bien copié tous les chiffres et enlevé les 'X' ou commentaires.")