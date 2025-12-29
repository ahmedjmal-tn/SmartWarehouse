"""
Enhanced Chatbot Logic for SmartWarehouse AI
Handles chained scenarios, intelligent clarifications, and context-aware responses.
"""
import json
import re
from typing import Any, Dict, List, Optional, Tuple


class ConversationContext:
    """Manages conversation context and state for chained scenarios."""
    
    def __init__(self):
        self.pending_actions: List[Dict[str, Any]] = []
        self.last_intent: Optional[str] = None
        self.awaiting_clarification: bool = False
        self.clarification_fields: List[str] = []
        self.partial_data: Dict[str, Any] = {}
    
    def add_pending_action(self, action_type: str, data: Dict[str, Any]):
        """Add an action to the pending queue for chained scenarios."""
        self.pending_actions.append({
            "type": action_type,
            "data": data,
            "status": "pending"
        })
    
    def get_next_pending_action(self) -> Optional[Dict[str, Any]]:
        """Get the next pending action to execute."""
        for action in self.pending_actions:
            if action["status"] == "pending":
                return action
        return None
    
    def mark_action_completed(self, action_type: str):
        """Mark an action as completed."""
        for action in self.pending_actions:
            if action["type"] == action_type and action["status"] == "pending":
                action["status"] = "completed"
                break
    
    def clear(self):
        """Clear all context."""
        self.pending_actions.clear()
        self.last_intent = None
        self.awaiting_clarification = False
        self.clarification_fields.clear()
        self.partial_data.clear()


