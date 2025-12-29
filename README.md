# 🏭 SmartWarehouse AI - v2.0 Enhanced

![Status](https://img.shields.io/badge/Status-Production%20Ready-success)
![Python](https://img.shields.io/badge/Python-3.11+-blue)
![React](https://img.shields.io/badge/React-Next.js-black)
![AI](https://img.shields.io/badge/AI-LLM%20%2B%20RAG-purple)

**Système d'automatisation logistique intelligent** combinant :
- 🎯 Détection de plaques (YOLO + Gemini OCR)
- 🧠 Agent décisionnel (LLM + RAG)
- 💬 Chatbot contextualisé multi-scénarios
- 📊 Base de données SQL complète
- 🎨 Interface moderne React/Next.js

---

## 🚀 Nouveautés v2.0

✨ **UI/UX Professionnelle** : Design bleu/indigo épuré, 3 colonnes (Sessions | Chat | Camera)  
✨ **Chatbot Intelligent** : Scénarios chaînés, anti-hallucination, clarifications contextuelles  
✨ **Historique Complet** : Modal d'historique des entrées (50 dernières)  
✨ **Loaders UX** : Feedback visuel à chaque étape du pipeline IA  
✨ **Nom Automatique** : Récupération depuis LocalStorage pour les chauffeurs  

📄 Voir [AUDIT_REPORT.md](AUDIT_REPORT.md) pour le rapport complet.

---

## 📋 Prérequis

| Composant | Version | Installation |
|-----------|---------|--------------|
| **Python** | 3.11+ | [python.org](https://python.org) |
| **Node.js** | 18+ | [nodejs.org](https://nodejs.org) |
| **MySQL** | 8.0+ | [mysql.com](https://mysql.com) ou XAMPP |
| **Ollama** | Latest | [ollama.ai](https://ollama.ai) |

---

## ⚙️ Configuration

### 1. Créer le fichier `.env`

```env
# Gemini API (OCR uniquement)
GEMINI_API_KEY=your_gemini_api_key_here

# Base de données MySQL
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=
DB_NAME=smart_warehouse
DB_AUTO_INIT=1

# Ollama LLM (local)
OLLAMA_HOST=http://localhost:11434
LLM_CHAT_MODEL=llama3
LLM_AGENT_MODEL=llama3
LLM_TEMPERATURE=0.2

# RAG
RAG_DATA_DIR=./data
RAG_REBUILD=false

# Frontend
NEXT_PUBLIC_API_BASE=http://localhost:8000
```

---

## 📦 Installation Backend (Python)

```powershell
# 1. Créer environnement virtuel
python -m venv .venv

# 2. Activer (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# 3. Installer dépendances
pip install -r requirements.txt

# 4. Initialiser la base de données
python -c "from src.database import init_db; init_db()"

# 5. Charger les connaissances RAG
python src/rag_engine.py
```

---

## 📦 Installation Frontend (Next.js)

```bash
# 1. Aller dans le dossier frontend
cd frontend

# 2. Installer les dépendances
npm install

# 3. (Optionnel) Build pour production
npm run build
```

---

## 🤖 Configuration Ollama

```bash
# 1. Démarrer le serveur Ollama
ollama serve

# 2. Télécharger le modèle Llama3
ollama pull llama3

# 3. Tester le modèle
ollama run llama3 "Bonjour, comment vas-tu ?"
```

**Note** : Ollama doit tourner en arrière-plan sur `http://localhost:11434`.

---

## ▶️ Lancement de l'Application

### Méthode 1 : Démarrage Standard

**Terminal 1 - Backend (FastAPI)**
```powershell
.\.venv\Scripts\Activate.ps1
python main.py
# Serveur démarré sur http://127.0.0.1:8000
```

**Terminal 2 - Frontend (Next.js)**
```bash
cd frontend
npm run dev
# Application disponible sur http://localhost:3000
```

### Méthode 2 : Production

**Backend**
```powershell
.\.venv\Scripts\Activate.ps1
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

**Frontend**
```bash
cd frontend
npm run build
npm start
```

---

## 🧪 Tests de Validation

### Test 1 : API Health Check
```bash
curl http://localhost:8000/health
```

**Réponse attendue :**
```json
{
  "status": "online",
  "vision_loaded": true,
  "db_reachable": true,
  "rag_count": 127,
  "ollama": {
    "reachable": true,
    "available_models": ["llama3:latest"]
  }
}
```

### Test 2 : Chatbot
```bash
curl -X POST http://localhost:8000/chatbot-order \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Je veux 10 cartons pour demain",
    "session_id": "test-123",
    "user_name": "Jean Dupont"
  }'
```

### Test 3 : Détection de Plaque
```bash
curl -X POST http://localhost:8000/process-entrance \
  -F "file=@test_image.jpg"
```

---

## 📁 Structure du Projet

```
smartWareHouse-main/
├── main.py                    # Point d'entrée FastAPI
├── requirements.txt           # Dépendances Python
├── smartALPR_best.pt         # Modèle YOLO
├── .env                       # Configuration (à créer)
│
├── src/
│   ├── agent.py              # Agent décisionnel LLM+RAG
│   ├── database.py           # Couche accès MySQL
│   ├── llm_client.py         # Client Ollama
│   ├── rag_engine.py         # Moteur RAG (ChromaDB)
│   ├── vision.py             # Pipeline OCR (YOLO + Gemini)
│   ├── chat_history.py       # Historique conversations
│   └── enhanced_chatbot.py   # ✨ NOUVEAU : Logique avancée
│
├── data/                     # Base de connaissances RAG
│   ├── clients/
│   ├── gates/
│   ├── orders/
│   ├── policies/
│   └── procedures/
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx      # ✨ Dashboard principal (refait)
│   │   │   ├── globals.css   # ✨ Styles + animations
│   │   │   ├── login/
│   │   │   └── register/
│   │   └── lib/
│   │       ├── api.ts
│   │       └── auth.ts
│   ├── package.json
│   └── next.config.ts
│
├── AUDIT_REPORT.md           # ✨ Rapport d'audit complet
├── INTEGRATION_GUIDE.md      # ✨ Guide d'intégration enhanced_chatbot
└── README.md                 # Ce fichier
```

---

## 🎓 Utilisation

### 1. **Connexion**
- Accédez à `http://localhost:3000/login`
- Créez un compte ou utilisez un compte de test
- Rôles : `client` (commandes) ou `gérant` (admin produits)

### 2. **Dashboard Principal**

#### **Colonne Gauche : Sessions**
- Liste de sessions de chat (fake data pour l'instant)
- Stats rapides (entrées du jour, système online)

#### **Colonne Milieu : Chatbot**
- Interface conversationnelle intelligente
- Exemples de commandes :
  ```
  "Je veux 10 cartons pour demain"
  "Quel est le stock de claviers ?"
  "Créer client Société X puis camion 123 تونس 456"
  "Historique de mes commandes"
  ```

#### **Colonne Droite : Caméra + Agent**
- Upload d'image de plaque
- Détection automatique (YOLO + Gemini OCR)
- Décision intelligente (Gate + Action)

### 3. **Historique des Entrées**
- Cliquez sur "Historique" dans la navbar
- Voir les 50 dernières détections
- Statut coloré : ✅ Succès / ❌ Erreur / ⚠ Alerte

---

## 🐛 Dépannage

### Problème : `Ollama not reachable`
**Solution :**
```bash
ollama serve
# Vérifier : http://localhost:11434
```

### Problème : `MySQL connection refused`
**Solution :**
- Démarrer XAMPP ou MySQL Workbench
- Vérifier les credentials dans `.env`

### Problème : `GEMINI_API_KEY not found`
**Solution :**
- Obtenir une clé sur [aistudio.google.com](https://aistudio.google.com)
- Ajouter dans `.env`

### Problème : Frontend ne charge pas
**Solution :**
```bash
cd frontend
rm -rf node_modules
npm install
npm run dev
```

---

## 📚 Documentation

- **API Backend** : http://localhost:8000/docs (Swagger auto-généré)
- **Rapport Audit** : [AUDIT_REPORT.md](AUDIT_REPORT.md)
- **Guide Intégration** : [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md)

---

## 🤝 Contribution

Pour contribuer :
1. Fork le projet
2. Créer une branche (`git checkout -b feature/amazing-feature`)
3. Commit (`git commit -m 'Add amazing feature'`)
4. Push (`git push origin feature/amazing-feature`)
5. Ouvrir une Pull Request

---

## 📝 Licence

Propriétaire - © 2025 SmartWarehouse AI

---

## 👥 Équipe

- **Développement** : Équipe ING-3 IIT 2025-2026
- **Audit & Refonte** : GitHub Copilot (Claude Sonnet 4.5)

---

## 🎯 Roadmap

- [x] ✅ Détection plaques YOLO + OCR
- [x] ✅ Agent décisionnel LLM + RAG
- [x] ✅ Chatbot contextualisé
- [x] ✅ UI/UX moderne v2.0
- [x] ✅ Historique des entrées
- [ ] 🔄 WebSocket caméra live
- [ ] 🔄 Dashboard analytics BI
- [ ] 🔄 Prédiction stock ML
- [ ] 🔄 API multilingue (FR/EN/AR)

---

**Bon développement ! 🚀**
python main.py
```

Frontend:
```
cd frontend
npm run dev
```

## Health check
```
GET http://127.0.0.1:8000/health
```

## RAG data
Documents live under `data/`. To rebuild the vector store:
```
python src/rag_engine.py
```

## Notes
- Chatbot and agent do NOT call any external LLM API.
- OCR in `src/vision.py` still uses Gemini.
