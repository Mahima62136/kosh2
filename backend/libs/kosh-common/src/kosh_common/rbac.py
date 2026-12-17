"""Casbin authorisation. The model is fixed here; the policy rows are data that each service loads.

Policy CSV rows look like:  p, admin, reference_documents, write
"""

from pathlib import Path

import casbin

MODEL_TEXT = """
[request_definition]
r = sub, obj, act

[policy_definition]
p = sub, obj, act

[policy_effect]
e = some(where (p.eft == allow))

[matchers]
m = r.sub == p.sub && r.obj == p.obj && r.act == p.act
"""


class Authorizer:
    def __init__(self, policy_file: Path) -> None:
        model = casbin.Model()
        model.load_model_from_text(MODEL_TEXT)
        self._enforcer = casbin.Enforcer(model, casbin.FileAdapter(str(policy_file)))

    def allowed(self, role: str, resource: str, action: str) -> bool:
        return bool(self._enforcer.enforce(role, resource, action))
