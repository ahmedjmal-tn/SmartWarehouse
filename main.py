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
    from src.database import (
        ensure_order_columns,
        ensure_product_columns,
        ensure_user_constraints,
        cleanup_user_columns,
        init_db,
    )

    if os.getenv("DB_AUTO_INIT", "1") == "1":
        init_db()
    ensure_order_columns()
    ensure_product_columns()
    ensure_user_constraints()
    if os.getenv("DB_CLEANUP_USER_COLUMNS", "0") == "1":
        cleanup_user_columns(drop_columns=True)
except Exception as exc:
    print(f"Warning: unable to ensure order schema: {exc}")


class ChatbotInput(BaseModel):
    message: str
    session_id: Optional[str] = "default"
    user_role: Optional[Literal["client", "gerant"]] = None
    user_name: Optional[str] = None
    user_email: Optional[str] = None


class RegisterInput(BaseModel):
    fullName: str
    company: str
    email: str
    password: str


class LoginInput(BaseModel):
    email: str
    password: str


class AuthUserOutput(BaseModel):
    id: int
    email: str
    fullName: str
    company: str
    role: Literal["client", "gerant"]
    sessionId: str


class UpdateProfileInput(BaseModel):
    userId: int
    fullName: str
    company: str


class ChatbotLLMDetails(BaseModel):
    client: Optional[str] = None
    product: Optional[str] = None
    quantity: Optional[int] = None
    new_client_name: Optional[str] = None
    order_date: Optional[str] = None
    price: Optional[float] = None
    threshold: Optional[int] = None
    client_address: Optional[str] = None
    client_phone: Optional[str] = None
    client_email: Optional[str] = None
    truck_plate: Optional[str] = None
    truck_type: Optional[str] = None
    truck_client: Optional[str] = None


class ChatbotLLMOutput(BaseModel):
    response: str
    intent: Literal[
        "order",
        "register",
        "chat",
        "product_add",
        "product_update",
        "product_delete",
        "client_add",
        "truck_add",
        "diagnostic_late_trucks",
        "order_history",
    ]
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


def _handle_greeting_message(message: str, user_name: Optional[str] = None) -> Optional[str]:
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
        name = (user_name or "").strip()
        if name:
            return f"Avec plaisir, {name}. Souhaitez-vous passer une commande, consulter le stock ou suivre une livraison?"
        return "Avec plaisir. Souhaitez-vous passer une commande, consulter le stock ou suivre une livraison?"
    if any(word in lowered for word in greetings):
        name = (user_name or "").strip()
        if name:
            return (
                f"Bonjour {name}. Je suis SmartWarehouse AI, votre assistant logistique. "
                "Je peux créer une commande, vérifier le stock, ou donner le statut d'une commande."
            )
        return (
            "Bonjour. Je suis SmartWarehouse AI, votre assistant logistique. "
            "Je peux créer une commande, vérifier le stock, ou donner le statut d'une commande."
        )
    return None


def _parse_user_id_from_session(session_id: str) -> Optional[int]:
    if not session_id:
        return None
    match = re.match(r"^user:(\d+)$", session_id.strip())
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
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
    lowered = message.lower()
    if "aujourd'hui" in lowered or "today" in lowered:
        return datetime.date.today().isoformat()
    if "demain" in lowered or "tomorrow" in lowered:
        return (datetime.date.today() + datetime.timedelta(days=1)).isoformat()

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


def _strip_date_patterns(message: str) -> str:
    return re.sub(r"\b\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b", " ", message)


def _extract_quantity_from_message(message: str) -> Optional[int]:
    cleaned = _strip_date_patterns(message)
    match = re.search(r"\b(\d+)\b", cleaned)
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            return None

    word_map = {
        "un": 1,
        "une": 1,
        "deux": 2,
        "trois": 3,
        "quatre": 4,
        "cinq": 5,
        "six": 6,
        "sept": 7,
        "huit": 8,
        "neuf": 9,
        "dix": 10,
    }
    lowered = message.lower()
    for word, value in word_map.items():
        if re.search(rf"\b{word}\b", lowered):
            return value
    return None


def _extract_price_from_message(message: str) -> Optional[float]:
    lowered = message.lower()
    match = re.search(r"(?:prix|price)\s*[:=]?\s*([0-9]+(?:[.,][0-9]+)?)", lowered)
    if not match:
        match = re.search(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:eur|euro|€|dt|dinar)", lowered)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return None


