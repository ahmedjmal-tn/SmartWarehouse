import json
import os
import re
from typing import Any, Dict, List

from pydantic import BaseModel, Field, ValidationError

from src.llm_client import OllamaClient
from src.rag_engine import WarehouseRAGEngine


class DecisionModel(BaseModel):
    gate: str = Field(..., pattern="^(A|B|C|D|HOLD)$")
    priority: int = Field(..., ge=1, le=5)
    action: str = Field(..., pattern="^(ALLOW|HOLD|MANUAL_CHECK)$")


class AgentOutputModel(BaseModel):
    decision: DecisionModel
    justification: str
    sources: List[Dict[str, str]]


class WarehouseAgent:
    def __init__(self) -> None:
        self.rag = WarehouseRAGEngine()
        self.llm_client = OllamaClient()
        self.model_name = os.getenv("LLM_AGENT_MODEL", "llama3")
        default_data_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "data")
        )
        data_dir = os.getenv("RAG_DATA_DIR", default_data_dir)
        rebuild = os.getenv("RAG_REBUILD", "false").lower() == "true"
        if os.path.isdir(data_dir):
            self.rag.load_documents(data_dir, rebuild=rebuild)

    def _extract_json(self, text: str) -> str:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        return match.group(0) if match else ""

    def _repair_json(self, bad_text: str, schema_hint: str) -> str:
        prompt = (
            "Fix the JSON to match the schema. Return ONLY JSON.\n"
            f"Schema: {schema_hint}\n"
            f"Bad output: {bad_text}"
        )
        response = self.llm_client.chat(
            messages=[{"role": "user", "content": prompt}],
            model=self.model_name,
        )
        return response.get("message", {}).get("content", "")

    def _fallback(self, reason: str) -> Dict[str, Any]:
        return {
            "decision": {"gate": "HOLD", "priority": 5, "action": "MANUAL_CHECK"},
            "justification": reason,
            "sources": [],
        }

    def _rules_with_sources(self, client_name: str) -> List[Dict[str, Any]]:
        client_rules = self.rag.query_with_sources(
            f"Consignes pour le client {client_name}", n_results=4
        )
        general_rules = self.rag.query_with_sources(
            "regles gate priorite securite", n_results=4
        )
        return client_rules + general_rules

    def _format_rules(self, rules: List[Dict[str, Any]]) -> str:
        lines = []
        for rule in rules:
            meta = rule.get("metadata", {})
            source = meta.get("source", "unknown")
            category = meta.get("category", "general")
            lines.append(f"- [{category}/{source}] {rule.get('text', '')}")
        return "\n".join(lines)

    def _build_sources(self, rules: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        seen = set()
        sources: List[Dict[str, str]] = []
        for rule in rules:
            meta = rule.get("metadata", {})
            source = meta.get("source", "unknown")
            category = meta.get("category", "general")
            key = (source, category)
            if key in seen:
                continue
            seen.add(key)
            sources.append({"source": source, "category": category})
        return sources

    def _guard_numbers(self, justification: str, allowed_numbers: List[str]) -> str:
        found = set(re.findall(r"\d+", justification))
        if found - set(allowed_numbers):
            return "Decision based on facts and rules."
        return justification

    def reason(self, vehicle_data: Dict[str, Any]) -> Dict[str, Any]:
        from src.database import (
            get_active_order_by_client_id,
            get_truck_by_plate,
            list_orders_by_client_id,
        )

        plate = vehicle_data.get("plate")
        time_str = vehicle_data.get("time")
        truck = get_truck_by_plate(plate)

        if not truck:
            rules = self.rag.query_with_sources(
                "procedure enregistrement camion inconnu port n5 securite", n_results=3
            )
            instructions = (
                rules[0]["text"] if rules else
                "Camion inconnu. Rendez-vous au port N5, contactez l'agent de securite, "
                "donnez votre nom et vos documents pour enregistrer le camion."
            )
            sources = self._build_sources(rules)
            return {
                "decision": {"gate": "HOLD", "priority": 5, "action": "MANUAL_CHECK"},
                "justification": instructions,
                "sources": sources,
            }

        client_name = truck.get("client_nom", "Unknown")
        client_id = truck.get("idClient")
        orders = list_orders_by_client_id(client_id, limit=3) if client_id else []
        active_order = get_active_order_by_client_id(client_id) if client_id else None

        if not orders:
            rules = self._rules_with_sources(client_name)
            instructions = (
                "Aucune commande trouvee pour ce client. Merci de verifier "
                "au bureau des commandes."
            )
            return {
                "decision": {"gate": "HOLD", "priority": 5, "action": "MANUAL_CHECK"},
                "justification": instructions,
                "sources": self._build_sources(rules),
            }

        primary_order = active_order or orders[0]
        facts = {
            "plate": plate,
            "camion_type": truck.get("camion_type"),
            "client_nom": client_name,
            "client_id": client_id,
            "commande_id": primary_order.get("idCommande"),
            "commande_statut": primary_order.get("commande_statut"),
            "commande_quantite": primary_order.get("quantite_commande"),
            "produit_nom": primary_order.get("produit_nom"),
            "stock_disponible": primary_order.get("stock_disponible"),
            "depot_nom": primary_order.get("depot_nom"),
            "recent_orders": orders,
        }

        rules = self._rules_with_sources(client_name)
        rules_text = self._format_rules(rules)
        sources = self._build_sources(rules)
        facts_text = json.dumps(facts, ensure_ascii=True, default=str)

        prompt = (
            "You are the Warehouse Intelligence Agent. Return ONLY JSON.\n"
            "Never invent numbers. Use only numbers from FACTS or priority 1-5.\n"
            "If facts are missing or inconsistent, return HOLD + MANUAL_CHECK.\n"
            "Justification must mention order id and status when available.\n"
            "JSON schema:\n"
            "{\n"
            "  \"decision\": {\"gate\": \"A|B|C|D|HOLD\", \"priority\": 1-5, \"action\": \"ALLOW|HOLD|MANUAL_CHECK\"},\n"
            "  \"justification\": \"max 2 sentences\",\n"
            "  \"sources\": [{\"source\": \"...\", \"category\": \"...\"}]\n"
            "}\n"
            f"FACTS: {facts_text}\n"
            f"RULES:\n{rules_text}\n"
            f"VEHICLE: {plate} at {time_str}\n"
        )

        try:
            response = self.llm_client.chat(
                messages=[{"role": "user", "content": prompt}],
                model=self.model_name,
            )
            raw_text = response.get("message", {}).get("content", "")
        except Exception:
            return self._fallback("LLM unavailable. Manual check required.")
        schema_hint = (
            "{\"decision\": {\"gate\": \"A|B|C|D|HOLD\", \"priority\": 1-5, "
            "\"action\": \"ALLOW|HOLD|MANUAL_CHECK\"}, \"justification\": str, "
            "\"sources\": [{\"source\": str, \"category\": str}]}"
        )

        attempt_text = raw_text
        for _ in range(2):
            json_text = self._extract_json(attempt_text)
            if json_text:
                try:
                    candidate = json.loads(json_text)
                    if not candidate.get("sources"):
                        candidate["sources"] = sources
                    validated = AgentOutputModel.model_validate(candidate)
                    allowed_numbers = re.findall(r"\d+", facts_text) + ["1", "2", "3", "4", "5"]
                    validated.justification = self._guard_numbers(
                        validated.justification, allowed_numbers
                    )
                    return validated.model_dump()
                except (json.JSONDecodeError, ValidationError):
                    pass
            attempt_text = self._repair_json(attempt_text, schema_hint)

        return self._fallback("Unable to parse decision safely.")


if __name__ == "__main__":
    agent = WarehouseAgent()
    mock_vehicle = {"plate": "302-502-TUN", "time": "10:15 AM"}
    print(json.dumps(agent.reason(mock_vehicle), ensure_ascii=True, indent=2))
