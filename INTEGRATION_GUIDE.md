# 🔧 Guide d'Intégration - Enhanced Chatbot

## Objectif
Intégrer le nouveau module `src/enhanced_chatbot.py` dans `main.py` pour activer les fonctionnalités avancées.

---

## 📋 Étapes d'Intégration

### 1. Importer le Module

Ajoutez au début de `main.py` (après les imports existants) :

```python
from src.enhanced_chatbot import (
    ConversationContext,
    ChainedScenarioHandler,
    IntelligentClarificationEngine,
    ContextAwareValidator,
    enhance_chatbot_response,
)
```

### 2. Créer un Context Manager Global

Ajoutez après la création de `llm_client` :

```python
# Global conversation contexts (in-memory for now, can be Redis later)
conversation_contexts: Dict[str, ConversationContext] = {}

def get_or_create_context(session_id: str) -> ConversationContext:
    if session_id not in conversation_contexts:
        conversation_contexts[session_id] = ConversationContext()
    return conversation_contexts[session_id]
```

### 3. Modifier le Endpoint /chatbot-order

Remplacez la section après `receptionist_prompt` par :

```python
# AVANT (ligne ~1250)
try:
    response = llm_client.chat(
        messages=[{"role": "user", "content": receptionist_prompt}],
        model=LLM_CHAT_MODEL,
    )
    raw_text = response.get("message", {}).get("content", "")
except Exception as exc:
    raise HTTPException(status_code=500, detail=f"LLM unavailable: {exc}")

raw_json = _extract_json(raw_text)
if not raw_json:
    raw_json = _repair_json(raw_text, "ChatbotLLMOutput schema")

try:
    decision = ChatbotLLMOutput.model_validate_json(raw_json)
except ValidationError as exc:
    decision = _fallback_response()

# APRÈS (NOUVEAU CODE)
try:
    response = llm_client.chat(
        messages=[{"role": "user", "content": receptionist_prompt}],
        model=LLM_CHAT_MODEL,
    )
    raw_text = response.get("message", {}).get("content", "")
except Exception as exc:
    raise HTTPException(status_code=500, detail=f"LLM unavailable: {exc}")

raw_json = _extract_json(raw_text)
if not raw_json:
    raw_json = _repair_json(raw_text, "ChatbotLLMOutput schema")

try:
    decision = ChatbotLLMOutput.model_validate_json(raw_json)
except ValidationError as exc:
    decision = _fallback_response()

# ✨ NOUVELLE LOGIQUE : Enhanced Validation
ctx = get_or_create_context(session_id)

# Detect chained intents
chained_handler = ChainedScenarioHandler()
chained_intents, chained_data = chained_handler.detect_chained_intent(user_message)

if chained_intents:
    # Store execution plan in context
    plan = chained_handler.create_execution_plan(chained_intents, chained_data)
    for step in plan:
        ctx.add_pending_action(step["intent"], step["data"])
    
    response_text = f"J'ai détecté {len(chained_intents)} actions à effectuer. Je vais les exécuter dans l'ordre."
    payload = _build_action_response(
        "success",
        response_text,
        action={"type": "CHAINED_SCENARIO", "plan": plan},
        suggestions=suggestions_hint,
        debug={"intent": "chained", "role": user_role},
    )
    add_message(session_id, "user", user_message)
    add_message(session_id, "assistant", payload["message"])
    return payload

# Validate and enhance response
enhanced = enhance_chatbot_response(
    llm_output=decision.model_dump(),
    available_products=product_names,
    available_clients=available_clients,
    user_name=user_name,
)

if enhanced.get("status") == "error":
    payload = _build_action_response(
        "warning",
        enhanced["message"],
        action={"type": "VALIDATION_ERROR"},
        debug={"intent": decision.intent, "role": user_role},
    )
    add_message(session_id, "user", user_message)
    add_message(session_id, "assistant", payload["message"])
    return payload

if enhanced.get("status") == "clarify":
    ctx.awaiting_clarification = True
    ctx.clarification_fields = enhanced.get("missing_fields", [])
    ctx.partial_data = enhanced.get("suggested_data", {})
    
    payload = _build_action_response(
        "clarify",
        enhanced["message"],
        action={"type": "CLARIFY", "missing_fields": enhanced["missing_fields"]},
        missing_fields=enhanced["missing_fields"],
        suggestions=enhanced.get("suggestions", suggestions_hint),
        debug={"intent": enhanced["intent"], "role": user_role},
    )
    add_message(session_id, "user", user_message)
    add_message(session_id, "assistant", payload["message"])
    return payload

# Continue avec la logique existante (intent == "order", "product_add", etc.)
```

