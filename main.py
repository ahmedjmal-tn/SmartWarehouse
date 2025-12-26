import datetime
import json
import os
import re
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ValidationError

from src.agent import WarehouseAgent
from src.chat_history import add_message, get_recent_messages, init_chat_db
from src.llm_client import OllamaClient
from src.vision import VisionPipeline

load_dotenv()

app = FastAPI(title="SmartWarehouse AI API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_PATH = "smartALPR_best.pt"
LLM_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
LLM_CHAT_MODEL = os.getenv("LLM_CHAT_MODEL", "llama3")
LLM_AGENT_MODEL = os.getenv("LLM_AGENT_MODEL", "llama3")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.2"))

if not API_KEY:
    print("Warning: GEMINI_API_KEY not found in .env (OCR may fail)")

vision = VisionPipeline(MODEL_PATH, API_KEY)
agent = WarehouseAgent()
llm_client = OllamaClient(
    host=LLM_HOST,
    default_model=LLM_CHAT_MODEL,
    temperature=LLM_TEMPERATURE,
)
init_chat_db()
try:
    from src.database import ensure_order_columns, ensure_product_columns

    ensure_order_columns()
    ensure_product_columns()
except Exception as exc:
    print(f"Warning: unable to ensure order schema: {exc}")


class ChatbotInput(BaseModel):
    message: str
    session_id: Optional[str] = "default"


class ChatbotLLMDetails(BaseModel):
    client: Optional[str] = None
    product: Optional[str] = None
    quantity: Optional[int] = None
    new_client_name: Optional[str] = None
    order_date: Optional[str] = None


class ChatbotLLMOutput(BaseModel):
    response: str
    intent: Literal["order", "register", "chat"]
    details: ChatbotLLMDetails


def _extract_json(text: str) -> str:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    return match.group(0) if match else ""


def _repair_json(bad_text: str, schema_hint: str) -> str:
    prompt = (
        "Fix the JSON to match the schema. Return ONLY JSON.\n"
        f"Schema: {schema_hint}\n"
        f"Bad output: {bad_text}"
    )
    response = llm_client.chat(
        messages=[{"role": "user", "content": prompt}],
        model=LLM_CHAT_MODEL,
    )
    return response.get("message", {}).get("content", "")


def _fallback_response() -> ChatbotLLMOutput:
    return ChatbotLLMOutput(
        response=(
            "Je n'ai pas assez d'informations pour agir. "
            "Pouvez-vous preciser votre demande?"
        ),
        intent="chat",
        details=ChatbotLLMDetails(),
    )


def _normalize_value(value: Optional[str], allowed: list) -> Optional[str]:
    if not value:
        return None
    lookup = {v.lower(): v for v in allowed}
    return lookup.get(value.lower())


def _find_match_in_message(message: str, values: list) -> Optional[str]:
    lowered = message.lower()
    for value in values:
        if value.lower() in lowered:
            return value
    return None


def _handle_abusive_message(message: str) -> Optional[str]:
    lowered = message.lower()
    abusive_keywords = ["slut", "pute", "idiot", "stupid", "con", "merde", "shit"]
    if any(word in lowered for word in abusive_keywords):
        return (
            "Je suis la pour aider. Restons respectueux. "
            "Comment puis-je vous aider?"
        )
    return None


def _handle_greeting_message(message: str) -> Optional[str]:
    lowered = message.lower().strip()
    greetings = ["bonjour", "salut", "hello", "hi", "hey", "slt", "bonsoir"]
    thanks = ["merci", "thanks", "thx"]
    domain_keywords = [
        "commande",
        "order",
        "produit",
        "product",
        "stock",
        "livraison",
        "camion",
        "gate",
        "quai",
        "entrepot",
        "client",
        "plaque",
    ]
    if any(word in lowered for word in domain_keywords):
        return None
    if any(word in lowered for word in thanks):
        return "Avec plaisir. Avez-vous une autre demande?"
    if any(word in lowered for word in greetings):
        return "Bonjour. Comment puis-je vous aider?"
    return None


def _handle_product_list_query(message: str, products: list) -> Optional[str]:
    lowered = message.lower()
    list_keywords = ["liste", "list", "catalogue", "inventory", "inventaire"]
    product_keywords = ["produit", "produits", "product", "products", "article", "articles"]
    stock_keywords = ["stock", "disponible", "dispo"]
    wants_list = any(k in lowered for k in list_keywords)
    mentions_product = any(k in lowered for k in product_keywords)
    mentions_stock = any(k in lowered for k in stock_keywords)
    if not (wants_list or (mentions_product and mentions_stock)):
        return None
    if not products:
        return "Aucun produit disponible dans la base."
    max_items = 10
    lines = []
    for product in products[:max_items]:
        lines.append(f"- {product['name']}: {product['stock']} unites")
    remaining = len(products) - max_items
    suffix = f"\n(+{remaining} autres)" if remaining > 0 else ""
    return "Produits disponibles:\n" + "\n".join(lines) + suffix


def _handle_threshold_query(message: str, products: list) -> Optional[str]:
    lowered = message.lower()
    trigger_keywords = [
        "seuil",
        "stock bas",
        "stock faible",
        "stock critique",
        "reappro",
        "reapprovisionnement",
        "approvisionnement",
        "achat",
        "restock",
        "low stock",
        "presque",
        "proche",
    ]
    if not any(k in lowered for k in trigger_keywords):
        return None

    near_keywords = ["presque", "proche", "pres du seuil", "near", "almost"]
    below_keywords = ["sous", "depasse", "critique", "bas", "faible", "reappro", "achat", "restock"]
    want_near = any(k in lowered for k in near_keywords)
    want_below = any(k in lowered for k in below_keywords)
    if not want_near and not want_below:
        want_near = True
        want_below = True

    near_items = []
    below_items = []
    buffer_limit = 20
    for product in products:
        stock = product.get("stock")
        threshold = product.get("threshold")
        if threshold is None:
            threshold = 20
        if stock is None:
            continue
        if stock < threshold:
            below_items.append((product["name"], stock, threshold))
        elif stock <= threshold + buffer_limit:
            near_items.append((product["name"], stock, threshold))

    lines = []
    if want_near:
        if near_items:
            lines.append("Produits proches du seuil (+/-20):")
            for name, stock, threshold in near_items:
                lines.append(f"- {name}: {stock} (seuil {threshold})")
        else:
            lines.append("Aucun produit proche du seuil.")

    if want_below:
        if below_items:
            lines.append("Produits sous seuil (reapprovisionnement):")
            for name, stock, threshold in below_items:
                lines.append(f"- {name}: {stock} (seuil {threshold})")
            lines.append("Action recommandee: demander achat et ajouter du stock.")
        else:
            lines.append("Aucun produit sous seuil.")

    return "\n".join(lines).strip() if lines else None


def _handle_stock_query(message: str, products: list) -> Optional[str]:
    lowered = message.lower()
    stock_keywords = ["stock", "quantite", "disponible", "dispo"]
    if not any(k in lowered for k in stock_keywords):
        return None
    product_names = [p["name"] for p in products]
    matched = _find_match_in_message(message, product_names)
    if not matched:
        return "Quel produit voulez-vous verifier ?"
    for product in products:
        if product["name"] == matched:
            return f"Stock actuel pour {matched}: {product['stock']} unites."
    return "Produit n'existe pas."


def _extract_date_from_message(message: str) -> Optional[str]:
    patterns = [
        r"\b(\d{4})[/-](\d{1,2})[/-](\d{1,2})\b",
        r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, message)
        if not match:
            continue
        parts = [int(part) for part in match.groups()]
        if pattern.startswith(r"\b(\d{4})"):
            year, month, day = parts
        else:
            day, month, year = parts
        try:
            return datetime.date(year, month, day).isoformat()
        except ValueError:
            continue
    return None


def _handle_process_query(message: str, rag_engine) -> Optional[str]:
    lowered = message.lower()
    if not any(word in lowered for word in ["comment", "etape", "procedure", "process"]):
        return None

    if "commande" in lowered or "commander" in lowered:
        query = "procedure passer une commande client produit quantite"
    elif "camion" in lowered or "enregistrer" in lowered or "inscrire" in lowered:
        query = "procedure enregistrement camion port n5 securite"
    elif "livraison" in lowered:
        query = "procedure livraison entree depot"
    else:
        query = "procedure generale entrepot"

    results = rag_engine.query_with_sources(query, n_results=3)
    if not results:
        return None

    steps = []
    seen = set()
    for item in results:
        text = item.get("text", "").strip()
        if not text:
            continue
        extracted = _extract_steps_from_text(text)
        if not extracted:
            for line in text.splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    extracted = [line]
                    break
        for step in extracted:
            key = step.lower()
            if key not in seen:
                steps.append(step)
                seen.add(key)
        if len(steps) >= 6:
            break
    if not steps:
        return None

    formatted = "\n".join(f"- {step}" for step in steps[:5])
    return "Etapes recommandees:\n" + formatted


def _extract_steps_from_text(text: str) -> list[str]:
    steps = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(("-", "*")):
            line = line[1:].strip()
        else:
            match = re.match(r"^\d+[\).\s]+(.+)", line)
            if match:
                line = match.group(1).strip()
            else:
                continue
        if line:
            steps.append(line)
    return steps


def _extract_time_from_message(message: str) -> Optional[tuple[int, int]]:
    lowered = message.lower().strip()
    if "minuit" in lowered or "midnight" in lowered:
        return 0, 0

    # Patterns like 18:30, 18h30, 18h
    match = re.search(r"\b([01]?\d|2[0-3])\s*(?:[:h])\s*([0-5]\d)\b", lowered)
    if match:
        return int(match.group(1)), int(match.group(2))

    match = re.search(r"\b([01]?\d|2[0-3])\s*h\b", lowered)
    if match:
        return int(match.group(1)), 0

    # Very common shorthand: "a 00" / "00"
    if re.search(r"\b00\b", lowered):
        return 0, 0

    return None


def _is_within_time_window(
    hour: int,
    minute: int,
    start_hour: int,
    start_minute: int,
    end_hour: int,
    end_minute: int,
) -> bool:
    value = hour * 60 + minute
    start = start_hour * 60 + start_minute
    end = end_hour * 60 + end_minute
    return start <= value <= end


def _format_sources_brief(items: list[dict]) -> str:
    seen = set()
    parts: list[str] = []
    for item in items:
        meta = (item or {}).get("metadata", {})
        source = meta.get("source")
        category = meta.get("category")
        if not source and not category:
            continue
        key = (source, category)
        if key in seen:
            continue
        seen.add(key)
        if source and category:
            parts.append(f"{source} ({category})")
        elif source:
            parts.append(str(source))
        else:
            parts.append(str(category))
    return ", ".join(parts)


def _handle_operating_hours_query(message: str, rag_engine) -> Optional[str]:
    lowered = message.lower()
    keywords = [
        "horaire",
        "horaires",
        "heure",
        "heures",
        "ouvert",
        "ouverte",
        "ouverture",
        "ferme",
        "fermee",
        "fermeture",
        "open",
        "close",
        "midnight",
        "minuit",
        "00",
    ]
    if not any(k in lowered for k in keywords):
        return None

    # Pull the canonical policy snippet from RAG when available.
    policy_hits = []
    try:
        policy_hits = rag_engine.query_with_sources(
            "Operating Hours check-in 08:00 to 18:00 outside hours require MANUAL_CHECK",
            n_results=2,
        )
    except Exception:
        policy_hits = []

    extracted_time = _extract_time_from_message(message)
    sources = _format_sources_brief(policy_hits)
    source_suffix = f"\nSources: {sources}" if sources else ""

    # Default policy: 08:00–18:00, outside -> manual check.
    if extracted_time is None:
        return (
            "Horaires de check-in: 08:00–18:00. En dehors de ces horaires, "
            "l'acces necessite une verification manuelle (MANUAL_CHECK)." + source_suffix
        )

    hour, minute = extracted_time
    within = _is_within_time_window(hour, minute, 8, 0, 18, 0)
    time_label = f"{hour:02d}:{minute:02d}"
    if within:
        return (
            f"Oui, le check-in est normalement possible a {time_label} (08:00–18:00). "
            "Si un fait manque, on passe en MANUAL_CHECK." + source_suffix
        )
    return (
        f"Non, a {time_label} nous sommes hors horaires (08:00–18:00). "
        "Procedure: HOLD / MANUAL_CHECK." + source_suffix
    )


def _answer_chat_with_rag(message: str, rag_engine, llm: OllamaClient) -> Optional[str]:
    try:
        hits = rag_engine.query_with_sources(message, n_results=4)
    except Exception:
        hits = []

    if not hits:
        return None

    sources = _format_sources_brief(hits)
    snippets = []
    for item in hits:
        text = (item.get("text") or "").strip()
        if text:
            snippets.append(text)
    context = "\n\n".join(snippets[:4])

    prompt = (
        "Tu es l'assistant SmartWarehouse. Reponds en FRANCAIS.\n"
        "Regles STRICTES:\n"
        "- Base ta reponse UNIQUEMENT sur les SOURCES ci-dessous.\n"
        "- Si l'information n'est pas dans les SOURCES, dis-le clairement et propose une verification manuelle.\n"
        "- Ne jamais inventer des chiffres ou des horaires.\n"
        "- Reponse courte (max 4 phrases), orientee action.\n\n"
        f"QUESTION: {message}\n\n"
        f"SOURCES (extraits):\n{context}\n"
    )

    try:
        resp = llm.chat(messages=[{"role": "user", "content": prompt}], model=LLM_CHAT_MODEL)
        text = (resp.get("message", {}) or {}).get("content", "").strip()
    except Exception:
        return None

    if not text:
        return None

    if sources:
        return text + f"\nSources: {sources}"
    return text


def _handle_order_query(message: str, clients: list, get_order_by_id, list_orders_by_client) -> Optional[str]:
    lowered = message.lower()
    if not any(k in lowered for k in ["commande", "order"]):
        return None
    create_keywords = ["passer", "creer", "nouvelle", "nouveau", "commander", "ajouter"]
    status_keywords = [
        "statut",
        "etat",
        "status",
        "suivi",
        "suivre",
        "numero",
        "num",
        "id",
        "ou est",
        "ou en est",
        "livraison",
        "livre",
        "recu",
        "en cours",
        "terminee",
        "attente",
    ]
    has_status_hint = any(k in lowered for k in status_keywords)
    order_id_match = re.search(r"(?:commande|order)\s*#?\s*\d+", lowered)
    if order_id_match:
        has_status_hint = True
    if any(k in lowered for k in create_keywords) and not has_status_hint:
        return None
    if not has_status_hint:
        return None
    digits = re.findall(r"\d+", message)
    if digits:
        order = get_order_by_id(int(digits[0]))
        if not order:
            return "Aucune commande trouvee pour cet identifiant."
        return (
            f"Commande #{order['idCommande']} pour {order['client_nom']} : "
            f"{order['produit_nom']} (statut: {order['commande_statut']})."
        )
    client = _find_match_in_message(message, clients)
    if client:
        orders = list_orders_by_client(client, limit=3)
        if not orders:
            return f"Aucune commande trouvee pour {client}."
        lines = []
        for order in orders:
            if not order.get("idCommande"):
                continue
            lines.append(
                f"#{order['idCommande']} - {order['produit_nom']} (statut: {order['commande_statut']})"
            )
        if not lines:
            return f"Aucune commande trouvee pour {client}."
        return "Dernieres commandes pour {}: {}".format(client, "; ".join(lines))
    return "Precisez un numero de commande ou un client."


@app.post("/process-entrance")
async def process_entrance(file: UploadFile = File(...)):
    """
    End-to-end flow: Image -> OCR -> RAG Reasoning -> Decision
    """
    try:
        image_bytes = await file.read()
        plate_number = vision.extract_plate_number(image_bytes)

        if not plate_number:
            return {
                "status": "error",
                "message": "No license plate detected in the image.",
                "decision": "HOLD",
                "analysis": "Vehicle arrived but plate recognition failed. Manual check required.",
            }

        current_time = datetime.datetime.now().strftime("%I:%M %p")
        agent_output = agent.reason({"plate": plate_number, "time": current_time})

        from src.database import (
            get_active_order_by_client_id,
            get_truck_by_plate,
            list_orders_by_client_id,
            update_order_status,
        )

        truck = get_truck_by_plate(plate_number)
        active_order = None
        recent_orders = []
        if truck and truck.get("idClient"):
            active_order = get_active_order_by_client_id(truck["idClient"])
            recent_orders = list_orders_by_client_id(truck["idClient"], limit=3)
            if active_order and active_order.get("idCommande"):
                update_order_status(active_order["idCommande"], "en cours")

        facts = {"truck": truck, "active_order": active_order, "recent_orders": recent_orders}

        return {
            "status": "success",
            "plate": plate_number,
            "analysis": agent_output.get("justification", ""),
            "decision": agent_output.get("decision"),
            "sources": agent_output.get("sources", []),
            "timestamp": current_time,
            "factual_data": facts,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chatbot-order")
async def chatbot_order(data: ChatbotInput):
    try:
        user_message = data.message
        session_id = data.session_id or "default"

        from src.database import (
            create_new_client,
            create_new_order,
            get_order_by_id,
            list_clients,
            list_orders_by_client,
            list_products,
        )

        available_clients = list_clients()
        available_products = list_products()
        product_names = [p["name"] for p in available_products]

        abuse_reply = _handle_abusive_message(user_message)
        if abuse_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", abuse_reply)
            return {"status": "chat", "message": abuse_reply}

        list_reply = _handle_product_list_query(user_message, available_products)
        if list_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", list_reply)
            return {"status": "chat", "message": list_reply}

        threshold_reply = _handle_threshold_query(user_message, available_products)
        if threshold_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", threshold_reply)
            return {"status": "chat", "message": threshold_reply}

        stock_reply = _handle_stock_query(user_message, available_products)
        if stock_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", stock_reply)
            return {"status": "chat", "message": stock_reply}

        process_reply = _handle_process_query(user_message, agent.rag)
        if process_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", process_reply)
            return {"status": "chat", "message": process_reply}

        order_reply = _handle_order_query(
            user_message, available_clients, get_order_by_id, list_orders_by_client
        )
        if order_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", order_reply)
            return {"status": "chat", "message": order_reply}

        hours_reply = _handle_operating_hours_query(user_message, agent.rag)
        if hours_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", hours_reply)
            return {"status": "chat", "message": hours_reply}

        greeting_reply = _handle_greeting_message(user_message)
        if greeting_reply:
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", greeting_reply)
            return {"status": "chat", "message": greeting_reply}

        context_summary = (
            "Available Clients: " + ", ".join(available_clients) + "\n"
            "Available Products: " + ", ".join(product_names)
        )

        history_rows = get_recent_messages(session_id, limit=6)
        history_text = "\n".join([f"{role}: {text}" for role, text in history_rows])

        receptionist_prompt = (
            "You are the SmartWarehouse Assistant.\n"
            "Return ONLY a JSON object and nothing else.\n"
            "Do not invent numbers. Use quantities only if present in the user message.\n"
            "Use order_date ONLY if the user provided a date (format YYYY-MM-DD).\n"
            "Role policy:\n"
            "- If the user is a driver, keep answers limited to simple ops (pickup, order, status).\n"
            "- If the user is a manager, you can suggest priorities or inspections.\n"
            "- If role is unclear and needed, ask a short clarification.\n"
            "Response style:\n"
            "- French, concise (1-2 sentences).\n"
            "- If an action is needed, you MAY include a JSON block inside response.\n"
            "- If info is missing, ask the user to clarify.\n"
            f"Context:\n{context_summary}\n\n"
            f"Recent History:\n{history_text}\n\n"
            f"User Message: \"{user_message}\"\n\n"
            "Output format:\n"
            "{\n"
            "  \"response\": \"Your reply\",\n"
            "  \"intent\": \"order\" | \"register\" | \"chat\",\n"
            "  \"details\": {\"client\": \"name\", \"product\": \"name\", "
            "\"quantity\": int, \"new_client_name\": \"name\", "
            "\"order_date\": \"YYYY-MM-DD\"}\n"
            "}\n"
        )

        response = llm_client.chat(
            messages=[{"role": "user", "content": receptionist_prompt}],
            model=LLM_CHAT_MODEL,
        )
        res_text = response.get("message", {}).get("content", "")

        schema_hint = (
            "{\"response\": str, \"intent\": \"order|register|chat\", "
            "\"details\": {\"client\": str|null, \"product\": str|null, "
            "\"quantity\": int|null, \"new_client_name\": str|null, "
            "\"order_date\": str|null}}"
        )

        decision: Optional[ChatbotLLMOutput] = None
        attempt_text = res_text
        for _ in range(2):
            raw_json = _extract_json(attempt_text)
            if raw_json:
                try:
                    parsed = json.loads(raw_json)
                    decision = ChatbotLLMOutput.model_validate(parsed)
                    break
                except (json.JSONDecodeError, ValidationError):
                    pass
            attempt_text = _repair_json(attempt_text, schema_hint)

        if not decision:
            decision = _fallback_response()

        details = decision.details
        raw_product = details.product
        details.client = _normalize_value(details.client, available_clients)
        details.product = _normalize_value(details.product, product_names)
        if not details.client:
            details.client = _find_match_in_message(user_message, available_clients)
        if not details.product:
            details.product = _find_match_in_message(user_message, product_names)

        unknown_product = False
        if raw_product and raw_product.lower() in user_message.lower() and not details.product:
            unknown_product = True

        if details.quantity is not None and details.quantity <= 0:
            details.quantity = None

        digits_in_message = re.findall(r"\d+", user_message)
        if not digits_in_message:
            details.quantity = None
        elif details.quantity is not None and str(details.quantity) not in digits_in_message:
            details.quantity = None

        details.order_date = _extract_date_from_message(user_message)

        intent = decision.intent
        if intent == "register" and not details.new_client_name:
            decision.intent = "chat"
            decision.response = "Veuillez preciser: new_client_name."
            intent = "chat"

        if intent == "order":
            if unknown_product:
                decision.intent = "chat"
                decision.response = "Produit n'existe pas."
                intent = "chat"
            if intent == "order":
                missing = []
                if not details.client:
                    missing.append("client")
                if not details.product:
                    missing.append("product")
                if details.quantity is None:
                    missing.append("quantity")
                if not details.order_date:
                    missing.append("date")
                if missing:
                    decision.intent = "chat"
                    decision.response = "Veuillez preciser: " + ", ".join(missing) + "."
                    intent = "chat"

        if intent == "register" and details.new_client_name:
            res = create_new_client(details.new_client_name)
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", decision.response)
            if res:
                return {"status": "success", "message": f"{decision.response} (Compte cree)"}

        if intent == "order":
            order_result = create_new_order(
                details.client,
                details.product,
                details.quantity,
                details.order_date,
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", decision.response)
            order_id = None
            if isinstance(order_result, dict):
                order_id = order_result.get("order_id")
            if order_id:
                return {
                    "status": "success",
                    "message": f"{decision.response} (Commande #{order_id} active)",
                }
            if isinstance(order_result, dict):
                error = order_result.get("error")
                if error == "insufficient_stock":
                    available = order_result.get("available_stock", 0)
                    return {
                        "status": "warning",
                        "message": f"Stock insuffisant. Il reste {available} unites.",
                    }
                if error == "invalid_date":
                    return {
                        "status": "warning",
                        "message": "Date invalide. Utilisez le format YYYY-MM-DD.",
                    }
                if error == "invalid_quantity":
                    return {
                        "status": "warning",
                        "message": "Quantite invalide. Merci de preciser un nombre positif.",
                    }
                if error == "product_not_found":
                    return {"status": "warning", "message": "Produit n'existe pas."}
                if error == "client_not_found":
                    return {"status": "warning", "message": "Client introuvable."}
            return {
                "status": "warning",
                "message": f"{decision.response} (Erreur: Client ou Produit non trouve)",
            }

        # For general chat, prefer a RAG-grounded answer to avoid hallucinations.
        if intent == "chat":
            rag_answer = _answer_chat_with_rag(user_message, agent.rag, llm_client)
            if rag_answer:
                decision.response = rag_answer

        add_message(session_id, "user", user_message)
        add_message(session_id, "assistant", decision.response)
        return {"status": "chat", "message": decision.response}

    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/health")
def health():
    vision_loaded = hasattr(vision, "yolo_model")
    db_ok = False
    rag_count = 0
    ollama_ok, ollama_models = llm_client.ping()

    try:
        from src.database import get_db_connection

        conn = get_db_connection()
        conn.ping(reconnect=False, attempts=1, delay=0)
        conn.close()
        db_ok = True
    except Exception:
        db_ok = False

    try:
        rag_count = agent.rag.collection_count()
    except Exception:
        rag_count = 0

    return {
        "status": "online",
        "vision_loaded": vision_loaded,
        "db_reachable": db_ok,
        "rag_count": rag_count,
        "ollama": {
            "reachable": ollama_ok,
            "host": LLM_HOST,
            "chat_model": LLM_CHAT_MODEL,
            "agent_model": LLM_AGENT_MODEL,
            "available_models": ollama_models,
        },
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
