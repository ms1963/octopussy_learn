from typing import Dict

TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "en": {
        "welcome": "Welcome to Octopussy Agentic AI Platform",
        "status_ready": "Agent Status: Ready",
        "status_active": "Agent Status: Active",
        "thought": "Thinking",
        "action": "Action",
        "observation": "Observation",
        "completed": "Task Completed",
        "token_budget": "Token Budget",
        "execute": "Execute",
    },
    "de": {
        "welcome": "Willkommen bei der Octopussy Agentic AI Plattform",
        "status_ready": "Agenten-Status: Bereit",
        "status_active": "Agenten-Status: Aktiv",
        "thought": "Denkprozess",
        "action": "Aktion",
        "observation": "Beobachtung",
        "completed": "Aufgabe Abgeschlossen",
        "token_budget": "Token-Budget",
        "execute": "Ausführen",
    },
    "fr": {
        "welcome": "Bienvenue sur la plateforme Agentic AI Octopussy",
        "status_ready": "Statut de l'agent: Prêt",
        "status_active": "Statut de l'agent: Actif",
        "thought": "Pensée",
        "action": "Action",
        "observation": "Observation",
        "completed": "Tâche Terminée",
        "token_budget": "Budget de Jetons",
        "execute": "Exécuter",
    },
    "es": {
        "welcome": "Bienvenido a la plataforma Octopussy Agentic AI",
        "status_ready": "Estado del agente: Listo",
        "status_active": "Estado del agente: Activo",
        "thought": "Pensamiento",
        "action": "Acción",
        "observation": "Observación",
        "completed": "Tarea Completada",
        "token_budget": "Presupuesto de Tokens",
        "execute": "Ejecutar",
    }
}

class I18nManager:
    def __init__(self, default_lang: str = "en"):
        self.lang = default_lang

    def set_language(self, lang: str):
        if lang in TRANSLATIONS:
            self.lang = lang

    def t(self, key: str, **kwargs) -> str:
        dict_lang = TRANSLATIONS.get(self.lang, TRANSLATIONS["en"])
        val = dict_lang.get(key, TRANSLATIONS["en"].get(key, key))
        return val.format(**kwargs) if kwargs else val
