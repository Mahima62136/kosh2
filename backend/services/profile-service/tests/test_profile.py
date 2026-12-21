from tests.conftest import auth

ISIN = "INF209K01YY7"


def holding(**overrides):
    body = {"fund_name": "Axis Bluechip Fund - Direct", "isin": ISIN, "units": "120.5", "avg_cost": "45.10", "current_nav": "52.00"}
    body.update(overrides)
    return body


def test_advisor_adds_and_lists_holdings(client, keys):
    headers = auth(keys, "7", "advisor")
    assert client.post("/api/v1/profile/holdings", json=holding(), headers=headers).status_code == 201
    rows = client.get("/api/v1/profile/holdings", headers=headers).json()
    assert len(rows) == 1 and rows[0]["isin"] == ISIN
    assert "owner_id" not in rows[0]


def test_summary_values_holdings_at_nav_and_loans_at_outstanding(client, keys):
    headers = auth(keys, "7", "advisor")
    client.post("/api/v1/profile/holdings", json=holding(units="10", current_nav="100"), headers=headers)
    client.post("/api/v1/profile/loans", json={"lender": "HDFC", "principal": "500000", "annual_rate": "8.5",
                                               "tenure_months": 240, "outstanding": "420000"}, headers=headers)
    client.post("/api/v1/profile/income", json={"financial_year": "2026-27", "kind": "salary", "amount": "1200000"}, headers=headers)
    body = client.get("/api/v1/profile/summary", headers=headers).json()
    assert float(body["holdings_value"]) == 1000.0
    assert float(body["loans_outstanding"]) == 420000.0
    assert body["income_by_financial_year"]["2026-27"] == "1200000.00"


def test_bad_inputs_are_refused(client, keys):
    headers = auth(keys, "7", "advisor")
    assert client.post("/api/v1/profile/holdings", json=holding(isin="NOTANISIN"), headers=headers).status_code == 422
    assert client.post("/api/v1/profile/holdings", json=holding(units="-1"), headers=headers).status_code == 422
    assert client.post("/api/v1/profile/income", json={"financial_year": "2026", "kind": "salary", "amount": "1"}, headers=headers).status_code == 422
    assert client.post("/api/v1/profile/loans", json={"lender": "X", "principal": "1", "annual_rate": "150", "tenure_months": 12},
                       headers=headers).status_code == 422


def test_unknown_fields_are_refused_so_pan_cannot_be_smuggled_in(client, keys):
    headers = auth(keys, "7", "advisor")
    response = client.post("/api/v1/profile/holdings", json=holding(pan="ABCDE1234F"), headers=headers)
    assert response.status_code == 422


def test_future_dated_transaction_is_refused(client, keys):
    headers = auth(keys, "7", "advisor")
    response = client.post("/api/v1/profile/transactions", headers=headers,
                           json={"occurred_on": "2999-01-01", "kind": "buy", "amount": "5000"})
    assert response.status_code == 422


def test_personal_numbers_in_descriptions_are_masked(client, app, keys):
    headers = auth(keys, "7", "advisor")
    client.post("/api/v1/profile/transactions", headers=headers,
                json={"occurred_on": "2026-01-10", "kind": "sip", "amount": "5000", "description": "SIP from PAN ABCDE1234F"})
    stored = client.get("/api/v1/profile/transactions", headers=headers).json()[0]["description"]
    assert "ABCDE1234F" not in stored


def test_transaction_cannot_point_at_another_advisors_holding(client, keys):
    client.post("/api/v1/profile/holdings", json=holding(), headers=auth(keys, "7", "advisor"))
    response = client.post("/api/v1/profile/transactions", headers=auth(keys, "8", "advisor"),
                           json={"holding_id": 1, "occurred_on": "2026-01-10", "kind": "buy", "amount": "5000"})
    assert response.status_code == 404