class ChainedScenarioHandler:
    """Handles complex chained scenarios like 'create client then assign truck'."""
    
    @staticmethod
    def detect_chained_intent(message: str) -> Tuple[List[str], Dict[str, Any]]:
        """
        Detect chained intents in a message.
        Returns: (list of intents, extracted data)
        """
        lowered = message.lower()
        intents = []
        data = {}
        
        # Pattern: "créer client X puis camion Y"
        if any(word in lowered for word in ["puis", "ensuite", "et ensuite", "after that", "then"]):
            if any(word in lowered for word in ["client", "nouveau client"]):
                intents.append("client_add")
            if any(word in lowered for word in ["camion", "truck", "véhicule"]):
                intents.append("truck_add")
            if any(word in lowered for word in ["commande", "order"]):
                intents.append("order")
            if any(word in lowered for word in ["produit", "product"]):
                if any(word in lowered for word in ["ajouter", "créer", "nouveau"]):
                    intents.append("product_add")
        
        # Pattern: "créer client X avec camion Y"
        if "avec" in lowered or "with" in lowered:
            if "client" in lowered and "camion" in lowered:
                intents = ["client_add", "truck_add"]
        
        return intents, data
    
    @staticmethod
    def create_execution_plan(intents: List[str], data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Create an execution plan for chained intents."""
        plan = []
        for intent in intents:
            plan.append({
                "intent": intent,
                "data": data.copy(),
                "status": "pending",
                "dependencies": []
            })
        
        # Add dependencies (e.g., truck_add depends on client_add)
        for i, step in enumerate(plan):
            if step["intent"] == "truck_add" and i > 0:
                if plan[i-1]["intent"] == "client_add":
                    step["dependencies"].append(i-1)
        
        return plan


class IntelligentClarificationEngine:
    """Handles intelligent clarification requests based on missing information."""
    
    @staticmethod
    def detect_missing_fields(intent: str, data: Dict[str, Any]) -> List[str]:
        """Detect missing required fields for a given intent."""
        missing = []
        
        required_fields = {
            "order": ["client", "product", "quantity", "order_date"],
            "client_add": ["new_client_name"],
            "truck_add": ["truck_plate", "truck_type", "truck_client"],
            "product_add": ["product", "quantity", "price"],
            "product_update": ["product"],
            "product_delete": ["product"],
        }
        
        if intent not in required_fields:
            return missing
        
        for field in required_fields[intent]:
            if not data.get(field):
                missing.append(field)
        
        return missing
    
    @staticmethod
    def generate_clarification_message(intent: str, missing_fields: List[str], user_name: Optional[str] = None) -> str:
        """Generate a natural clarification message."""
        field_names = {
            "client": "le nom du client",
            "new_client_name": "le nom du nouveau client",
            "product": "le nom du produit",
            "quantity": "la quantité",
            "order_date": "la date de livraison",
            "truck_plate": "la plaque du camion",
            "truck_type": "le type de camion",
            "truck_client": "le client associé au camion",
            "price": "le prix",
            "threshold": "le seuil de réapprovisionnement",
            "client_address": "l'adresse",
            "client_phone": "le téléphone",
            "client_email": "l'email",
        }
        
        if not missing_fields:
            return "Informations complètes."
        
        if len(missing_fields) == 1:
            field = field_names.get(missing_fields[0], missing_fields[0])
            return f"Il me manque {field} pour continuer."
        
        fields_str = ", ".join([field_names.get(f, f) for f in missing_fields[:-1]])
        last_field = field_names.get(missing_fields[-1], missing_fields[-1])
        return f"Il me manque {fields_str} et {last_field} pour continuer."
    
    @staticmethod
    def suggest_values(field: str, available_data: Dict[str, List[str]]) -> List[str]:
        """Suggest possible values for a field based on available data."""
        suggestions = {
            "client": available_data.get("clients", [])[:3],
            "product": available_data.get("products", [])[:3],
            "truck_type": ["Camion benne", "Camion plateau", "Camion frigorifique"],
        }
        return suggestions.get(field, [])


class ContextAwareValidator:
    """Validates data and prevents LLM hallucination."""
    
    @staticmethod
    def validate_product_exists(product_name: str, available_products: List[str]) -> bool:
        """Validate if a product exists in the database."""
        return product_name in available_products
    
    @staticmethod
    def validate_client_exists(client_name: str, available_clients: List[str]) -> bool:
        """Validate if a client exists in the database."""
        return client_name in available_clients
    
    @staticmethod
    def validate_date_format(date_str: str) -> bool:
        """Validate date format (YYYY-MM-DD)."""
        pattern = r"^\d{4}-\d{2}-\d{2}$"
        return bool(re.match(pattern, date_str))
    
    @staticmethod
    def validate_quantity(quantity: Any) -> bool:
        """Validate quantity is a positive integer."""
        try:
            return isinstance(quantity, int) and quantity > 0
        except:
            return False
    
    @staticmethod
    def sanitize_llm_output(text: str, allowed_entities: Dict[str, List[str]]) -> str:
        """
        Sanitize LLM output to remove hallucinated entities.
        Replace non-existent entities with [UNKNOWN].
        """
        sanitized = text
        
        # Check for product mentions
        for product in allowed_entities.get("products", []):
            if product.lower() in text.lower() and product not in allowed_entities["products"]:
                sanitized = re.sub(rf"\b{re.escape(product)}\b", "[PRODUIT INCONNU]", sanitized, flags=re.IGNORECASE)
        
        # Check for client mentions
        for client in allowed_entities.get("clients", []):
            if client.lower() in text.lower() and client not in allowed_entities["clients"]:
                sanitized = re.sub(rf"\b{re.escape(client)}\b", "[CLIENT INCONNU]", sanitized, flags=re.IGNORECASE)
        
        return sanitized


def enhance_chatbot_response(
    llm_output: Dict[str, Any],
    available_products: List[str],
    available_clients: List[str],
    user_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Enhance chatbot response with validation and context awareness.
    """
    validator = ContextAwareValidator()
    clarifier = IntelligentClarificationEngine()
    
    intent = llm_output.get("intent", "chat")
    details = llm_output.get("details", {})
    response = llm_output.get("response", "")
    
    # Validate product if mentioned
    if details.get("product"):
        if not validator.validate_product_exists(details["product"], available_products):
            return {
                "status": "error",
                "message": f"Le produit '{details['product']}' n'existe pas. Produits disponibles: {', '.join(available_products[:5])}.",
                "intent": "chat",
            }
    
    # Validate client if mentioned
    if details.get("client"):
        if not validator.validate_client_exists(details["client"], available_clients):
            # Auto-suggest creating the client
            return {
                "status": "clarify",
                "message": f"Le client '{details['client']}' n'existe pas. Voulez-vous le créer ?",
                "intent": "client_add",
                "suggested_data": {"new_client_name": details["client"]},
            }
    
    # Detect missing fields
    missing = clarifier.detect_missing_fields(intent, details)
    if missing:
        clarification_msg = clarifier.generate_clarification_message(intent, missing, user_name)
        suggestions = {}
        for field in missing:
            suggestions[field] = clarifier.suggest_values(
                field, 
                {"clients": available_clients, "products": available_products}
            )
        
        return {
            "status": "clarify",
            "message": clarification_msg,
            "intent": intent,
            "missing_fields": missing,
            "suggestions": suggestions,
        }
    
    # Sanitize response
    sanitized_response = validator.sanitize_llm_output(
        response,
        {"products": available_products, "clients": available_clients}
    )
    
    return {
        "status": "success",
        "message": sanitized_response,
        "intent": intent,
        "details": details,
    }
