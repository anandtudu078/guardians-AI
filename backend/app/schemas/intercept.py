from typing import Any, Dict, Optional

from pydantic import BaseModel


class AgentActionRequest(BaseModel):
    workflow_id: str
    action_type: str
    payload: Dict[str, Any]
    metadata: Optional[Dict[str, Any]] = None