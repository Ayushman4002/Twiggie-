import os
import unittest
from unittest.mock import patch
from app.agent.constraints import allowed_dish, extract_budget, extract_eta

class Constraints(unittest.TestCase):
    def test_allergen_alias(self):
        dish={"veg_type":"veg","jain_friendly":True,"allergens":["peanut"]}
        self.assertFalse(allowed_dish(dish,{"diet":"veg","allergens":["groundnuts"]}))
    def test_jain(self):
        self.assertFalse(allowed_dish({"veg_type":"veg","jain_friendly":False,"allergens":[]},{"diet":"jain","allergens":[]}))
    def test_budget_eta(self):
        self.assertEqual(extract_budget("under 300 that arrives in 30 minutes"),300)
        self.assertEqual(extract_eta("arrives in 30 minutes"),30)
        self.assertIsNone(extract_budget("within 30 minutes"))
    def test_unknown_allergens(self):
        self.assertFalse(allowed_dish({"veg_type":"veg","allergens":None},{"diet":"veg","allergens":[]}))

# API calls are mocked or use dummy configuration. No remote requests.
os.environ.setdefault("SUPABASE_URL","https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY","test-key")
os.environ.setdefault("SUPABASE_PUBLIC_KEY","test-key")
os.environ.setdefault("GROQ_API_KEY","test-key")

class MCPContract(unittest.IsolatedAsyncioTestCase):
    async def test_contract(self):
        from fastmcp import Client
        from app.mcp.server import mcp
        from app.agent.mcp_client import call_mcp_tool
        cart={"cart_id":"cart","version":1,"items":[],"total_amount":0}
        with patch("app.mcp.tools.get_mcp_user",return_value="user"),patch("app.mcp.tools.cart_service.add_to_cart",return_value=cart) as add:
            async with Client(mcp) as client:
                self.assertEqual({t.name for t in await client.list_tools()},
                    {"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"})
                self.assertEqual(await call_mcp_tool(client,"add_to_cart",{"dish_id":"D1","quantity":1,"max_total":500}),cart)
                add.assert_called_once_with("user","D1",1,500)

class APIContract(unittest.TestCase):
    def test_api_routes(self):
        from app.main import app
        routes=app.openapi()["paths"]
        for route in ["/api/auth/signup","/api/auth/login","/api/auth/profile","/api/chat","/api/chat/stream","/api/chat/history","/api/eval/token"]:
            self.assertIn(route,routes)
        from app.routes.auth import router as old_auth
        from app.routes.accounts import router as account
        self.assertEqual(sum(1 for route in [*old_auth.routes,*account.routes] if getattr(route,"path",None)=="/api/auth/signup"),1)

class GraphFlow(unittest.IsolatedAsyncioTestCase):
    async def test_address_then_preview_then_yes(self):
        from unittest.mock import AsyncMock
        from langchain_core.messages import AIMessage, HumanMessage
        from app.agent.graph import genie_graph, AgentContext
        from uuid import uuid4
        profile={"city":"Delhi","diet":"veg","allergens":[],"budget":500,"address":""}
        class Classifier:
            def __init__(self,*a,**k):pass
            async def ainvoke(self,*a,**k):return AIMessage(content="ALLOW")
        model=AsyncMock()
        model.ainvoke.return_value=AIMessage(content="",tool_calls=[{"name":"preview_order","args":{},"id":"preview-1","type":"tool_call"}])
        context=AgentContext(None,model,"u1",profile)
        config={"configurable":{"thread_id":str(uuid4())},"recursion_limit":30}
        async def simulate(text):
            state={}
            async for mode,value in genie_graph.astream({"messages":[HumanMessage(content=text)]},config=config,context=context,stream_mode=["custom","values"],version="v1"):
                if mode=="values":state=value
            return state
        preview={"confirmation_id":str(uuid4()),"requires_high_value_confirmation":False,"items":[{"quantity":1,"name":"Gulab Jamun","subtotal":100,"restaurant_id":"R1","dish_id":"D1"}],"total_amount":100}
        with patch("app.agent.graph.create_chat_model",return_value=Classifier()),patch("app.agent.graph.call_mcp_tool",new_callable=AsyncMock) as call:
            call.return_value={"items":[{"dish_id":"D1"}],"total_amount":100}
            s=await simulate("Review my current cart")
            self.assertTrue(s["needs_address"]);self.assertEqual(call.call_args.args[1],"view_cart")
            profile["address"]="Test delivery address"
            model.ainvoke.return_value=AIMessage(content="",tool_calls=[{"name":"preview_order","args":{},"id":"preview-2","type":"tool_call"}])
            call.return_value=preview
            s=await simulate("Preview my current cart")
            self.assertIsNotNone(s["pending"])
            self.assertEqual(call.call_args.args[1],"preview_order")
            call.return_value={"order_id":"test-order","total_amount":100,"status":"PLACED"}
            s=await simulate("yes")
            self.assertIsNone(s["pending"])
            self.assertIn("simulated order",s["reply"])
            self.assertEqual(call.call_args.args[1],"place_order")

    async def test_off_topic_rejected(self):
        from unittest.mock import AsyncMock
        from langchain_core.messages import AIMessage, HumanMessage
        from app.agent.graph import genie_graph, AgentContext
        from uuid import uuid4
        class Classifier:
            def __init__(self,*a,**k):pass
            async def ainvoke(self,*a,**k):return AIMessage(content="DENY")
        model=AsyncMock()
        context=AgentContext(None,model,"u1",{"city":"Delhi","diet":"veg","budget":500})
        with patch("app.agent.graph.create_chat_model",return_value=Classifier()):
            result=await genie_graph.ainvoke({"messages":[HumanMessage(content="What is machine learning?")]},config={"configurable":{"thread_id":str(uuid4())}},context=context)
        self.assertIn("food ordering assistant",result["reply"])
        model.ainvoke.assert_not_called()