def _extract_threshold_from_message(message: str) -> Optional[int]:
    match = re.search(r"(?:seuil|threshold)\s*[:=]?\s*(\d+)", message.lower())
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _number_in_message(value: Optional[float], message: str) -> bool:
    if value is None:
        return False
    candidates = [item.replace(",", ".") for item in re.findall(r"\d+(?:[.,]\d+)?", message)]
    if isinstance(value, float) and not value.is_integer():
        value_str = f"{value:.2f}".rstrip("0").rstrip(".")
    else:
        value_str = str(int(value))
    return value_str in candidates


def _extract_plate_from_message(message: str) -> Optional[str]:
    upper = message.upper()
    match = re.search(r"(?:PLAQUE|PLATE)\s*[:#]?\s*([A-Z0-9\- ]{4,20})", upper)
    if match:
        candidate = match.group(1).strip()
        cleaned = re.sub(r"[^A-Z0-9]", "", candidate)
        if len(cleaned) >= 4 and re.search(r"\d", cleaned):
            return candidate
    match = re.search(r"\b[A-Z0-9]{2,4}[-\s]?[A-Z0-9]{2,5}[-\s]?[A-Z0-9]{1,4}\b", upper)
    if match:
        candidate = match.group(0).strip()
        cleaned = re.sub(r"[^A-Z0-9]", "", candidate)
        if len(cleaned) >= 4 and re.search(r"\d", cleaned):
            return candidate
    return None


def _format_action_message(text: str, action: Optional[dict]) -> str:
    if not action:
        return text
    return text.rstrip() + "\n" + json.dumps(action, ensure_ascii=True)


