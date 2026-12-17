from kosh_common.rbac import Authorizer

POLICY = """p, admin, reference_documents, write
p, advisor, own_documents, write
p, admin, settings, write
"""


def test_policy_rows_decide_access(tmp_path):
    policy = tmp_path / "policy.csv"
    policy.write_text(POLICY)
    authz = Authorizer(policy)
    assert authz.allowed("admin", "reference_documents", "write")
    assert authz.allowed("advisor", "own_documents", "write")
    assert authz.allowed("admin", "settings", "write")
    assert not authz.allowed("advisor", "reference_documents", "write")
    assert not authz.allowed("advisor", "settings", "write")
