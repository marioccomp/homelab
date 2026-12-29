from app.auth.models import User
from sqlalchemy.orm import Session
from app.files.service import search_files
import json
from app.agent.llm import ToolCall

calculate_tool_schema = {
  "type": "function",
  "function": {
    "name": "buscar_arquivos",
    "description": "Search files in the system",
    "parameters": {
    "type": "object",
    "properties": {
        "name": {
        "type": "string",
        "description": "The name of the file"
        }
    },
    "required": ["name"]
    }
  }
}

def buscar_arquivos(name: str, max_results: int = 10, *, db: Session, user: User):
    resultado = search_files(
        db=db,
        user=user,
        folder_id=None,
        name=name,
        content_type=None,
        max_results=max_results,
    )
    return resultado.model_dump_json()

available_functions = {
    "buscar_arquivos": buscar_arquivos,
}

def _error(message: str) -> str:
    return json.dumps({"error": message}, ensure_ascii=False)

def execute_tool_call(tool_call: ToolCall, db: Session, user: User) -> str:
    function = available_functions.get(tool_call.name)
    if function is None:
        return _error(f"Ferramenta desconhecida: {tool_call.name}")

    raw_arguments = tool_call.arguments.strip() if tool_call.arguments else "{}"

    try:
        arguments = json.loads(raw_arguments)
    except json.JSONDecodeError as exc:
        return _error(f"Argumentos JSON inválidos: {exc.msg}")

    if not isinstance(arguments, dict):
        return _error("Os argumentos da ferramenta devem ser um objeto JSON")

    try:
        return function(**arguments, db=db, user=user)
    except TypeError as exc:
        return _error(f"Argumentos inválidos para {tool_call.name}: {exc}")
    except Exception as exc:
        detail = getattr(exc, "detail", str(exc))
        return _error(f"Erro ao executar {tool_call.name}: {detail}")