### 4. Ajouter Gestion des Clarifications

Après la section de validation enhanced, ajoutez :

```python
# Check if we're in clarification mode
if ctx.awaiting_clarification:
    # Fill in the missing fields from the new message
    for field in ctx.clarification_fields:
        if field == "quantity":
            qty = _extract_quantity_from_message(user_message)
            if qty:
                ctx.partial_data["quantity"] = qty
        elif field == "order_date":
            date = _extract_date_from_message(user_message)
            if date:
                ctx.partial_data["order_date"] = date
        elif field in ["product", "client"]:
            # Try to match with available entities
            matched = _find_match_in_message(
                user_message, 
                product_names if field == "product" else available_clients
            )
            if matched:
                ctx.partial_data[field] = matched
    
    # Check if all fields are now filled
    missing = [f for f in ctx.clarification_fields if not ctx.partial_data.get(f)]
    if missing:
        clarifier = IntelligentClarificationEngine()
        msg = clarifier.generate_clarification_message(ctx.last_intent, missing, user_name)
        payload = _build_action_response(
            "clarify",
            msg,
            action={"type": "CLARIFY", "missing_fields": missing},
            missing_fields=missing,
            suggestions=suggestions_hint,
            debug={"intent": ctx.last_intent, "role": user_role},
        )
        add_message(session_id, "user", user_message)
        add_message(session_id, "assistant", payload["message"])
        return payload
    
    # All fields filled, execute the action
    ctx.awaiting_clarification = False
    details = ChatbotLLMDetails(**ctx.partial_data)
    decision = ChatbotLLMOutput(
        response="Informations complètes reçues.",
        intent=ctx.last_intent,
        details=details,
    )
    ctx.clear()
```

---

## 🧪 Tests de Validation

### Test 1 : Scénario Chaîné
```bash
curl -X POST http://localhost:8000/chatbot-order \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Créer client TestCorp puis ajouter camion 999 تونس 888",
    "session_id": "test-session",
    "user_role": "gerant"
  }'
```

**Résultat attendu :**
```json
{
  "message": "J'ai détecté 2 actions à effectuer. Je vais les exécuter dans l'ordre.",
  "action": {
    "type": "CHAINED_SCENARIO",
    "plan": [
      {"intent": "client_add", "data": {...}, "status": "pending"},
      {"intent": "truck_add", "data": {...}, "status": "pending"}
    ]
  }
}
```

### Test 2 : Validation Anti-Hallucination
```bash
curl -X POST http://localhost:8000/chatbot-order \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Je veux commander des Licornes magiques",
    "session_id": "test-session"
  }'
```

**Résultat attendu :**
```json
{
  "status": "warning",
  "message": "Le produit 'Licornes magiques' n'existe pas. Produits disponibles: Cartons A4, Claviers USB, Souris Optiques..."
}
```

### Test 3 : Clarification Intelligente
```bash
curl -X POST http://localhost:8000/chatbot-order \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Je veux des cartons",
    "session_id": "test-session",
    "user_name": "Jean Dupont"
  }'
```

**Résultat attendu :**
```json
{
  "status": "clarify",
  "message": "Il me manque la quantité et la date pour continuer.",
  "missing_fields": ["quantity", "order_date"],
  "suggestions": {
    "quantity": [],
    "order_date": []
  }
}
```

Puis :
```bash
curl -X POST http://localhost:8000/chatbot-order \
  -H "Content-Type: application/json" \
  -d '{
    "message": "10 pour demain",
    "session_id": "test-session"
  }'
```

**Résultat attendu :**
```json
{
  "status": "success",
  "message": "Commande créée. Référence #45.",
  "action": {
    "type": "ORDER_CREATE",
    "order_id": 45
  }
}
```

---

## 🚨 Points d'Attention

1. **Gestion Mémoire** : `conversation_contexts` est en mémoire. Pour production, migrer vers Redis.
2. **Timeout Context** : Ajouter une expiration (ex: 30 min) pour libérer les contexts inactifs.
3. **Concurrence** : Protéger l'accès à `conversation_contexts` avec un lock si multi-worker.

---

## 📚 Références

- **Code source** : `src/enhanced_chatbot.py`
- **Tests** : Voir section Tests de Validation ci-dessus
- **Documentation** : `AUDIT_REPORT.md`

---

**Temps d'intégration estimé** : 1-2 heures  
**Complexité** : Moyenne

Bon développement ! 🚀
