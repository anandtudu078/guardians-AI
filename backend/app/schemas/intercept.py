from pydantic import BaseModel
from typing import Dict, Any, Optional

class AgentActionRequest(BaseModel):
    workflow_id: str
    action_type: str
    payload: Dict[str, Any]
    metadata: Optional[Dict[str, Any]] = None