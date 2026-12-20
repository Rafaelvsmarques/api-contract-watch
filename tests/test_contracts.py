import copy, unittest
from fastapi.testclient import TestClient
from app import app
from contracts import compare_contracts, ContractError

def spec(op=None):
    return {"openapi": "3.1.0", "paths": {"/tickets": {"get": op or {"responses": {"200": {"description": "OK"}}}}}}

def response_schema(required):
    return {"responses": {"200": {"content": {"application/json": {"schema": {"properties": {"id": {"type": "string"}}, "required": required}}}}}}

class ContractTests(unittest.TestCase):
    def test_identical(self):
        self.assertEqual(compare_contracts(spec(), spec())["status"], "no_detected_breaks")
    def test_removed_operation(self):
        self.assertEqual(compare_contracts(spec(), {"openapi":"3.1.0","paths":{}})["findings"][0]["code"], "operation_removed")
    def test_added_operation(self):
        new=spec();new["paths"]["/health"]={"get":{}}
        self.assertEqual(compare_contracts(spec(),new)["new_operations"], ["GET /health"])
    def test_required_parameter(self):
        new=spec();new["paths"]["/tickets"]["get"]["parameters"]=[{"in":"query","name":"team","required":True}]
        self.assertEqual(compare_contracts(spec(),new)["findings"][0]["code"],"required_parameter_added")
    def test_inherited_parameter_override(self):
        old=spec();old["paths"]["/tickets"]["parameters"]=[{"in":"query","name":"x","required":False}]
        new=copy.deepcopy(old);new["paths"]["/tickets"]["get"]["parameters"]=[{"in":"query","name":"x","required":True}]
        self.assertEqual(compare_contracts(old,new)["counts"]["breaking"],1)
    def test_request_required(self):
        new=spec();new["paths"]["/tickets"]["get"]["requestBody"]={"required":True,"content":{"application/json":{"schema":{"properties":{"topic":{"type":"string"}},"required":["topic"]}}}}
        self.assertEqual(compare_contracts(spec(),new)["counts"]["breaking"],2)
    def test_response_guarantee(self):
        result=compare_contracts(spec(response_schema(["id"])),spec(response_schema([])))
        self.assertEqual(result["findings"][0]["code"],"response_guarantee_removed")
    def test_removed_status(self):
        new=spec();new["paths"]["/tickets"]["get"]["responses"]={}
        self.assertEqual(compare_contracts(spec(),new)["findings"][0]["code"],"response_removed")
    def test_reference_manual_review(self):
        new=spec();new["paths"]["/tickets"]["get"]["requestBody"]={"$ref":"#/components/requestBodies/example"}
        self.assertEqual(compare_contracts(spec(),new)["status"],"review")
    def test_enum_constraint_change_needs_review(self):
        old = spec(response_schema(["id"]))
        new = copy.deepcopy(old)
        field = new["paths"]["/tickets"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]["properties"]["id"]
        field["enum"] = ["limited"]
        result = compare_contracts(old, new)
        self.assertEqual(result["status"], "review")
        self.assertIn("response_constraints_changed", {f["code"] for f in result["findings"]})

    def test_global_security_change_needs_review(self):
        old = spec()
        new = copy.deepcopy(old)
        new["security"] = [{"tokenAuth": []}]
        self.assertEqual(compare_contracts(old, new)["status"], "review")

    def test_non_json_media_change_needs_review(self):
        old = spec()
        new = copy.deepcopy(old)
        new["paths"]["/tickets"]["get"]["responses"]["200"]["content"] = {"application/xml": {"schema": {"type": "string"}}}
        self.assertEqual(compare_contracts(old, new)["status"], "review")

    def test_response_json_media_removal_needs_review_even_without_schema(self):
        old = spec()
        old["paths"]["/tickets"]["get"]["responses"]["200"]["content"] = {
            "application/json": {}
        }
        result = compare_contracts(old, spec())
        self.assertEqual(result["status"], "review")
        self.assertIn("response_media_or_headers_changed", {f["code"] for f in result["findings"]})

    def test_request_json_media_change_needs_review_even_without_schema(self):
        old = spec()
        new = copy.deepcopy(old)
        new["paths"]["/tickets"]["get"]["requestBody"] = {"content": {"application/json": {}}}
        result = compare_contracts(old, new)
        self.assertEqual(result["status"], "review")
        self.assertIn("request_media_changed", {f["code"] for f in result["findings"]})

    def test_security_scheme_change_needs_review(self):
        old = spec()
        old["security"] = [{"auth": []}]
        old["components"] = {"securitySchemes": {"auth": {"type": "http", "scheme": "bearer"}}}
        new = copy.deepcopy(old)
        new["components"]["securitySchemes"]["auth"] = {
            "type": "apiKey", "in": "header", "name": "X-Key"
        }
        result = compare_contracts(old, new)
        self.assertEqual(result["status"], "review")
        self.assertIn("document_contract_changed", {f["code"] for f in result["findings"]})

    def test_editorial_description_is_not_a_break(self):
        old = spec()
        new = copy.deepcopy(old)
        new["paths"]["/tickets"]["get"]["responses"]["200"]["description"] = "New wording"
        self.assertEqual(compare_contracts(old, new)["status"], "no_detected_breaks")

    def test_invalid(self):
        with self.assertRaises(ContractError): compare_contracts({}, spec())
    def test_api(self):
        client=TestClient(app);result=client.post("/api/compare",json={"before":spec(),"after":spec()})
        self.assertEqual(result.status_code,200);self.assertEqual(result.json()["status"],"no_detected_breaks")
        self.assertEqual(client.post("/api/compare",json={"before":{},"after":spec()}).status_code,422)
        self.assertEqual(client.get("/").status_code,200)
