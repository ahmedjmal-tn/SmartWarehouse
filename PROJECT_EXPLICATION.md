# smartWareHouse - Explication technique detaillee (LLM, RAG, Agent, Backend)

Ce document explique comment chaque bloc fonctionne: OCR, RAG, Agent, LLM local,
chatbot, base de donnees et backend FastAPI. Tout est en local sauf l OCR Gemini.

## Vue d ensemble
- Frontend: Next.js dans `frontend/`
- Backend: FastAPI dans `main.py`
- Vision (plaque): YOLO local + OCR Gemini dans `src/vision.py`
- LLM local: Ollama llama3 via HTTP dans `src/llm_client.py`
- Agent decisionnel: `src/agent.py`
- RAG (regles): `src/rag_engine.py` + docs `data/`
- DB MySQL: `src/database.py`

## 1) Vision + OCR (plaque)
Objectif: trouver la plaque dans une image et extraire le texte.
Etapes:
1. YOLO detecte la plaque (modele local `smartALPR_best.pt`)
2. On crop la zone plaque
3. OCR via Gemini Vision (API autorisee uniquement pour l OCR)
4. On retourne le texte de la plaque

Fichier cle: `src/vision.py`

## 2) LLM local (Ollama)
Objectif: remplacer Gemini pour le raisonnement et le chatbot.
Le LLM local est acces via Ollama:
- URL: `http://localhost:11434`
- Modeles: `llama3` (ou autre)
- Appel: `/api/chat` avec fallback automatique vers `/api/generate`

Fichier cle: `src/llm_client.py`

Ce client gere:
- timeout
- retry
- logs simples
- fallback `/api/generate` si `/api/chat` renvoie une erreur

## 3) RAG (retrieval)
Objectif: fournir des regles metier sans halluciner.
Pipeline:
1. Charger les docs dans `data/`
2. Decouper en chunks (800 caracteres + overlap 150)
3. Embeddings locaux (SentenceTransformer `all-MiniLM-L6-v2`)
4. Stocker dans ChromaDB local `warehouse_db`
5. Rechercher les chunks pertinents au moment du prompt

Fichier cle: `src/rag_engine.py`

Docs importants:
- `data/policies/general.md`
- `data/gates/gate_map.md`
- `data/exceptions/incidents.md`
- `data/exceptions/truck_registration.md`
- `data/clients/*.md`

## 4) Agent decisionnel (raisonnement)
Objectif: prendre une decision gate / priorite / action avec justification courte.
Regle principale: ne jamais inventer des chiffres.

Logique agent:
1. Prendre le texte OCR (plaque)
2. Chercher la plaque dans la table `camion`
3. Si camion inconnu:
   - RAG fournit la procedure (port N5, securite, enregistrement)
   - decision: HOLD + MANUAL_CHECK
4. Si camion connu:
   - recuperer idClient
   - recuperer les commandes du client
   - si aucune commande: HOLD + MANUAL_CHECK
   - sinon: construire FACTS (idCommande, statut, produit, stock, depot)
5. Ajouter RULES (RAG)
6. Envoyer FACTS+RULES au LLM local
7. Parser JSON strict et valider schema
8. Si JSON invalide: repair prompt puis fallback

Sortie JSON attendue:
```
{
  "decision": {"gate": "A|B|C|D|HOLD", "priority": 1-5, "action": "ALLOW|HOLD|MANUAL_CHECK"},
  "justification": "max 2 phrases",
  "sources": [{"source": "...", "category": "..."}]
}
```

Fichier cle: `src/agent.py`

## 5) Chatbot transactionnel
Objectif: convertir le message utilisateur en intent + details JSON strict.
Exemples:
- "Client Alpha commande 5 Cartons A4"
- "Inscrire nouveau client: Karim"

Logique:
1. Recuperer liste clients / produits depuis MySQL
2. Verifier si la question est "stock" ou "commande":
   - reponse directe depuis DB (pas de LLM)
3. Verifier si la question est "comment faire / procedure":
   - RAG interroge les documents et retourne les etapes
4. Sinon, appeler le LLM local (Ollama)
4. Valider JSON strict (Pydantic)
5. Slot filling:
   - si client / produit / quantity manque -> poser une question
6. Executer DB:
   - intent=register -> create_new_client
   - intent=order -> create_new_order

Fichier cle: `main.py` (endpoint `/chatbot-order`)

## 6) Backend FastAPI
Endpoints:
- `POST /process-entrance`
  - image -> OCR -> agent -> decision JSON
  - met a jour statut commande si besoin
- `POST /chatbot-order`
  - message utilisateur -> intent -> DB
- `GET /health`
  - etat OCR, DB, RAG, Ollama

Fichier cle: `main.py`

## 7) Base de donnees MySQL
Tables:
- camion, client, commande, depot, produit, user, gerant

Important:
- le LLM ne cree jamais de chiffres
- tous les chiffres viennent de MySQL

Fichier cle: `src/database.py`

## 8) Configuration (.env)
```
GEMINI_API_KEY=...        # OCR uniquement
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=
DB_NAME=smart_warehouse
OLLAMA_HOST=http://localhost:11434
LLM_CHAT_MODEL=llama3
LLM_AGENT_MODEL=llama3
LLM_TEMPERATURE=0.2
CHAT_DB_PATH=./chat_history.db
RAG_DATA_DIR=./data
RAG_REBUILD=false
```

## 9) Execution rapide
Backend:
```
python main.py
```

Frontend:
```
cd frontend
npm run dev
```

RAG (si besoin):
```
python src/rag_engine.py
```

## 10) Points de securite et robustesse
- Aucun appel LLM externe pour agent/chatbot
- OCR Gemini uniquement
- Validation JSON stricte
- Fallback HOLD si facts absents
- RAG ajoute des consignes sans modifier la DB