def _build_action_response(
    status: str,
    response: str,
    action: Optional[dict] = None,
    missing_fields: Optional[list[str]] = None,
    suggestions: Optional[dict] = None,
    debug: Optional[dict] = None,
) -> dict:
    payload = {"status": status, "message": _format_action_message(response, action)}
    if action is not None:
        payload["action"] = action
    if missing_fields:
        payload["missing_fields"] = missing_fields
    if suggestions:
        payload["suggestions"] = suggestions
    if debug:
        payload["debug"] = debug
    return payload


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
        plate_status = "unknown" if not truck else "known"
        assistant_message = None
        if not truck:
            assistant_message = "Plaque inconnue. Voulez-vous l'enregistrer ?"
        else:
            order_labels = []
            for order in recent_orders:
                if not order.get("idCommande"):
                    continue
                label = order.get("produit_nom") or "Produit"
                order_labels.append(f"{label} (#{order['idCommande']})")
            if order_labels:
                assistant_message = (
                    f"Bienvenue {truck.get('client_nom', 'client')}, vous pouvez retirer les "
                    f"produits suivants : {', '.join(order_labels)}."
                )
            else:
                assistant_message = (
                    f"Bienvenue {truck.get('client_nom', 'client')}. "
                    "Aucune commande active trouvee."
                )

        return {
            "status": "success",
            "plate": plate_number,
            "analysis": agent_output.get("justification", ""),
            "decision": agent_output.get("decision"),
            "sources": agent_output.get("sources", []),
            "timestamp": current_time,
            "factual_data": facts,
            "plate_status": plate_status,
            "assistant_message": assistant_message,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chatbot-order")
async def chatbot_order(data: ChatbotInput):
    try:
        user_message = data.message
        session_id = data.session_id or "default"
        user_role = data.user_role
        user_name = (data.user_name or "").strip() or None
        user_email = (data.user_email or "").strip() or None

        user_id = _parse_user_id_from_session(session_id)
        current_client = None

        from src.database import (
            create_new_client,
            create_new_order,
            create_new_order_by_client_id,
            create_client_profile,
            create_product,
            create_truck,
            delete_product,
            get_order_by_id,
            get_client_by_user_id,
            get_truck_by_plate,
            list_clients,
            list_orders_by_client,
            list_orders_by_client_id,
            list_late_trucks,
            list_products,
            update_product,
        )

        if user_id:
            try:
                current_client = get_client_by_user_id(user_id)
            except Exception:
                current_client = None

        if current_client:
            user_role = "client"
            # Prefer canonical name from DB.
            user_name = (current_client.get("nom") or user_name or "").strip() or None

        available_clients = list_clients()
        available_products = list_products()
        product_names = [p["name"] for p in available_products]
        suggestions_hint = {}
        if product_names:
            suggestions_hint["products"] = product_names[:5]
        if available_clients:
            suggestions_hint["clients"] = available_clients[:5]

        abuse_reply = _handle_abusive_message(user_message)
        if abuse_reply:
            payload = _build_action_response(
                "chat",
                abuse_reply,
                action={"type": "CHAT"},
                suggestions=suggestions_hint,
                debug={"intent": "chat", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        list_reply = _handle_product_list_query(user_message, available_products)
        if list_reply:
            payload = _build_action_response(
                "chat",
                list_reply,
                action={"type": "INFO_PRODUCTS"},
                suggestions=suggestions_hint,
                debug={"intent": "product_list", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        threshold_reply = _handle_threshold_query(user_message, available_products)
        if threshold_reply:
            payload = _build_action_response(
                "chat",
                threshold_reply,
                action={"type": "INFO_STOCK_THRESHOLD"},
                suggestions=suggestions_hint,
                debug={"intent": "stock_threshold", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        stock_reply = _handle_stock_query(user_message, available_products)
        if stock_reply:
            payload = _build_action_response(
                "chat",
                stock_reply,
                action={"type": "INFO_STOCK"},
                suggestions=suggestions_hint,
                debug={"intent": "stock_query", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        process_reply = _handle_process_query(user_message, agent.rag)
        if process_reply:
            payload = _build_action_response(
                "chat",
                process_reply,
                action={"type": "INFO_PROCESS"},
                suggestions=suggestions_hint,
                debug={"intent": "process", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        order_reply = _handle_order_query(
            user_message, available_clients, get_order_by_id, list_orders_by_client
        )
        if order_reply:
            payload = _build_action_response(
                "chat",
                order_reply,
                action={"type": "ORDER_STATUS"},
                suggestions=suggestions_hint,
                debug={"intent": "order_status", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        lowered = user_message.lower()
        if any(
            keyword in lowered
            for keyword in ["historique", "mes commandes", "dernieres commandes", "order history"]
        ):
            target_client = None
            orders = []
            if current_client and current_client.get("idClient"):
                target_client = current_client.get("nom")
                orders = list_orders_by_client_id(int(current_client["idClient"]), limit=5)
            else:
                target_client = _find_match_in_message(user_message, available_clients) or user_name
                if target_client:
                    orders = list_orders_by_client(target_client, limit=5)
            if not target_client:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser le client pour consulter l'historique.",
                    action={"type": "CLARIFY", "missing_fields": ["client"]},
                    missing_fields=["client"],
                    suggestions=suggestions_hint,
                    debug={"intent": "order_history", "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload
            if not orders:
                response_text = f"Aucune commande trouvee pour {target_client}."
            else:
                lines = []
                for order in orders:
                    if not order.get("idCommande"):
                        continue
                    lines.append(
                        f"#{order['idCommande']} - {order.get('produit_nom') or 'Produit'} "
                        f"(statut: {order.get('commande_statut') or 'n/a'})"
                    )
                response_text = "Historique pour {}: {}".format(target_client, "; ".join(lines))
            action_payload = {
                "type": "ORDER_HISTORY",
                "client": target_client,
                "orders": orders,
            }
            payload = _build_action_response(
                "success",
                response_text,
                action=action_payload,
                suggestions=suggestions_hint,
                debug={"intent": "order_history", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        hours_reply = _handle_operating_hours_query(user_message, agent.rag)
        if hours_reply:
            payload = _build_action_response(
                "chat",
                hours_reply,
                action={"type": "INFO_HOURS"},
                suggestions=suggestions_hint,
                debug={"intent": "hours", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        greeting_reply = _handle_greeting_message(user_message, user_name=user_name)
        if greeting_reply:
            payload = _build_action_response(
                "chat",
                greeting_reply,
                action={"type": "CHAT_GREETING"},
                suggestions=suggestions_hint,
                debug={"intent": "greeting", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if "camion" in lowered and "retard" in lowered:
            if user_role != "gerant":
                payload = _build_action_response(
                    "refuse",
                    "Action reservee au gerant.",
                    action={"type": "REFUSE", "intent": "diagnostic_late_trucks"},
                    debug={"intent": "diagnostic_late_trucks", "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            late_trucks = list_late_trucks(limit=5, days_overdue=0)
            if not late_trucks:
                response_text = "Aucun camion en retard detecte aujourd'hui."
            else:
                lines = []
                for item in late_trucks:
                    plate = item.get("plaque") or "inconnu"
                    client = item.get("client_nom") or "client"
                    order_id = item.get("idCommande") or "n/a"
                    status = item.get("commande_statut") or "n/a"
                    lines.append(f"- {plate} ({client}) commande #{order_id} [{status}]")
                response_text = "Camions en retard:\n" + "\n".join(lines)

            rag_hits = []
            try:
                rag_hits = agent.rag.query_with_sources(
                    "procedure camion en retard livraison depot", n_results=2
                )
            except Exception:
                rag_hits = []

            if rag_hits:
                snippet = rag_hits[0].get("text", "").strip()
                steps = _extract_steps_from_text(snippet)
                if steps:
                    response_text += "\nProcedure: " + "; ".join(steps[:3])
                sources = _format_sources_brief(rag_hits)
                if sources:
                    response_text += f"\nSources: {sources}"

            action_payload = {
                "type": "DIAGNOSTIC_LATE_TRUCKS",
                "items": late_trucks,
            }
            payload = _build_action_response(
                "success",
                response_text,
                action=action_payload,
                debug={"intent": "diagnostic_late_trucks", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        plate_hint = _extract_plate_from_message(user_message)
        if plate_hint:
            truck = get_truck_by_plate(plate_hint)
            if not truck:
                response_text = "Plaque inconnue. Voulez-vous l'enregistrer ?"
                action_payload = {"type": "PLATE_UNKNOWN", "plate": plate_hint}
                payload = _build_action_response(
                    "clarify",
                    response_text,
                    action=action_payload,
                    suggestions=suggestions_hint,
                    debug={"intent": "plate_lookup", "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            recent_orders = []
            if truck.get("idClient"):
                recent_orders = list_orders_by_client_id(int(truck["idClient"]), limit=3)
            order_labels = []
            for order in recent_orders:
                if not order.get("idCommande"):
                    continue
                label = order.get("produit_nom") or "Produit"
                order_labels.append(f"{label} (#{order['idCommande']})")
            if order_labels:
                response_text = (
                    f"Bienvenue {truck.get('client_nom', 'client')}, vous pouvez retirer les "
                    f"produits suivants : {', '.join(order_labels)}."
                )
            else:
                response_text = f"Bienvenue {truck.get('client_nom', 'client')}. Aucune commande active trouvee."
            action_payload = {
                "type": "PLATE_WELCOME",
                "plate": plate_hint,
                "client": truck.get("client_nom"),
                "orders": recent_orders,
            }
            payload = _build_action_response(
                "success",
                response_text,
                action=action_payload,
                debug={"intent": "plate_lookup", "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        context_summary = (
            "Available Clients: " + ", ".join(available_clients) + "\n"
            "Available Products: " + ", ".join(product_names)
        )

        if user_role or user_name or user_email:
            context_summary += "\nCurrent User: " + ", ".join(
                [
                    part
                    for part in [
                        f"role={user_role}" if user_role else None,
                        f"name={user_name}" if user_name else None,
                        f"email={user_email}" if user_email else None,
                    ]
                    if part
                ]
            )

        history_rows = get_recent_messages(session_id, limit=6)
        history_text = "\n".join([f"{role}: {text}" for role, text in history_rows])

        receptionist_prompt = (
            "You are the SmartWarehouse Assistant.\n"
            "Return ONLY a JSON object and nothing else.\n"
            "Do not invent numbers. If a field is not in the user message, set it to null.\n"
            "Use order_date ONLY if the user provided a date (format YYYY-MM-DD).\n"
            "Role policy:\n"
            "- If role=client: focus on order or chat intents.\n"
            "- If role=gerant: you may use all intents.\n"
            "- If role is missing and needed, set intent to chat and explain in response.\n"
            "Intent list:\n"
            "- order, order_history, client_add, product_add, product_update, product_delete, truck_add, diagnostic_late_trucks, chat.\n"
            "Response style: French, concise (1-2 sentences).\n"
            f"Context:\n{context_summary}\n\n"
            f"Recent History:\n{history_text}\n\n"
            f"User Message: \"{user_message}\"\n\n"
            "Output format:\n"
            "{\n"
            "  \"response\": \"Your reply\",\n"
            "  \"intent\": \"order\" | \"order_history\" | \"client_add\" | \"product_add\" | "
            "\"product_update\" | \"product_delete\" | \"truck_add\" | "
            "\"diagnostic_late_trucks\" | \"chat\",\n"
            "  \"details\": {\n"
            "    \"client\": \"name\",\n"
            "    \"product\": \"name\",\n"
            "    \"quantity\": int,\n"
            "    \"order_date\": \"YYYY-MM-DD\",\n"
            "    \"price\": float,\n"
            "    \"threshold\": int,\n"
            "    \"new_client_name\": \"name\",\n"
            "    \"client_address\": \"address\",\n"
            "    \"client_phone\": \"phone\",\n"
            "    \"client_email\": \"email\",\n"
            "    \"truck_plate\": \"plate\",\n"
            "    \"truck_type\": \"type\",\n"
            "    \"truck_client\": \"client\"\n"
            "  }\n"
            "}\n"
        )

        response = llm_client.chat(
            messages=[{"role": "user", "content": receptionist_prompt}],
            model=LLM_CHAT_MODEL,
        )
        res_text = response.get("message", {}).get("content", "")

        schema_hint = (
            "{\"response\": str, \"intent\": \"order|order_history|client_add|product_add|"
            "product_update|product_delete|truck_add|diagnostic_late_trucks|chat\", "
            "\"details\": {\"client\": str|null, \"product\": str|null, "
            "\"quantity\": int|null, \"order_date\": str|null, \"price\": float|null, "
            "\"threshold\": int|null, \"new_client_name\": str|null, "
            "\"client_address\": str|null, \"client_phone\": str|null, "
            "\"client_email\": str|null, \"truck_plate\": str|null, "
            "\"truck_type\": str|null, \"truck_client\": str|null}}"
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
        raw_client = details.client
        resolved_client = _normalize_value(details.client, available_clients)
        resolved_product = _normalize_value(details.product, product_names)
        details.client = resolved_client or raw_client
        details.product = resolved_product or raw_product

        # If the user is authenticated as a client, allow implicit client selection.
        if not details.client and current_client and current_client.get("nom"):
            details.client = current_client.get("nom")
        if not details.client and user_name and user_role != "gerant":
            details.client = user_name

        if not details.client:
            details.client = _find_match_in_message(user_message, available_clients)
        if not details.product and resolved_product:
            details.product = resolved_product
        if not details.product:
            details.product = _find_match_in_message(user_message, product_names)

        quantity_from_message = _extract_quantity_from_message(user_message)
        if quantity_from_message is not None:
            details.quantity = quantity_from_message
        if details.quantity is not None and details.quantity <= 0:
            details.quantity = None
        if details.quantity is not None and not _number_in_message(details.quantity, user_message):
            details.quantity = None

        if details.price is None:
            details.price = _extract_price_from_message(user_message)
        if details.price is not None and not _number_in_message(details.price, user_message):
            details.price = None

        if details.threshold is None:
            details.threshold = _extract_threshold_from_message(user_message)
        if details.threshold is not None and str(details.threshold) not in user_message:
            details.threshold = None

        extracted_date = _extract_date_from_message(user_message)
        if extracted_date:
            details.order_date = extracted_date
        elif details.order_date and details.order_date not in user_message:
            details.order_date = None

        if not details.truck_plate:
            details.truck_plate = _extract_plate_from_message(user_message)
        if not details.truck_client:
            details.truck_client = details.client or _find_match_in_message(
                user_message, available_clients
            )

        intent = decision.intent
        if intent == "register":
            intent = "client_add"

        manager_actions = {
            "product_add",
            "product_update",
            "product_delete",
            "client_add",
            "truck_add",
            "diagnostic_late_trucks",
        }
        if not user_role and intent in manager_actions:
            payload = _build_action_response(
                "clarify",
                "Quel est votre role (client/chauffeur ou gerant) ?",
                action={"type": "CLARIFY", "missing_fields": ["role"]},
                missing_fields=["role"],
                debug={"intent": intent, "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if user_role != "gerant" and intent in manager_actions:
            payload = _build_action_response(
                "refuse",
                "Desole, vous n'avez pas les droits pour cette action.",
                action={"type": "REFUSE", "intent": intent},
                debug={"intent": intent, "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        llm_hint = decision.response.strip() if decision.response else ""
        llm_suggestions = {"llm": llm_hint} if llm_hint else None

        if intent == "diagnostic_late_trucks":
            late_trucks = list_late_trucks(limit=5, days_overdue=0)
            if not late_trucks:
                response_text = "Aucun camion en retard detecte aujourd'hui."
            else:
                lines = []
                for item in late_trucks:
                    plate = item.get("plaque") or "inconnu"
                    client = item.get("client_nom") or "client"
                    order_id = item.get("idCommande") or "n/a"
                    status = item.get("commande_statut") or "n/a"
                    lines.append(f"- {plate} ({client}) commande #{order_id} [{status}]")
                response_text = "Camions en retard:\n" + "\n".join(lines)

            rag_hits = []
            try:
                rag_hits = agent.rag.query_with_sources(
                    "procedure camion en retard livraison depot", n_results=2
                )
            except Exception:
                rag_hits = []

            if rag_hits:
                snippet = rag_hits[0].get("text", "").strip()
                steps = _extract_steps_from_text(snippet)
                if steps:
                    response_text += "\nProcedure: " + "; ".join(steps[:3])
                sources = _format_sources_brief(rag_hits)
                if sources:
                    response_text += f"\nSources: {sources}"

            payload = _build_action_response(
                "success",
                response_text,
                action={"type": "DIAGNOSTIC_LATE_TRUCKS", "items": late_trucks},
                suggestions=llm_suggestions,
                debug={"intent": intent, "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if intent == "order_history":
            target_client = details.client
            orders = []
            if current_client and current_client.get("idClient"):
                target_client = current_client.get("nom")
                orders = list_orders_by_client_id(int(current_client["idClient"]), limit=5)
            elif target_client:
                orders = list_orders_by_client(target_client, limit=5)
            if not target_client:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser le client pour consulter l'historique.",
                    action={"type": "CLARIFY", "missing_fields": ["client"]},
                    missing_fields=["client"],
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload
            if not orders:
                response_text = f"Aucune commande trouvee pour {target_client}."
            else:
                lines = []
                for order in orders:
                    if not order.get("idCommande"):
                        continue
                    lines.append(
                        f"#{order['idCommande']} - {order.get('produit_nom') or 'Produit'} "
                        f"(statut: {order.get('commande_statut') or 'n/a'})"
                    )
                response_text = "Historique pour {}: {}".format(target_client, "; ".join(lines))
            payload = _build_action_response(
                "success",
                response_text,
                action={"type": "ORDER_HISTORY", "client": target_client, "orders": orders},
                suggestions=llm_suggestions or suggestions_hint,
                debug={"intent": intent, "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if intent == "client_add":
            client_name = details.new_client_name or details.client
            missing = []
            if not client_name:
                missing.append("client_name")
            if missing:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser le nom du client.",
                    action={"type": "CLARIFY", "missing_fields": missing},
                    missing_fields=missing,
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            res = create_client_profile(
                name=client_name,
                address=details.client_address,
                phone=details.client_phone,
                email=details.client_email,
            )
            if res and not res.get("error"):
                response_text = f"Client ajoute: {client_name}."
                payload = _build_action_response(
                    "success",
                    response_text,
                    action={"type": "CLIENT_CREATE", "client": client_name, "result": res},
                    suggestions=llm_suggestions,
                    debug={"intent": intent, "role": user_role},
                )
            else:
                response_text = "Erreur lors de l'ajout du client."
                payload = _build_action_response(
                    "warning",
                    response_text,
                    action={"type": "CLIENT_CREATE_FAILED", "client": client_name, "error": res},
                    debug={"intent": intent, "role": user_role},
                )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if intent == "truck_add":
            missing = []
            if not details.truck_plate:
                missing.append("plate")
            if not details.truck_type:
                missing.append("type")
            if not details.truck_client:
                missing.append("client")
            if missing:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser: " + ", ".join(missing) + ".",
                    action={"type": "CLARIFY", "missing_fields": missing},
                    missing_fields=missing,
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            res = create_truck(
                plate=details.truck_plate,
                truck_type=details.truck_type,
                client_name=details.truck_client,
            )
            if res and not res.get("error"):
                response_text = (
                    f"Camion ajoute ({details.truck_plate}) pour {details.truck_client}."
                )
                payload = _build_action_response(
                    "success",
                    response_text,
                    action={
                        "type": "TRUCK_CREATE",
                        "plate": details.truck_plate,
                        "client": details.truck_client,
                        "result": res,
                    },
                    suggestions=llm_suggestions,
                    debug={"intent": intent, "role": user_role},
                )
            else:
                response_text = "Erreur lors de l'ajout du camion."
                payload = _build_action_response(
                    "warning",
                    response_text,
                    action={
                        "type": "TRUCK_CREATE_FAILED",
                        "plate": details.truck_plate,
                        "client": details.truck_client,
                        "error": res,
                    },
                    debug={"intent": intent, "role": user_role},
                )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if intent == "product_add":
            missing = []
            if not details.product:
                missing.append("product")
            if details.quantity is None:
                missing.append("quantity")
            if details.price is None:
                missing.append("price")
            if missing:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser: " + ", ".join(missing) + ".",
                    action={"type": "CLARIFY", "missing_fields": missing},
                    missing_fields=missing,
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            res = create_product(
                name=details.product,
                quantity=int(details.quantity),
                price=float(details.price),
                threshold=int(details.threshold) if details.threshold is not None else 20,
            )
            if res and not res.get("error"):
                response_text = f"Produit ajoute: {details.product}."
                payload = _build_action_response(
                    "success",
                    response_text,
                    action={"type": "PRODUCT_CREATE", "product": details.product, "result": res},
                    suggestions=llm_suggestions,
                    debug={"intent": intent, "role": user_role},
                )
            else:
                response_text = "Erreur lors de l'ajout du produit."
                payload = _build_action_response(
                    "warning",
                    response_text,
                    action={
                        "type": "PRODUCT_CREATE_FAILED",
                        "product": details.product,
                        "error": res,
                    },
                    debug={"intent": intent, "role": user_role},
                )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if intent == "product_update":
            missing = []
            if not details.product:
                missing.append("product")
            if details.quantity is None and details.price is None and details.threshold is None:
                missing.append("fields")
            if missing:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser: " + ", ".join(missing) + ".",
                    action={"type": "CLARIFY", "missing_fields": missing},
                    missing_fields=missing,
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            res = update_product(
                name=details.product,
                quantity=details.quantity,
                price=details.price,
                threshold=details.threshold,
            )
            if res and not res.get("error"):
                response_text = f"Produit mis a jour: {details.product}."
                payload = _build_action_response(
                    "success",
                    response_text,
                    action={"type": "PRODUCT_UPDATE", "product": details.product, "result": res},
                    suggestions=llm_suggestions,
                    debug={"intent": intent, "role": user_role},
                )
            else:
                response_text = "Erreur lors de la mise a jour du produit."
                payload = _build_action_response(
                    "warning",
                    response_text,
                    action={
                        "type": "PRODUCT_UPDATE_FAILED",
                        "product": details.product,
                        "error": res,
                    },
                    debug={"intent": intent, "role": user_role},
                )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if intent == "product_delete":
            if not details.product:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser le produit a supprimer.",
                    action={"type": "CLARIFY", "missing_fields": ["product"]},
                    missing_fields=["product"],
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            res = delete_product(details.product)
            if res and not res.get("error"):
                response_text = f"Produit supprime: {details.product}."
                payload = _build_action_response(
                    "success",
                    response_text,
                    action={"type": "PRODUCT_DELETE", "product": details.product, "result": res},
                    suggestions=llm_suggestions,
                    debug={"intent": intent, "role": user_role},
                )
            else:
                response_text = "Erreur lors de la suppression du produit."
                payload = _build_action_response(
                    "warning",
                    response_text,
                    action={
                        "type": "PRODUCT_DELETE_FAILED",
                        "product": details.product,
                        "error": res,
                    },
                    debug={"intent": intent, "role": user_role},
                )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        if intent == "order":
            resolved_for_order = _normalize_value(raw_product, product_names) if raw_product else None
            unknown_product = bool(
                raw_product
                and raw_product.lower() in user_message.lower()
                and not resolved_for_order
            )
            if unknown_product:
                payload = _build_action_response(
                    "warning",
                    "Produit n'existe pas.",
                    action={"type": "ORDER_REJECTED", "reason": "product_not_found"},
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            missing = []
            if not details.client and not current_client:
                missing.append("client")
            if not details.product:
                missing.append("product")
            if details.quantity is None:
                missing.append("quantity")
            if not details.order_date:
                missing.append("date")
            if missing:
                payload = _build_action_response(
                    "clarify",
                    "Veuillez preciser: " + ", ".join(missing) + ".",
                    action={"type": "CLARIFY", "missing_fields": missing},
                    missing_fields=missing,
                    suggestions=suggestions_hint,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            if current_client and current_client.get("idClient"):
                order_result = create_new_order_by_client_id(
                    int(current_client["idClient"]),
                    details.product,
                    details.quantity,
                    details.order_date,
                )
            else:
                order_result = create_new_order(
                    details.client,
                    details.product,
                    details.quantity,
                    details.order_date,
                )

            order_id = order_result.get("order_id") if isinstance(order_result, dict) else None
            if order_id:
                response_text = f"Commande creee. Reference #{order_id}."
                payload = _build_action_response(
                    "success",
                    response_text,
                    action={
                        "type": "ORDER_CREATE",
                        "client": details.client,
                        "product": details.product,
                        "quantity": details.quantity,
                        "order_date": details.order_date,
                        "order_id": order_id,
                    },
                    suggestions=llm_suggestions,
                    debug={"intent": intent, "role": user_role},
                )
                add_message(session_id, "user", user_message)
                add_message(session_id, "assistant", payload["message"])
                return payload

            if isinstance(order_result, dict):
                error = order_result.get("error")
                if error == "insufficient_stock":
                    available = order_result.get("available_stock", 0)
                    response_text = f"Stock insuffisant. Il reste {available} unites."
                elif error == "invalid_date":
                    response_text = "Date invalide. Utilisez le format YYYY-MM-DD."
                elif error == "invalid_quantity":
                    response_text = "Quantite invalide. Merci de preciser un nombre positif."
                elif error == "product_not_found":
                    response_text = "Produit n'existe pas."
                elif error == "client_not_found":
                    response_text = "Client introuvable."
                else:
                    response_text = "Erreur lors de la creation de la commande."
            else:
                response_text = "Erreur lors de la creation de la commande."

            payload = _build_action_response(
                "warning",
                response_text,
                action={"type": "ORDER_REJECTED", "error": order_result},
                suggestions=suggestions_hint,
                debug={"intent": intent, "role": user_role},
            )
            add_message(session_id, "user", user_message)
            add_message(session_id, "assistant", payload["message"])
            return payload

        # For general chat, prefer a RAG-grounded answer to avoid hallucinations.
        if intent == "chat":
            rag_answer = _answer_chat_with_rag(user_message, agent.rag, llm_client)
            if rag_answer:
                decision.response = rag_answer

        response_text = decision.response or "Je suis la pour aider. Comment puis-je vous assister?"
        payload = _build_action_response(
            "chat",
            response_text,
            action={"type": "CHAT"},
            suggestions=llm_suggestions,
            debug={"intent": intent, "role": user_role},
        )
        add_message(session_id, "user", user_message)
        add_message(session_id, "assistant", payload["message"])
        return payload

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


@app.post("/auth/register")
def auth_register(data: RegisterInput):
    from src.database import create_client_user

    res = create_client_user(
        email=data.email,
        password=data.password,
        full_name=data.fullName,
        company=data.company,
    )
    if not res or res.get("error"):
        msg = res.get("error") if isinstance(res, dict) else "register_failed"
        raise HTTPException(status_code=400, detail=msg)

    session_id = f"user:{res['id']}"
    return AuthUserOutput(
        id=res["id"],
        email=res["email"],
        fullName=res.get("fullName") or "",
        company=res.get("company") or "",
        role=res.get("role") or "client",
        sessionId=session_id,
    )


@app.post("/auth/login")
def auth_login(data: LoginInput):
    from src.database import authenticate_user

    user = authenticate_user(email=data.email, password=data.password)
    if not user:
        raise HTTPException(status_code=401, detail="invalid_credentials")

    session_id = f"user:{user['id']}"
    return AuthUserOutput(
        id=user["id"],
        email=user["email"],
        fullName=user.get("fullName") or "",
        company=user.get("company") or "",
        role=user.get("role") or "client",
        sessionId=session_id,
    )


@app.get("/auth/me")
def auth_me(user_id: int):
    from src.database import get_user_by_id

    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="not_found")
    session_id = f"user:{user['id']}"
    return AuthUserOutput(
        id=user["id"],
        email=user["email"],
        fullName=user.get("fullName") or "",
        company=user.get("company") or "",
        role=user.get("role") or "client",
        sessionId=session_id,
    )


@app.post("/auth/update")
def auth_update(data: UpdateProfileInput):
    from src.database import update_user_profile

    ok = update_user_profile(data.userId, data.fullName, data.company)
    if not ok:
        raise HTTPException(status_code=400, detail="update_failed")
    return {"status": "success"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
